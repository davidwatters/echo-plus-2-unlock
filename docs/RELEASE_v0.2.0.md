# Lidar boot-chain kit v0.2.0

Use **echo-plus-2-bootchain-v0.2.0.zip**, not the automatic source archive.

- One BROM session installs the paired TEE1 loader, **RAM-map-fixed Kaeru only**, and the 2019 BOOT0 reference when needed.
- Unknown BOOT0 now gives a warning and lets you approve that exact hash after the full backups are saved. A separate install confirmation is still required.
- The installer handles Windows USB DLL loading. Windows and Linux steps and official Windows download links are included.
- The ZIP includes the pinned USB transport and all five device payloads. It excludes private backups, credentials, and the older baseline Kaeru.

[Read the instructions](https://github.com/davidwatters/echo-plus-2-unlock/blob/v0.2.0/docs/ONE_SESSION_BOOTCHAIN_INSTALL.md) before flashing. This is a boot-chain kit, not a full Echo operating-system setup.

An earlier installed Lidar was confirmed reaching unlocked Kaeru fastboot by the owner. The new unknown-hash approval flow is offline-tested; this release does not claim a new hardware test or universal Lidar revision support. Linux instructions have not had a fresh hardware test.
