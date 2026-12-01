# Home Connect Local

[![Latest release](https://img.shields.io/github/v/release/vemboy200/homeconnect_local_hass?label=latest%20release)](https://github.com/vemboy200/homeconnect_local_hass/releases/latest)
[![Latest beta](https://img.shields.io/github/v/release/vemboy200/homeconnect_local_hass?include_prereleases&label=latest%20beta)](https://github.com/vemboy200/homeconnect_local_hass/releases)
[![Downloads](https://img.shields.io/github/downloads/vemboy200/homeconnect_local_hass/total?label=downloads)](https://github.com/vemboy200/homeconnect_local_hass/releases)

> [!NOTE]
> This README covers the basics. For everything else (installation details, troubleshooting, automation examples, supported functions) see the [docs folder](docs).

The **Home Connect Local** allows users to integrate their home appliances supporting the [Home Connect](https://www.home-connect.com/global) standard for Bosch and Siemens using direct communication over the local network.

## At a Glance

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=homeconnect_ws)

- **[IoT Class](https://www.home-assistant.io/blog/2016/02/12/classifying-the-internet-of-things/#classifiers):** Local Push
- **[Secondary IoT Class](https://github.com/vemboy200/home-assistant.io/blob/iot-class-revamp-p3/source/_docs/iot_class.markdown) (unoffical thing):** Local Polling: The WiFi signal-strength diagnostic sensor is polled every hour
- **[Internet Requirement](https://github.com/vemboy200/home-assistant.io/blob/iot-class-revamp-p3/source/_docs/requires_internet.markdown) (unoffical thing):** Setup: obtaining your appliance's encryption keys via the [Home Connect Profile Downloader](https://github.com/bruestel/homeconnect-profile-downloader) needs a one-time connection to the Home Connect cloud. Day-to-day operation after that is entirely local and works without an internet connection (see [this idea](docs/development/emulated-cloud-setup.md) for removing even that)
- **[Quality Scale](https://www.home-assistant.io/docs/quality_scale/#-platinum):** 🏆 Platinum
- Current Maintainer: [@vemboy200](https://github.com/vemboy200)
- Original Maintainer: [@chris-mc1](https://github.com/chris-mc1)
- [View known issues](https://github.com/vemboy200/homeconnect_local_hass/issues)
- [Request a feature](docs/integration/support-and-troubleshooting.md#requesting-a-new-feature)
- [home-disconnect](https://github.com/vemboy200/home-disconnect) - the MIT-licensed library this integration talks to appliances through, a reimplementation of the local WebSocket protocol

## Install the Integration

1. Click the button below. Home Assistant opens this repository in the Marketplace and offers to add it, since it isn't in the Marketplace catalog. You can also go to **Settings** > **Marketplace**, select **Add from link** and enter `vemboy200/homeconnect_local_hass`.

    [![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=vemboy200&repository=homeconnect_local_hass&category=integration)

2. Install the integration. A first install loads right away, so you can add your appliances without restarting. Updates need a restart, and the Marketplace asks for one.

> [!NOTE]
> The Marketplace was added in Home Assistant 2026.11. On 2026.10, the same button opens HACS instead: add this repository as a [custom repository](https://hacs.xyz/docs/faq/custom_repositories/), download it and restart Home Assistant.

### Switching from chris-mc1's version

Both versions install into the same folder and use the same `homeconnect_ws` domain. This version converts the appliances chris-mc1's version set up on its first start, and their devices and entities keep their IDs. Entities this version handles differently can show up under a new name, with the old one left unavailable; you can remove those. The conversion is one-way: to go back, restore a backup or add your appliances again.

**Home Assistant 2026.11 and newer (Marketplace):** the Marketplace can't switch between two repositories for the same integration yet. It only uninstalls `chris-mc1/homeconnect_local_hass` after you delete its appliances under **Settings** > **Devices & services**, and it doesn't install this repository while that one is installed. So switching means deleting your appliances, installing this repository and adding them again, which gives you new devices and entities. There's a [feature request](https://github.com/orgs/home-assistant/discussions/5394) to switch without deleting anything.

**Home Assistant 2026.10 (HACS):**

1. Make a backup of Home Assistant.
2. In HACS, remove the `chris-mc1/homeconnect_local_hass` repository. Don't delete the integration or its appliances under **Settings** > **Devices & services**.
3. Add and install this repository as described above.
4. Restart Home Assistant.

## Prerequisites

To use this integration, you must first create a Home Connect account and connect your appliances.

## Supported Devices

Any Home Connect device that
1. Allows a local connection (not all do) - see [Getting started](docs/integration/getting-started.md#supported-devices) for the full breakdown of what's confirmed working
2. Is on the same local network as your Home Assistant instance

## Documentation

- **[Getting started](docs/integration/getting-started.md)** — installation and supported devices
- **[Supported functions](docs/integration/supported-functions.md)** — full entity list by appliance type
- **[Use cases and automation examples](docs/integration/use-cases-and-automation-examples.md)**
- **[Support & Troubleshooting](docs/integration/support-and-troubleshooting.md)** — known limitations, requesting a feature, debug logging
- **[Other stuff](docs/integration/other-stuff.md)** — profile export, data updates, actions, integration removal
- **[Important terms](docs/important-terms.md)**

## AI Use Disclaimer

The current maintainer uses AI assistance in development (see [CONTRIBUTING.md](CONTRIBUTING.md#ai-notice)); all changes are tested against real or simulated hardware before a stable release.
