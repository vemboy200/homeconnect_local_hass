"""Tests for integration init."""

from __future__ import annotations

import copy
from copy import deepcopy
from ipaddress import ip_address
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import ANY, AsyncMock, PropertyMock, patch

import probatio
import pytest
from custom_components.homeconnect_ws import coordinator
from custom_components.homeconnect_ws.const import (
    CONF_APPLIANCE_INFO,
    CONF_DESCRIPTION_FILENAME,
    CONF_FEATURE_FILENAME,
    CONF_POWER_STATE_RANGE,
    DOMAIN,
    POWER_STATE,
)
from home_disconnect import (
    AccessError,
    Appliance,
    AuthenticationError,
    ConnectionFailedError,
    ConnectionState,
    RemoteStartNotAllowedError,
    ResponseError,
    serialize_legacy_description,
)
from home_disconnect.entities import Access
from home_disconnect.session import RECONNECT_MAX_DELAY
from homeassistant.config_entries import SOURCE_ZEROCONF, ConfigEntryState
from homeassistant.const import CONF_DESCRIPTION, CONF_HOST
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from homeassistant.helpers.storage import STORAGE_DIR
from pytest_homeassistant_custom_component.common import MockConfigEntry

from . import appliance_class, make_appliance
from .const import DEVICE_DESCRIPTION, MOCK_APPLIANCE_INFO, MOCK_CONFIG_DATA, MOCK_TLS_DEVICE_ID

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


async def test_load_unload_entry(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test setup and unload config entry."""
    appliance = make_appliance(DEVICE_DESCRIPTION)
    appliance_mock = appliance_class(appliance)
    monkeypatch.setattr(coordinator, "Appliance", appliance_mock)

    entry = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG_DATA,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED

    appliance_mock.assert_called_once_with(
        ANY,
        "1.2.3.4",
        ANY,
        "PSK_KEY",
        "AES_IV",
        app_name="Homeassistant",
        app_id="Test_Device_ID",
        on_connection_state=ANY,
        on_connect_error=ANY,
        reconnect_max_delay=RECONNECT_MAX_DELAY,
        info=MOCK_APPLIANCE_INFO,
    )
    profile = appliance_mock.call_args.args[2]
    assert profile.info.model == MOCK_APPLIANCE_INFO["vib"]
    assert set(appliance.entities) == set(make_appliance(DEVICE_DESCRIPTION).entities)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.NOT_LOADED

    appliance.session.close.assert_awaited_once()


async def test_migrate_entry_v1_is_a_noop(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Test an old v1 entry passes through async_migrate_entry completely unchanged.

    This fork deliberately keeps every entry it touches stamped at version
    1 forever (see async_setup_entry) for full round-trip compatibility
    with older releases of this fork - VERSION = 2 exists purely so HA
    accepts a newer-shaped entry from upstream instead of hard-blocking
    it, not because this fork's own entries are meant to ever become
    version 2.
    """
    appliance = make_appliance(DEVICE_DESCRIPTION)
    appliance_mock = appliance_class(appliance)
    monkeypatch.setattr(coordinator, "Appliance", appliance_mock)

    entry = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG_DATA,
        unique_id=MOCK_TLS_DEVICE_ID,
        version=1,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert entry.version == 1
    assert entry.data == MOCK_CONFIG_DATA


async def test_setup_stamps_a_freshly_created_v2_entry_back_to_v1(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Test a brand new entry (already CONF_DESCRIPTION-shaped, but version 2) gets restamped.

    HA's own flow machinery auto-stamps a freshly created entry at
    whatever VERSION the config flow declares (2) - this fork corrects
    that back down to 1 on first setup, same as it does for a v2-shaped
    entry from upstream, just without any data to convert.
    """
    appliance = make_appliance(DEVICE_DESCRIPTION)
    appliance_mock = appliance_class(appliance)
    monkeypatch.setattr(coordinator, "Appliance", appliance_mock)

    entry = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG_DATA,
        unique_id=MOCK_TLS_DEVICE_ID,
        version=2,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert entry.version == 1
    assert entry.data == MOCK_CONFIG_DATA


async def test_setup_converts_v2_entry_to_v1_shape(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Test a v2-shaped entry (upstream chris-mc1/homeconnect_local_hass) converts down.

    This fork doesn't want to understand two schemas - a v2 entry (no
    CONF_DESCRIPTION, just CONF_APPLIANCE_INFO + XML files under HA's
    storage dir) gets converted back to CONF_DESCRIPTION shape *and*
    restamped to version 1 on setup, and the now-unneeded v2 files get
    cleaned up. Detected by data shape (missing CONF_DESCRIPTION), not
    entry.version, since HA hard-blocks setup entirely for an entry whose
    version is higher than this integration declares - async_migrate_entry
    never even runs for this case (confirmed live: see
    homeconnect_local_ws_sim_fork memory).
    """
    appliance = make_appliance(DEVICE_DESCRIPTION)
    appliance_mock = appliance_class(appliance)
    monkeypatch.setattr(coordinator, "Appliance", appliance_mock)

    device_id = MOCK_APPLIANCE_INFO["deviceID"]
    storage_dir = Path(hass.config.path(STORAGE_DIR, DOMAIN))
    description_xml, feature_xml = serialize_legacy_description(DEVICE_DESCRIPTION)
    description_filename = f"{device_id}/DeviceDescription.xml"
    feature_filename = f"{device_id}/FeatureMapping.xml"
    (storage_dir / description_filename).parent.mkdir(parents=True, exist_ok=True)
    (storage_dir / description_filename).write_text(description_xml)
    (storage_dir / feature_filename).write_text(feature_xml)

    v2_data = {k: v for k, v in MOCK_CONFIG_DATA.items() if k != CONF_DESCRIPTION} | {
        CONF_APPLIANCE_INFO: MOCK_APPLIANCE_INFO,
        CONF_DESCRIPTION_FILENAME: description_filename,
        CONF_FEATURE_FILENAME: feature_filename,
    }
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=v2_data,
        unique_id=MOCK_TLS_DEVICE_ID,
        version=2,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert entry.version == 1
    assert CONF_APPLIANCE_INFO not in entry.data
    assert CONF_DESCRIPTION_FILENAME not in entry.data
    assert CONF_FEATURE_FILENAME not in entry.data
    assert entry.data[CONF_DESCRIPTION]["info"]["deviceID"] == device_id
    # The v2 files are cleaned up once converted, not left behind.
    assert not (storage_dir / description_filename).exists()
    assert not (storage_dir / feature_filename).exists()


async def test_device_registry_serial_number(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test the device registry entry exposes the appliance's serial number."""
    appliance = make_appliance(DEVICE_DESCRIPTION)
    monkeypatch.setattr(coordinator, "Appliance", appliance_class(appliance))

    entry = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG_DATA,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    device_registry = dr.async_get(hass)
    if hasattr(device_registry, "async_get_device_by_identifier"):
        # Newer HA: async_get_device is deprecated, identifiers aren't unique across entries.
        device = device_registry.async_get_device_by_identifier(
            (DOMAIN, entry.unique_id), entry.entry_id
        )
    else:
        device = device_registry.async_get_device(identifiers={(DOMAIN, entry.unique_id)})
    assert device is not None
    assert device.serial_number == MOCK_APPLIANCE_INFO["serialNumber"]


@pytest.mark.parametrize(
    ("e_number", "expected_model_id"),
    [("Fake_vib/01", "Fake_vib/01"), (None, MOCK_APPLIANCE_INFO["vib"])],
)
async def test_device_registry_model_id(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    e_number: str | None,
    expected_model_id: str,
) -> None:
    """model_id is the full product number (E-Nr) when reported, else the model number."""
    description = copy.deepcopy(DEVICE_DESCRIPTION)
    if e_number is not None:
        description["info"]["eNumber"] = e_number
    appliance = make_appliance(description)
    monkeypatch.setattr(coordinator, "Appliance", appliance_class(appliance))

    entry = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG_DATA,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    device_registry = dr.async_get(hass)
    if hasattr(device_registry, "async_get_device_by_identifier"):
        device = device_registry.async_get_device_by_identifier(
            (DOMAIN, entry.unique_id), entry.entry_id
        )
    else:
        device = device_registry.async_get_device(identifiers={(DOMAIN, entry.unique_id)})
    assert device is not None
    assert device.model_id == expected_model_id


async def test_setup_entry_washer_connect_failure_is_non_blocking(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Standalone washers/dryers keep the non-blocking setup even if unreachable."""
    description = deepcopy(DEVICE_DESCRIPTION)
    description["info"]["type"] = "Washer"
    appliance = make_appliance(description)
    appliance.session.connect = AsyncMock(side_effect=ConnectionFailedError)
    appliance_mock = appliance_class(appliance)
    monkeypatch.setattr(coordinator, "Appliance", appliance_mock)

    # The mock appliance above is decoupled from what the config entry itself
    # carries (HomeAppliance is fully replaced by appliance_mock, which
    # ignores its description= kwarg) - coordinator.py reads the appliance
    # type from config_entry.data, not from the constructed appliance, so
    # the entry's own description needs the same type override too.
    config_data = deepcopy(MOCK_CONFIG_DATA)
    config_data[CONF_DESCRIPTION] = description
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=config_data,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)

    assert entry.state is ConfigEntryState.LOADED

    await hass.config_entries.async_unload(entry.entry_id)


async def test_washer_expected_offline_on_fresh_restart(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    A fresh HA restart must not make a simply-off washer look broken.

    Confirmed live on fork issue #7: entities showed Unavailable after every
    HA restart while the washer was just powered off, since last_close_code
    lives on the in-memory session and resets to None on every fresh
    process start - before this process has witnessed any close code at
    all, let alone specifically 1000. expected_offline used to require
    proof of a clean code-1000 close, so "no evidence yet" was wrongly
    treated the same as "known bad".
    """
    description = deepcopy(DEVICE_DESCRIPTION)
    description["info"]["type"] = "Washer"
    appliance = make_appliance(description)
    appliance.session.connect = AsyncMock(side_effect=ConnectionFailedError)
    appliance.session.connected = False
    appliance.session.close_code = None
    appliance_mock = appliance_class(appliance)
    monkeypatch.setattr(coordinator, "Appliance", appliance_mock)

    config_data = deepcopy(MOCK_CONFIG_DATA)
    config_data[CONF_DESCRIPTION] = description
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=config_data,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)
    coord = entry.runtime_data.coordinator

    assert coord.expected_offline is True

    # A confirmed non-clean close code still correctly reports as not expected.
    appliance.session.close_code = 1006
    assert coord.expected_offline is False

    # Actually connected must never read as expected_offline - confirmed live on fork issue
    # #21: a connection has no close code, so a fully-connected, always-online washer was
    # getting force_off_*/clear_on_expected_offline entities (switch_power_state,
    # sensor_power_state, ...) stuck at their offline placeholder forever.
    appliance.session.connected = True
    appliance.state = ConnectionState.CONNECTED
    appliance.session.close_code = None
    assert coord.expected_offline is False
    appliance.session.close_code = 1000
    assert coord.expected_offline is False


async def test_setup_entry_non_laundry_connect_failure_not_ready(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """
    Non-laundry appliances raise ConfigEntryNotReady if unreachable at setup.

    Raised as UpdateFailed, not ConfigEntryNotReady directly - confirmed live
    on fork issue #30: ConfigEntryNotReady isn't a ConfigEntryError subclass,
    so HA's own __wrap_async_setup() doesn't recognize it as an expected
    setup failure and logs a full ERROR-level traceback via "Unexpected
    error fetching %s data" on every single retry while the appliance stays
    unreachable, before discarding it and raising its own ConfigEntryNotReady
    anyway. UpdateFailed is handled quietly and still ends up as
    ConfigEntryNotReady for the config entry.
    """
    monkeypatch.setattr(coordinator, "SETUP_CONNECT_RETRY_DELAY", 0)
    appliance = make_appliance(DEVICE_DESCRIPTION)
    appliance.session.connect = AsyncMock(side_effect=ConnectionFailedError)
    appliance_mock = appliance_class(appliance)
    monkeypatch.setattr(coordinator, "Appliance", appliance_mock)

    entry = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG_DATA,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_RETRY
    # Every attempt was exhausted, not just one, before giving up.
    assert appliance.session.connect.await_count == coordinator.SETUP_CONNECT_ATTEMPTS
    assert "Unexpected error fetching" not in caplog.text


async def test_setup_entry_non_laundry_retries_transient_connect_failure(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A single momentary connect failure at setup is retried, not fatal on its own."""
    monkeypatch.setattr(coordinator, "SETUP_CONNECT_RETRY_DELAY", 0)
    appliance = make_appliance(DEVICE_DESCRIPTION)
    appliance.session.connect = AsyncMock(side_effect=[ConnectionFailedError, None])
    appliance_mock = appliance_class(appliance)
    monkeypatch.setattr(coordinator, "Appliance", appliance_mock)

    entry = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG_DATA,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert appliance.session.connect.await_count == 2


async def test_setup_entry_rejected_key_starts_reauth(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An appliance that rejects the stored key on every setup attempt asks for a new profile."""
    monkeypatch.setattr(coordinator, "SETUP_CONNECT_RETRY_DELAY", 0)
    appliance = make_appliance(DEVICE_DESCRIPTION)
    appliance.session.connect = AsyncMock(side_effect=AuthenticationError)
    monkeypatch.setattr(coordinator, "Appliance", appliance_class(appliance))

    entry = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG_DATA,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]
    assert flows[0]["context"]["entry_id"] == entry.entry_id


async def test_setup_entry_one_rejected_key_is_retried(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    A single rejected key at setup doesn't start reauth.

    A TLS appliance that resets the connection during the handshake counts as rejecting the
    key, and so can a one-off network glitch.
    """
    monkeypatch.setattr(coordinator, "SETUP_CONNECT_RETRY_DELAY", 0)
    appliance = make_appliance(DEVICE_DESCRIPTION)
    appliance.session.connect = AsyncMock(side_effect=[AuthenticationError, ConnectionFailedError])
    monkeypatch.setattr(coordinator, "Appliance", appliance_class(appliance))

    entry = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG_DATA,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert hass.config_entries.flow.async_progress_by_handler(DOMAIN) == []


async def test_laundry_reconnects_through_the_library_with_a_short_wait(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Washers connect with start() and a capped library backoff, not a poll of their own."""
    description = deepcopy(DEVICE_DESCRIPTION)
    description["info"]["type"] = "Washer"
    appliance = make_appliance(description)
    appliance.session.connect = AsyncMock(side_effect=ConnectionFailedError)
    appliance_mock = appliance_class(appliance)
    monkeypatch.setattr(coordinator, "Appliance", appliance_mock)

    config_data = deepcopy(MOCK_CONFIG_DATA)
    config_data[CONF_DESCRIPTION] = description
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=config_data,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)

    assert entry.state is ConfigEntryState.LOADED
    assert appliance_mock.call_args.kwargs["reconnect_max_delay"] == (
        coordinator.LAUNDRY_RECONNECT_MAX_DELAY
    )
    appliance.start.assert_awaited_once_with()
    assert entry.runtime_data.coordinator.connected is False

    await hass.config_entries.async_unload(entry.entry_id)


async def test_nudge_reconnect_skips_the_backoff(
    hass: HomeAssistant,
    mock_appliance: Appliance,
) -> None:
    """The mDNS nudge asks home-disconnect to retry now; it doesn't connect by itself."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG_DATA,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    coord = entry.runtime_data.coordinator

    connect_calls_before = mock_appliance.session.connect.call_count
    coord.async_nudge_reconnect()
    await hass.async_block_till_done()

    assert mock_appliance.session.connect.call_count == connect_calls_before
    mock_appliance.session.retry_now.assert_called_once_with()


async def test_setup_entry_washer_dryer_combo_connect_failure_is_non_blocking(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    WasherDryer combos are exempt, same as standalone washers/dryers.

    Combo behavior isn't consistent across models - one checked (WNC254A0BY)
    stays connected while powered off, but upstream issue #426 confirms
    another (WDU28512) drops offline like a standalone unit. Included in the
    exemption either way, since it's harmless for a model that happens to
    stay connected - the previous "not exempt" behavior gave WDU28512-style
    combos a false setup error whenever they were simply powered off.
    """
    description = deepcopy(DEVICE_DESCRIPTION)
    description["info"]["type"] = "WasherDryer"
    appliance = make_appliance(description)
    appliance.session.connect = AsyncMock(side_effect=ConnectionFailedError)
    appliance_mock = appliance_class(appliance)
    monkeypatch.setattr(coordinator, "Appliance", appliance_mock)

    config_data = deepcopy(MOCK_CONFIG_DATA)
    config_data[CONF_DESCRIPTION] = description
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=config_data,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)

    assert entry.state is ConfigEntryState.LOADED

    await hass.config_entries.async_unload(entry.entry_id)


def _make_zeroconf_discovery_info(host: str) -> ZeroconfServiceInfo:
    return ZeroconfServiceInfo(
        ip_address=ip_address(host),
        ip_addresses=[ip_address(host)],
        port=80,
        hostname="mock-host.local.",
        type="_homeconnect._tcp.local.",
        name="MOCK-NAME._homeconnect._tcp.local.",
        properties={
            "id": MOCK_TLS_DEVICE_ID,
            "vib": "Fake_vib",
            "brand": "Fake_Brand",
            "type": "Washer",
        },
    )


async def test_zeroconf_nudges_reconnect_for_loaded_laundry_entry(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Re-announcing at the same IP nudges an immediate reconnect, not just a reload."""
    description = deepcopy(DEVICE_DESCRIPTION)
    description["info"]["type"] = "Washer"
    appliance = make_appliance(description)
    appliance.session.connect = AsyncMock(side_effect=ConnectionFailedError)
    appliance_mock = appliance_class(appliance)
    monkeypatch.setattr(coordinator, "Appliance", appliance_mock)

    config_data = deepcopy(MOCK_CONFIG_DATA)
    config_data[CONF_DESCRIPTION] = description
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=config_data,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_ZEROCONF},
        data=_make_zeroconf_discovery_info(config_data[CONF_HOST]),
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    appliance.session.retry_now.assert_called_once_with()


async def test_zeroconf_does_not_nudge_unloaded_entry(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No coordinator to nudge (and no crash) when the matching entry isn't loaded."""
    description = deepcopy(DEVICE_DESCRIPTION)
    description["info"]["type"] = "Washer"
    appliance = make_appliance(description)
    appliance_mock = appliance_class(appliance)
    monkeypatch.setattr(coordinator, "Appliance", appliance_mock)

    config_data = deepcopy(MOCK_CONFIG_DATA)
    config_data[CONF_DESCRIPTION] = description
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=config_data,
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.config_entries.async_unload(entry.entry_id)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_ZEROCONF},
        data=_make_zeroconf_discovery_info(config_data[CONF_HOST]),
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def _setup_with_finish_in(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> str:
    """Set up an appliance that has FinishInRelative; returns its device ID."""
    description = deepcopy(DEVICE_DESCRIPTION)
    description["option"].append(
        {"uid": 405, "name": "BSH.Common.Option.FinishInRelative", "access": "readWrite"}
    )
    appliance = make_appliance(description)
    monkeypatch.setattr(coordinator, "Appliance", appliance_class(appliance))
    data = {**MOCK_CONFIG_DATA, CONF_DESCRIPTION: description}
    entry = MockConfigEntry(domain=DOMAIN, data=data, unique_id=MOCK_TLS_DEVICE_ID)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    device_registry = dr.async_get(hass)
    if hasattr(device_registry, "async_get_device_by_identifier"):
        device = device_registry.async_get_device_by_identifier(
            (DOMAIN, MOCK_TLS_DEVICE_ID), entry.entry_id
        )
    else:
        device = device_registry.async_get_device(identifiers={(DOMAIN, MOCK_TLS_DEVICE_ID)})
    assert device is not None
    return device.id


@pytest.mark.parametrize(
    ("service", "data"),
    [
        ("set_start_in", {}),
        ("set_finish_in", {}),
        ("set_start_in", {"start_in": "soon"}),
        ("set_finish_in", {"finish_in": {"minutes": -5}}),
        ("start_program", {"options": "not a mapping"}),
    ],
)
async def test_service_data_is_validated(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, service: str, data: dict[str, Any]
) -> None:
    """Missing or malformed fields are refused before the handler runs."""
    device_id = await _setup_with_finish_in(hass, monkeypatch)
    with pytest.raises(probatio.Invalid):
        await hass.services.async_call(
            DOMAIN, service, {"device_id": device_id} | data, blocking=True
        )


async def test_service_needs_a_target(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> None:
    """An action without any target is refused before the handler runs."""
    await _setup_with_finish_in(hass, monkeypatch)
    with pytest.raises(probatio.Invalid):
        await hass.services.async_call(
            DOMAIN, "set_start_in", {"start_in": {"minutes": 1}}, blocking=True
        )


async def test_service_on_unloaded_entry(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An action for an appliance whose entry isn't loaded raises a translated error."""
    device_id = await _setup_with_finish_in(hass, monkeypatch)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED

    with pytest.raises(ServiceValidationError) as exc_info:
        await hass.services.async_call(
            DOMAIN,
            "set_start_in",
            {"device_id": device_id, "start_in": {"minutes": 1}},
            blocking=True,
        )
    assert exc_info.value.translation_key == "entry_not_loaded"


async def test_set_finish_in_uses_the_library(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """set_finish_in hands the duration to Appliance.set_finish_in, fallback included."""
    device_id = await _setup_with_finish_in(hass, monkeypatch)
    with patch("home_disconnect.Appliance.set_finish_in", AsyncMock()) as set_finish_in:
        await hass.services.async_call(
            DOMAIN,
            "set_finish_in",
            {"device_id": device_id, "finish_in": {"hours": 1, "minutes": 30}},
            blocking=True,
        )
    set_finish_in.assert_awaited_once_with(5400)


@pytest.mark.parametrize(
    ("error", "selected_program", "translation_key"),
    [
        (AccessError("No program is selected"), None, "no_program_selected"),
        (AccessError("The appliance didn't open a window"), ANY, "finish_in_not_writable"),
        (ResponseError(541, "/ro/values"), ANY, "start_program_error"),
    ],
)
async def test_set_finish_in_errors(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    selected_program: object,
    translation_key: str,
) -> None:
    """The library's errors come out as translated service errors, told apart by state."""
    device_id = await _setup_with_finish_in(hass, monkeypatch)
    with (
        patch("home_disconnect.Appliance.set_finish_in", AsyncMock(side_effect=error)),
        patch(
            "home_disconnect.Appliance.selected_program",
            new_callable=PropertyMock,
            return_value=selected_program,
        ),
        pytest.raises(ServiceValidationError) as exc_info,
    ):
        await hass.services.async_call(
            DOMAIN,
            "set_finish_in",
            {"device_id": device_id, "finish_in": {"minutes": 1}},
            blocking=True,
        )
    assert exc_info.value.translation_key == translation_key


async def test_start_program_remote_start_not_allowed(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """start_program says to allow remote start at the appliance when the library refuses."""
    device_id = await _setup_with_finish_in(hass, monkeypatch)
    with (
        patch("home_disconnect.Appliance.selected_program", new_callable=PropertyMock),
        patch(
            "home_disconnect.Appliance.start_program",
            AsyncMock(side_effect=RemoteStartNotAllowedError("off")),
        ),
        pytest.raises(HomeAssistantError) as exc_info,
    ):
        await hass.services.async_call(
            DOMAIN, "start_program", {"device_id": device_id}, blocking=True
        )
    assert exc_info.value.translation_key == "remote_start_not_allowed"
    assert exc_info.value.translation_placeholders == {"device_name": "Fake_brand HomeAppliance"}


async def test_start_program_named_with_options(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A named program starts with only the given options, also when none is selected."""
    device_id = await _setup_with_finish_in(hass, monkeypatch)
    with patch("home_disconnect.Appliance.start_program", AsyncMock()) as start_program:
        await hass.services.async_call(
            DOMAIN,
            "start_program",
            {
                "device_id": device_id,
                "program": "Test.Program.Program1",
                "options": {"BSH.Common.Option.FinishInRelative": 3600},
            },
            blocking=True,
        )
    (program,) = start_program.await_args.args
    assert program.name == "Test.Program.Program1"
    options = start_program.await_args.kwargs["options"]
    assert {entity.name: value for entity, value in options.items()} == {
        "BSH.Common.Option.FinishInRelative": 3600
    }
    assert start_program.await_args.kwargs["include_current_options"] is False


@pytest.mark.parametrize(
    ("data", "translation_key"),
    [
        ({"program": "Test.Program.Missing"}, "program_not_available"),
        ({"options": {"Test.Option.Missing": 1}}, "option_not_available"),
    ],
)
async def test_start_program_unknown_name(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    data: dict[str, Any],
    translation_key: str,
) -> None:
    """An unknown program or option name is a translated error, and nothing is sent."""
    device_id = await _setup_with_finish_in(hass, monkeypatch)
    with (
        patch("home_disconnect.Appliance.start_program", AsyncMock()) as start_program,
        pytest.raises(ServiceValidationError) as exc_info,
    ):
        await hass.services.async_call(
            DOMAIN, "start_program", {"device_id": device_id, **data}, blocking=True
        )
    assert exc_info.value.translation_key == translation_key
    start_program.assert_not_awaited()


@pytest.mark.parametrize(
    ("power_state_range", "platform"),
    [(None, "select"), ([0, 2], "switch")],
)
async def test_saved_power_state_range(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    power_state_range: list[int] | None,
    platform: str,
) -> None:
    """
    The power state range saved at setup decides between the power switch and select.

    Fork issue #202: the profile had no range, so the washer got a select with Standby,
    which it doesn't accept. With the range it reported at setup, it gets the switch.
    """
    description = deepcopy(DEVICE_DESCRIPTION)
    description["setting"].append(
        {
            "uid": 539,
            "name": POWER_STATE,
            "available": True,
            "access": Access.READ_WRITE,
            "enumeration": {"0": "MainsOff", "2": "On", "3": "Standby"},
        }
    )
    monkeypatch.setattr(coordinator, "Appliance", appliance_class(make_appliance(description)))
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            **MOCK_CONFIG_DATA,
            CONF_DESCRIPTION: description,
            CONF_POWER_STATE_RANGE: power_state_range,
        },
        unique_id=MOCK_TLS_DEVICE_ID,
    )
    entry.add_to_hass(hass)

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    keys = {
        description.key
        for descriptions in entry.runtime_data.available_entity_descriptions.values()
        for description in descriptions
    }
    assert {"select_power_state", "switch_power_state"} & keys == {f"{platform}_power_state"}
