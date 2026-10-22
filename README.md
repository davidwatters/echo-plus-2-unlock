# Echo Plus 2 unlock — v0.2.1

This is a bootloader unlock kit for the **Amazon Echo Plus 2nd generation**, codenamed **Lidar**. It gets you to unlocked Kaeru fastboot. It does not install a new operating system, Wi-Fi setup, SSH, audio services, or Zigbee firmware.

Download **echo-plus-2-bootchain-v0.2.1.zip** from [the release page](https://github.com/davidwatters/echo-plus-2-unlock/releases/tag/v0.2.1). Don't use GitHub's automatic “Source code” ZIP; it leaves out the bundled USB transport.

## What are Koboreru and Kaeru?

Koboreru supplies the loader placed in `tee1`. It hands control to a Lidar-specific version of Kaeru stored in `expdb`. Kaeru is the part that gives you unlocked fastboot. The older 2019 preloader is needed for this boot chain.

The script installs those pieces in one BROM session. BROM is the chip's low-level USB recovery mode; you still need to put the Echo into that mode yourself.

**Only the RAM-map-fixed Kaeru is used.** The older baseline Kaeru is not included in the release ZIP and is not an installer option.

## Before you start

This is for Lidar only, not a regular Echo 2 or an Echo Plus 1. Use stable power and a USB data cable. Disconnect other MediaTek devices and close other flashing tools.

Flashing can leave the Echo unable to boot. The script saves full backups of the three areas it changes, but those are not a full-device backup. Keep an independent full backup if you need to preserve everything. An unknown firmware warning is not proof that a device is compatible.

## Install

- [Windows instructions and download links](docs/ONE_SESSION_BOOTCHAIN_INSTALL.md#windows)
- [Linux instructions](docs/ONE_SESSION_BOOTCHAIN_INSTALL.md#linux)
- [What the script does and how to check fastboot](docs/ONE_SESSION_BOOTCHAIN_INSTALL.md#what-happens-next)

The script checks the files and partition layout, saves backups, then asks before writing anything. If BOOT0 is unknown, it warns you and asks for a second, hash-specific approval. Pressing Enter does not approve it.

## What's been tested?

The owner has confirmed an installed Lidar reaching fastboot with `unlock_status: true` and `kaeru v2.0.0-g8d24a1a-dirty`. The new unknown-BOOT0 approval path is tested offline, not on another physical unit. The Linux steps have not had a fresh hardware test.

These are preserved working binaries, not a fully reproducible source build. See [the technical notes](docs/BOOT_CHAIN_REQUIREMENTS.md) and [credits](THIRD_PARTY_NOTICES.md).

Older individual flashing tools remain in the repository for reference. Don't mix their instructions with this release's combined installer.
