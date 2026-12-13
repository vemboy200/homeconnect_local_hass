"""Tests for switch entity."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock

import pytest
from custom_components.homeconnect_ws import HCData
from custom_components.homeconnect_ws.entity_descriptions.descriptions_definitions import (
    HCSwitchEntityDescription,
)
from custom_components.homeconnect_ws.switch import HCSwitch
from home_disconnect import Access
from home_disconnect.messages import Action, Message
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_FRIENDLY_NAME,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.exceptions import ServiceValidationError

from . import setup_config_entry, update_entity
from .const import MOCK_CONFIG_DATA

if TYPE_CHECKING:
    from home_disconnect import Appliance
    from homeassistant.core import HomeAssistant


async def test_setup(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test setting up entity."""
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)

    state = hass.states.get("switch.fake_brand_homeappliance_switch")
    assert state
    # No value reported yet: unknown, not off.
    assert state.state == STATE_UNKNOWN
    assert state.name == "Fake_brand HomeAppliance Switch"
    assert state.attributes[ATTR_FRIENDLY_NAME] == "Fake_brand HomeAppliance Switch"

    state = hass.states.get("switch.fake_brand_homeappliance_switch_enum")
    assert state
    assert state.state == STATE_UNKNOWN
    assert state.name == "Fake_brand HomeAppliance Switch.Enum"
    assert state.attributes[ATTR_FRIENDLY_NAME] == "Fake_brand HomeAppliance Switch.Enum"


async def test_update(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test updating entity."""
    entity_id = "switch.fake_brand_homeappliance_switch"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)

    await update_entity(mock_appliance.entities["Test.Switch"], {"value": False})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state
    assert state.state == STATE_OFF

    await update_entity(mock_appliance.entities["Test.Switch"], {"value": True})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state
    assert state.state == STATE_ON

    await update_entity(mock_appliance.entities["Test.Switch"], {"value": None})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state
    assert state.state == STATE_UNKNOWN


async def test_unavailable_when_coordinator_update_fails(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """The entity also follows the coordinator's own availability."""
    entity_id = "switch.fake_brand_homeappliance_switch"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)
    entry = hass.config_entries.async_entries("homeconnect_ws")[0]
    coordinator = entry.runtime_data.coordinator

    coordinator.last_update_success = False
    coordinator.async_update_listeners()
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state
    assert state.state == STATE_UNAVAILABLE


async def test_update_enum(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test updating entity with enum."""
    entity_id = "switch.fake_brand_homeappliance_switch_enum"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)

    await update_entity(mock_appliance.entities["Test.Switch.Enum"], {"value": 0})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state
    assert state.state == STATE_OFF

    await update_entity(mock_appliance.entities["Test.Switch.Enum"], {"value": 1})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state
    assert state.state == STATE_ON


async def test_turn_on(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test turning on."""
    entity_id = "switch.fake_brand_homeappliance_switch"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)

    await hass.services.async_call(
        domain=SWITCH_DOMAIN,
        service=SERVICE_TURN_ON,
        service_data={ATTR_ENTITY_ID: entity_id},
        blocking=True,
    )

    mock_appliance.session.request.assert_awaited_once_with(
        Message(
            resource="/ro/values",
            action=Action.POST,
            data=[{"uid": 201, "value": True}],
        )
    )


async def test_turn_on_enum(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test turning on with enum."""
    entity_id = "switch.fake_brand_homeappliance_switch_enum"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)

    await hass.services.async_call(
        domain=SWITCH_DOMAIN,
        service=SERVICE_TURN_ON,
        service_data={ATTR_ENTITY_ID: entity_id},
        blocking=True,
    )
    mock_appliance.session.request.assert_awaited_once_with(
        Message(
            resource="/ro/values",
            action=Action.POST,
            data=[{"uid": 202, "value": 1}],
        )
    )


async def test_turn_off(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test turning off."""
    entity_id = "switch.fake_brand_homeappliance_switch"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)

    await hass.services.async_call(
        domain=SWITCH_DOMAIN,
        service=SERVICE_TURN_OFF,
        service_data={ATTR_ENTITY_ID: entity_id},
        blocking=True,
    )

    mock_appliance.session.request.assert_awaited_once_with(
        Message(
            resource="/ro/values",
            action=Action.POST,
            data=[{"uid": 201, "value": False}],
        )
    )


async def test_turn_off_enum(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test turning off with enum."""
    entity_id = "switch.fake_brand_homeappliance_switch_enum"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)

    await hass.services.async_call(
        domain=SWITCH_DOMAIN,
        service=SERVICE_TURN_OFF,
        service_data={ATTR_ENTITY_ID: entity_id},
        blocking=True,
    )
    mock_appliance.session.request.assert_awaited_once_with(
        Message(
            resource="/ro/values",
            action=Action.POST,
            data=[{"uid": 202, "value": 0}],
        )
    )


async def test_is_on_forced_off_when_expected_offline() -> None:
    """A laundry appliance's power_state switch shows off, not its stale value."""
    appliance = MagicMock()
    appliance.info = {"deviceID": "test_device_id"}
    runtime_data = HCData(
        appliance=appliance,
        device_info=MagicMock(),
        available_entity_descriptions=MagicMock(),
        coordinator=MagicMock(expected_offline=True),
    )
    entity_description = HCSwitchEntityDescription(
        key="switch_power_state",
        value_mapping=("On", "Off"),
        force_off_when_expected_offline=True,
    )
    entity = HCSwitch(entity_description, runtime_data)

    assert entity.is_on is False


async def test_is_on_not_forced_when_not_expected_offline() -> None:
    """The forced-off value only applies while actually expected_offline."""
    appliance = MagicMock()
    appliance.info = {"deviceID": "test_device_id"}
    runtime_data = HCData(
        appliance=appliance,
        device_info=MagicMock(),
        available_entity_descriptions=MagicMock(),
        coordinator=MagicMock(expected_offline=False),
    )
    entity_description = HCSwitchEntityDescription(
        key="switch_power_state",
        value_mapping=("On", "Off"),
        force_off_when_expected_offline=True,
    )
    entity = HCSwitch(entity_description, runtime_data)

    assert entity.is_on is None


@pytest.mark.parametrize(
    ("value", "is_on"),
    [("On", True), ("Off", False), ("MainsOff", False), ("Standby", False)],
)
async def test_is_on_with_on_values(value: str, *, is_on: bool) -> None:
    """A power switch shows off for every state but on, not just the one it sets."""
    appliance = MagicMock()
    appliance.info = {"deviceID": "test_device_id"}
    appliance.entities = {"BSH.Common.Setting.PowerState": MagicMock(value=value)}
    runtime_data = HCData(
        appliance=appliance,
        device_info=MagicMock(),
        available_entity_descriptions=MagicMock(),
        coordinator=MagicMock(expected_offline=False),
    )
    entity_description = HCSwitchEntityDescription(
        key="switch_power_state",
        entity="BSH.Common.Setting.PowerState",
        value_mapping=("On", "Off"),
        on_values=("On",),
    )
    entity = HCSwitch(entity_description, runtime_data)

    assert entity.is_on is is_on


async def test_available_and_readonly_when_option_locked(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """
    Test a switch backed by a read-locked Option stays available with its value.

    Confirmed live on fork issue #59: Home Connect locks some Options (e.g.
    iDos1) to read-only while a program runs rather than making them
    unavailable - the entity should keep showing its current state and flag
    itself as readonly, not disappear. `readonly` is always present (as
    False) on an Option-backed entity, not just when it's actually locked -
    per feedback on #59, a custom card/template shouldn't have to treat a
    missing attribute as meaning "not readonly".
    """
    entity_id = "switch.fake_brand_homeappliance_switch_option"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)
    await update_entity(
        mock_appliance.entities["Test.Option1"], {"value": True, "access": "readwrite"}
    )
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == STATE_ON
    assert state.attributes["readonly"] is False

    await update_entity(mock_appliance.entities["Test.Option1"], {"access": "read"})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == STATE_ON
    assert state.attributes["readonly"] is True


async def test_turn_on_raises_when_option_locked(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test turning on raises a clear error instead of a silent/opaque failure."""
    entity_id = "switch.fake_brand_homeappliance_switch_option"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)
    await update_entity(mock_appliance.entities["Test.Option1"], {"value": False, "access": "read"})
    await hass.async_block_till_done()

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            SWITCH_DOMAIN,
            SERVICE_TURN_ON,
            {ATTR_ENTITY_ID: entity_id},
            blocking=True,
        )

    mock_appliance.session.request.assert_not_awaited()


async def test_available_and_readonly_when_setting_locked(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """
    Test a switch backed by a read-locked Setting stays available with its value.

    Confirmed live on fork issue #59 via a Bosch WQB245A0BY dryer's debug log:
    some Settings (e.g. the dryer's fine-adjust ones) are read-only for the
    whole time a program runs, then writable again once it ends - same
    visible-but-disabled treatment as a locked Option, and back to
    `readonly: false` once unlocked.
    """
    entity_id = "switch.fake_brand_homeappliance_switch"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)
    await update_entity(
        mock_appliance.entities["Test.Switch"], {"value": True, "access": "readwrite"}
    )
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == STATE_ON
    assert state.attributes["readonly"] is False

    await update_entity(mock_appliance.entities["Test.Switch"], {"access": "read"})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == STATE_ON
    assert state.attributes["readonly"] is True

    await update_entity(mock_appliance.entities["Test.Switch"], {"access": "readwrite"})
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == STATE_ON
    assert state.attributes["readonly"] is False


async def test_turn_on_raises_when_setting_locked(
    hass: HomeAssistant,
    mock_appliance: Appliance,
    patch_entity_description: None,
) -> None:
    """Test turning on a locked Setting raises a clear error instead of a silent failure."""
    entity_id = "switch.fake_brand_homeappliance_switch"
    assert await setup_config_entry(hass, MOCK_CONFIG_DATA)
    await update_entity(mock_appliance.entities["Test.Switch"], {"value": False, "access": "read"})
    await hass.async_block_till_done()

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            SWITCH_DOMAIN,
            SERVICE_TURN_ON,
            {ATTR_ENTITY_ID: entity_id},
            blocking=True,
        )

    mock_appliance.session.request.assert_not_awaited()


async def test_switch_follows_offered_alternate() -> None:
    """A feature under two names reads and writes the one the program offers."""
    common = MagicMock(
        value=False, access=Access.NONE, available=True, locked=False, set_value=AsyncMock()
    )
    washer = MagicMock(
        value=True, access=Access.READ_WRITE, available=True, locked=False, set_value=AsyncMock()
    )
    appliance = MagicMock()
    appliance.info = {"deviceID": "test_device_id"}
    appliance.entities = {
        "LaundryCare.Common.Option.SpeedPerfect": common,
        "LaundryCare.Washer.Option.SpeedPerfect": washer,
    }
    runtime_data = HCData(
        appliance=appliance,
        device_info=MagicMock(),
        available_entity_descriptions=MagicMock(),
        coordinator=MagicMock(expected_offline=False),
    )
    entity = HCSwitch(
        HCSwitchEntityDescription(
            key="switch_laundry_common_speed_perfect",
            entity="LaundryCare.Common.Option.SpeedPerfect",
            alternate_entities=("LaundryCare.Washer.Option.SpeedPerfect",),
        ),
        runtime_data,
    )
    entity.async_write_ha_state = MagicMock()

    assert entity.is_on is True
    await entity.async_turn_off()
    assert washer.set_value.await_args.args == (False,)

    # The next program offers the Common one instead
    common.access = Access.READ_WRITE
    washer.access = Access.NONE
    await entity.callback(common)

    assert entity.is_on is False
    await entity.async_turn_on()
    assert common.set_value.await_args.args == (True,)
