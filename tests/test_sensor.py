"""Tests for sensor entity."""

from __future__ import annotations

import asyncio
from copy import deepcopy
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from custom_components.homeconnect_ws import coordinator
from custom_components.homeconnect_ws.const import DOMAIN
from home_disconnect.entities import Access
from homeassistant.components.sensor import ATTR_OPTIONS
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    ATTR_FRIENDLY_NAME,
    CONF_DESCRIPTION,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    Platform,
)
from homeassistant.helpers.entity import Entity as HAEntity
from pytest_homeassistant_custom_component.common import MockConfigEntry, snapshot_platform

from . import (
    answer_network_info,
    appliance_class,
    drop_connection,
    make_appliance,
    setup_config_entry,
    setup_integration,
    update_entity,
)
from .const import (
    DISHWASHER_CONFIG_DATA,
    DISHWASHER_DESCRIPTION,
    MOCK_APPLIANCE_INFO,
    MOCK_CONFIG_DATA,
)

if TYPE_CHECKING:
    from home_disconnect import Appliance
    from home_disconnect.messages import Message
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import entity_registry as er
    from syrupy.assertion import SnapshotAssertion


@pytest.mark.usefixtures("entity_registry_enabled_by_default", "mock_dishwasher")
async def test_sensors(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test the sensor entities of a dishwasher in the middle of a program."""
    with patch("custom_components.homeconnect_ws.PLATFORMS", [Platform.SENSOR]):
        await setup_integration(hass, mock_config_entry)

    await snapshot_platform(hass, entity_registry, snapshot, mock_config_entry.entry_id)


async def test_setup(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test setting up entity."""
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)

    state = hass.states.get("sensor.fake_brand_homeappliance_sensor")
    assert state
    assert state.name == "Fake_brand HomeAppliance Sensor"
    assert state.attributes[ATTR_FRIENDLY_NAME] == "Fake_brand HomeAppliance Sensor"

    state = hass.states.get("sensor.fake_brand_homeappliance_sensor_enum")
    assert state
    assert state.name == "Fake_brand HomeAppliance Sensor.Enum"
    assert state.attributes[ATTR_FRIENDLY_NAME] == "Fake_brand HomeAppliance Sensor.Enum"
    assert state.attributes[ATTR_OPTIONS] == ["Off", "On"]

    state = hass.states.get("sensor.fake_brand_homeappliance_sensor_event")
    assert state
    assert state.name == "Fake_brand HomeAppliance Sensor.Event"
    assert state.attributes[ATTR_FRIENDLY_NAME] == "Fake_brand HomeAppliance Sensor.Event"
    assert state.attributes[ATTR_OPTIONS] == ["Event2", "Event1", "No Event"]

    state = hass.states.get("sensor.fake_brand_homeappliance_activeprogram")
    assert state
    assert state.name == "Fake_brand HomeAppliance ActiveProgram"
    assert state.attributes[ATTR_FRIENDLY_NAME] == "Fake_brand HomeAppliance ActiveProgram"
    assert state.attributes[ATTR_OPTIONS] == [
        "Named Favorite",
        "favorite_002",
        "test_program_program1",
        "test_program_program2",
        "test_program_fan1",
        "test_program_fan2",
    ]


async def test_update(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test updating entity."""
    entity_id = "sensor.fake_brand_homeappliance_sensor"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)

    await update_entity(mock_appliance.entities["Test.Sensor"], {"value": 5})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "5"


async def test_update_value_fn(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test that value_fn converts the appliance's value."""
    entity_id = "sensor.fake_brand_homeappliance_sensor_scaled"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)

    await update_entity(mock_appliance.entities["Test.Sensor"], {"value": 2500})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "2.5"


async def test_callback_recovers_after_write_failure(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    A single failed state write must not permanently freeze future updates.

    Confirmed live on fork issue #7: sensor.<device>_power_state got stuck
    on one value forever after some update. Traced to HCEntity.callback's
    reentrancy guard (_has_callback) never being cleared if
    async_write_ha_state() raised (e.g. HA core's own ENUM sensor
    validation raises ValueError for an out-of-options value) - the guard
    stayed True forever, silently no-opping every future callback for that
    entity.
    """
    entity_id = "sensor.fake_brand_homeappliance_sensor"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)

    original_write_ha_state = HAEntity.async_write_ha_state
    should_raise = True

    def patched_write_ha_state(self: HAEntity) -> None:
        nonlocal should_raise
        if self.entity_id == entity_id and should_raise:
            should_raise = False
            msg = "Simulated state-write failure"
            raise ValueError(msg)
        original_write_ha_state(self)

    monkeypatch.setattr(HAEntity, "async_write_ha_state", patched_write_ha_state)

    await update_entity(mock_appliance.entities["Test.Sensor"], {"value": 1})
    await hass.async_block_till_done()

    # The failed write shouldn't have left the reentrancy guard stuck -
    # a later, successful update must still go through.
    await update_entity(mock_appliance.entities["Test.Sensor"], {"value": 2})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "2"


async def test_update_enum(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test updating entity with enum."""
    entity_id = "sensor.fake_brand_homeappliance_sensor_enum"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)

    await update_entity(mock_appliance.entities["Test.Sensor.Enum"], {"value": 0})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "Off"

    await update_entity(mock_appliance.entities["Test.Sensor.Enum"], {"value": 1})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "On"


async def test_update_event(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test updating event sensor."""
    entity_id = "sensor.fake_brand_homeappliance_sensor_event"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)

    await update_entity(mock_appliance.entities["Test.Event1"], {"value": 0})
    await update_entity(mock_appliance.entities["Test.Event2"], {"value": 0})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "No Event"

    await update_entity(mock_appliance.entities["Test.Event1"], {"value": 1})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "Event1"

    await update_entity(mock_appliance.entities["Test.Event2"], {"value": 1})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "Event2"

    await update_entity(mock_appliance.entities["Test.Event2"], {"value": 0})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "Event1"


async def test_update_active_program(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test updating active program entity."""
    entity_id = "sensor.fake_brand_homeappliance_activeprogram"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)

    await update_entity(mock_appliance.entities["Test.ActiveProgram"], {"value": 500})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "test_program_program1"

    await update_entity(mock_appliance.entities["Test.ActiveProgram"], {"value": 502})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "Named Favorite"


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_network_sensors(
    hass: HomeAssistant,
    mock_dishwasher: Appliance,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The WiFi and IP address sensors show what the appliance answers on /ni/info."""
    answer_network_info(
        mock_dishwasher,
        [
            {
                "interfaceID": 0,
                "type": "WiFi",
                "rssi": -58,
                "ipV4": {
                    "ipAddress": "192.168.1.50",
                    "prefixSize": 24,
                    "gateway": "192.168.1.1",
                    "dnsServer": "192.168.1.1",
                },
            }
        ],
    )
    await setup_integration(hass, mock_config_entry)

    assert hass.states.get("sensor.fake_brand_dishwasher_wifi_signal_strength").state == "-58"
    ipv4 = hass.states.get("sensor.fake_brand_dishwasher_ipv4_address")
    assert ipv4.state == "192.168.1.50"
    assert ipv4.attributes["prefix_size"] == 24
    assert ipv4.attributes["gateway"] == "192.168.1.1"
    assert ipv4.attributes["dns_server"] == "192.168.1.1"
    # An appliance with no IPv6 address just has no value, not an error
    ipv6 = hass.states.get("sensor.fake_brand_dishwasher_ipv6_address")
    assert ipv6.state == STATE_UNKNOWN
    assert "gateway" not in ipv6.attributes


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_network_sensors_without_network_service(
    hass: HomeAssistant,
    mock_dishwasher: Appliance,
    mock_config_entry: MockConfigEntry,
) -> None:
    """An appliance without the /ni service gets network sensors without a value."""
    del mock_dishwasher.session.service_versions["ni"]
    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.LOADED
    for name in ("wifi_signal_strength", "ipv4_address", "ipv6_address"):
        assert hass.states.get(f"sensor.fake_brand_dishwasher_{name}").state == STATE_UNKNOWN


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_network_info_does_not_block_setup(
    hass: HomeAssistant,
    mock_dishwasher: Appliance,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A slow /ni/info answer doesn't hold up setup; the sensors fill in once it comes."""
    answered = asyncio.Event()
    respond = mock_dishwasher.session.request.side_effect

    async def _slow_network_info(message: Message) -> Message:
        if message.resource == "/ni/info":
            await answered.wait()
            return message.response([{"interfaceID": 0, "type": "WiFi", "rssi": -58}])
        return await respond(message)

    mock_dishwasher.session.request.side_effect = _slow_network_info
    mock_config_entry.add_to_hass(hass)
    # Not async_block_till_done(): that would wait for the unanswered request too
    async with asyncio.timeout(5):
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)

    assert mock_config_entry.state is ConfigEntryState.LOADED
    entity_id = "sensor.fake_brand_dishwasher_wifi_signal_strength"
    assert hass.states.get(entity_id).state == STATE_UNKNOWN

    answered.set()
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).state == "-58"


@pytest.mark.parametrize(
    ("close_code", "expected"),
    [
        # Turned off: the washer closes the connection and turns its WiFi off
        (1000, STATE_UNKNOWN),
        # A dropped connection is a fault, not the washer turning off
        (1006, STATE_UNAVAILABLE),
    ],
)
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_program_sensors_when_washer_disconnects(
    hass: HomeAssistant,
    mock_washer: Appliance,
    washer_config_entry: MockConfigEntry,
    close_code: int,
    expected: str,
) -> None:
    """
    A washer that turns off clears its program sensors instead of freezing them mid-program.

    Laundry appliances turn their WiFi off with the appliance, so the last
    values (e.g. 30 minutes left) never get updated (fork issue #7).
    """
    await setup_integration(hass, washer_config_entry)
    assert hass.states.get("sensor.fake_brand_washer_remaining_program_time").state == "0.5"
    assert hass.states.get("sensor.fake_brand_washer_active_program").state == (
        "laundrycare_washer_program_cotton"
    )

    await drop_connection(mock_washer, close_code)
    await hass.async_block_till_done()

    for name in ("remaining_program_time", "active_program"):
        assert hass.states.get(f"sensor.fake_brand_washer_{name}").state == expected


@pytest.mark.parametrize(
    ("operation_state", "available"),
    [
        (2, True),  # DelayedStart
        (3, True),  # Run
        (6, True),  # Finished
        (0, False),  # Inactive
        (1, False),  # Ready
    ],
)
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_program_sensors_follow_operation_state(
    hass: HomeAssistant,
    mock_dishwasher: Appliance,
    mock_config_entry: MockConfigEntry,
    operation_state: int,
    *,
    available: bool,
) -> None:
    """
    Program sensors are only available while a program is delayed, running, paused or finished.

    Like core home_connect's program sensors. Otherwise the appliance leaves the
    last value standing, such as a phase stuck on "Drying" (issue #302).
    """
    await setup_integration(hass, mock_config_entry)

    await update_entity(
        mock_dishwasher.entities["BSH.Common.Status.OperationState"], {"value": operation_state}
    )
    await hass.async_block_till_done()

    for name in ("program_phase", "program_progress", "remaining_program_time"):
        state = hass.states.get(f"sensor.fake_brand_dishwasher_{name}")
        assert (state.state != STATE_UNAVAILABLE) is available, name


async def test_elapsed_time_shown_while_program_runs(
    hass: HomeAssistant,
    mock_washer: Appliance,
    washer_config_entry: MockConfigEntry,
) -> None:
    """
    Elapsed time shows while a program runs, even though the appliance flags it unavailable.

    A Thermador PRG486WDH oven running top/bottom heating with no timer set
    reports BSH.Common.Option.ElapsedProgramTime as available=false while its
    value keeps counting up (2557s in the reporting diagnostics).
    """
    entity_id = "sensor.fake_brand_washer_elapsed_program_time"
    elapsed = mock_washer.entities["BSH.Common.Option.ElapsedProgramTime"]
    await update_entity(elapsed, {"available": False})
    await setup_integration(hass, washer_config_entry)
    assert hass.states.get(entity_id).state != STATE_UNAVAILABLE

    # With nothing running, the appliance's own flag applies
    await update_entity(mock_washer.entities.active_program, {"value": None})
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE

    # ... until a program starts again, without the elapsed time itself changing
    await update_entity(mock_washer.entities.active_program, {"value": 32768})
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state != STATE_UNAVAILABLE

    # An active program alone isn't enough: there has to be a value to show
    await update_entity(elapsed, {"value": None})
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE

    # It never overrides a lost connection
    await update_entity(elapsed, {"value": 2557})
    await drop_connection(mock_washer, 1006)
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE


async def test_progress_shown_with_remaining_time(
    hass: HomeAssistant,
    mock_washer: Appliance,
    washer_config_entry: MockConfigEntry,
) -> None:
    """
    Progress shows while a program with a remaining time runs, even though it's flagged unavailable.

    A Bosch WTX87E40 dryer reports ProgramProgress as available=false, access=none while its
    value keeps going up (fork issue #206).
    """
    entity_id = "sensor.fake_brand_washer_program_progress"
    remaining = mock_washer.entities["BSH.Common.Option.RemainingProgramTime"]
    await update_entity(
        mock_washer.entities["BSH.Common.Option.ProgramProgress"],
        {"available": False, "access": "none"},
    )
    await setup_integration(hass, washer_config_entry)
    assert hass.states.get(entity_id).state == "84"

    # Without a remaining time (an oven with no timer set), the appliance's flag applies,
    # and it follows the remaining time coming and going
    await update_entity(remaining, {"value": None})
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE

    await update_entity(remaining, {"value": 1800})
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "84"

    # The same when the remaining time is flagged unavailable
    await update_entity(remaining, {"available": False})
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
    await update_entity(remaining, {"available": True})

    # ... or nothing runs
    await update_entity(mock_washer.entities.active_program, {"value": None})
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (4180, "4.18"),
        # Not measured yet
        (0, STATE_UNKNOWN),
        # Sent by a Bosch washer when a program finishes (fork issue #254)
        (0xFFFF, STATE_UNKNOWN),
    ],
)
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_laundry_load_placeholders(
    hass: HomeAssistant,
    mock_washer: Appliance,
    washer_config_entry: MockConfigEntry,
    value: int,
    expected: str,
) -> None:
    """The laundry load is unknown while the washer reports a placeholder instead of a weight."""
    await setup_integration(hass, washer_config_entry)

    await update_entity(
        mock_washer.entities["LaundryCare.Washer.Status.ProcessingData.LaundryLoad"],
        {"value": value},
    )
    await hass.async_block_till_done()

    assert hass.states.get("sensor.fake_brand_washer_laundry_load").state == expected


ESTIMATED_TOTAL_PROGRAM_TIME = 531
REMAINING_PROGRAM_TIME_AUTO_COUNTING = 5900
POWER_OFF = 1
POWER_ON = 2


async def _setup_dishwasher(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    description: dict[str, Any],
    updates: list[dict[str, Any]],
) -> Appliance:
    """Set up the sensors of a dishwasher that reported these values."""
    appliance = make_appliance(description)
    appliance.entities.apply(updates)
    monkeypatch.setattr(coordinator, "Appliance", appliance_class(appliance))
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        data={**DISHWASHER_CONFIG_DATA, CONF_DESCRIPTION: description},
        unique_id=DISHWASHER_CONFIG_DATA["device_id"],
    )
    with patch("custom_components.homeconnect_ws.PLATFORMS", [Platform.SENSOR]):
        await setup_integration(hass, config_entry)
    return appliance


@pytest.mark.parametrize(
    ("power_state", "operation_state", "selected_program", "reported", "available"),
    [
        pytest.param(POWER_ON, 1, 8193, True, True, id="ready_with_program"),
        pytest.param(POWER_ON, 1, 0, True, False, id="ready_without_program"),
        pytest.param(POWER_ON, 1, 8193, False, False, id="flagged_unavailable"),
        pytest.param(POWER_ON, 0, 8193, True, False, id="inactive"),
        pytest.param(POWER_OFF, 1, 8193, True, False, id="ready_while_off"),
        pytest.param(POWER_ON, 3, 8193, True, True, id="running"),
    ],
)
async def test_estimated_time_of_selected_program(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    power_state: int,
    operation_state: int,
    selected_program: int,
    *,
    reported: bool,
    available: bool,
) -> None:
    """Test the selected program's duration shows before it starts (fork #268)."""
    description = deepcopy(DISHWASHER_DESCRIPTION)
    description["option"].append(
        {
            "uid": ESTIMATED_TOTAL_PROGRAM_TIME,
            "name": "BSH.Common.Option.EstimatedTotalProgramTime",
            "available": True,
            "access": Access.READ,
        }
    )
    await _setup_dishwasher(
        hass,
        monkeypatch,
        description,
        [
            {"uid": 539, "value": power_state},
            {"uid": 552, "value": operation_state},
            {"uid": 544, "value": 7200},  # RemainingProgramTime
            {"uid": ESTIMATED_TOTAL_PROGRAM_TIME, "value": 7200, "available": reported},
            {"uid": 257, "value": selected_program},
        ],
    )

    state = hass.states.get("sensor.fake_brand_dishwasher_estimated_total_program_time")
    assert (state.state != STATE_UNAVAILABLE) is available
    # Estimated total time shows the duration here, so remaining time follows core's rule
    remaining = hass.states.get("sensor.fake_brand_dishwasher_remaining_program_time")
    assert (remaining.state != STATE_UNAVAILABLE) is (operation_state == 3)


@pytest.mark.parametrize(
    ("power_state", "operation_state", "selected_program", "reported", "available"),
    [
        pytest.param(POWER_ON, 1, 8193, True, True, id="ready_with_program"),
        pytest.param(POWER_ON, 1, 0, True, False, id="ready_without_program"),
        pytest.param(POWER_ON, 1, 8193, False, False, id="flagged_unavailable"),
        pytest.param(POWER_ON, 0, 8193, True, False, id="inactive"),
        pytest.param(POWER_OFF, 1, 8193, True, False, id="ready_while_off"),
        pytest.param(POWER_ON, 3, 8193, True, True, id="running"),
    ],
)
async def test_remaining_time_of_selected_program(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    power_state: int,
    operation_state: int,
    selected_program: int,
    *,
    reported: bool,
    available: bool,
) -> None:
    """Test remaining time shows the duration without estimated total time (fork #268)."""
    await _setup_dishwasher(
        hass,
        monkeypatch,
        deepcopy(DISHWASHER_DESCRIPTION),
        [
            {"uid": 539, "value": power_state},
            {"uid": 552, "value": operation_state},
            {"uid": 544, "value": 16200, "available": reported},
            {"uid": 257, "value": selected_program},
        ],
    )

    remaining = hass.states.get("sensor.fake_brand_dishwasher_remaining_program_time")
    assert (remaining.state != STATE_UNAVAILABLE) is available


async def test_remaining_time_of_selected_program_follows_power(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test the sensor updates when a dishwasher that stays Ready is turned off (fork #268)."""
    appliance = await _setup_dishwasher(
        hass,
        monkeypatch,
        deepcopy(DISHWASHER_DESCRIPTION),
        [
            {"uid": 539, "value": POWER_ON},
            {"uid": 552, "value": 1},
            {"uid": 544, "value": 16200},
            {"uid": 257, "value": 8193},
        ],
    )
    entity_id = "sensor.fake_brand_dishwasher_remaining_program_time"
    assert hass.states.get(entity_id).state != STATE_UNAVAILABLE

    await update_entity(appliance.entities.by_uid[539], {"value": POWER_OFF})
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE


async def test_remaining_time_auto_counting(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test remaining time shows whether the appliance counts it down itself (fork #313)."""
    description = deepcopy(DISHWASHER_DESCRIPTION)
    description["option"].append(
        {
            "uid": REMAINING_PROGRAM_TIME_AUTO_COUNTING,
            "name": "BSH.Common.Option.RemainingProgramTime.AutoCounting",
            "available": True,
            "access": Access.READ,
        }
    )
    appliance = await _setup_dishwasher(
        hass,
        monkeypatch,
        description,
        [
            {"uid": 539, "value": POWER_ON},
            {"uid": 552, "value": 3},
            {"uid": 544, "value": 485},  # RemainingProgramTime
            {"uid": REMAINING_PROGRAM_TIME_AUTO_COUNTING, "value": True},
        ],
    )
    entity_id = "sensor.fake_brand_dishwasher_remaining_program_time"
    assert hass.states.get(entity_id).attributes["Auto Counting"] is True

    await update_entity(
        appliance.entities.by_uid[REMAINING_PROGRAM_TIME_AUTO_COUNTING], {"value": False}
    )
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).attributes["Auto Counting"] is False


async def test_oven_used_heating_mode(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    entity_registry: er.EntityRegistry,
) -> None:
    """Test the heating mode of an automatic dish is a sensor, available only while one runs."""
    info = {**MOCK_APPLIANCE_INFO, "type": "Oven"}
    description = {
        "option": [
            {
                "uid": 5127,
                "name": "Cooking.Oven.Option.UsedHeatingMode",
                "enumeration": {"0": "AutomaticOperation", "10": "HotAir"},
                "available": False,
                "access": Access.NONE,
            }
        ],
        "info": info,
    }
    appliance = make_appliance(description)
    monkeypatch.setattr(coordinator, "Appliance", appliance_class(appliance))
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        data={**MOCK_CONFIG_DATA, CONF_DESCRIPTION: description},
        unique_id="Test_Oven_ID",
    )

    with patch("custom_components.homeconnect_ws.PLATFORMS", [Platform.SELECT, Platform.SENSOR]):
        await setup_integration(hass, config_entry)

    device_id = info["deviceID"]
    assert not entity_registry.async_get_entity_id(
        Platform.SELECT, DOMAIN, f"{device_id}-select_oven_used_heating_mode"
    )
    entity_id = entity_registry.async_get_entity_id(
        Platform.SENSOR, DOMAIN, f"{device_id}-sensor_oven_used_heating_mode"
    )
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE

    await update_entity(appliance.entities.by_uid[5127], {"available": True, "value": 0})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == "automaticoperation"
    assert state.attributes[ATTR_OPTIONS] == ["automaticoperation", "hotair"]

    await update_entity(appliance.entities.by_uid[5127], {"available": False})
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
