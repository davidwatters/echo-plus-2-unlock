# Lidar boot-chain kit v0.2.1

Use **echo-plus-2-bootchain-v0.2.1.zip**, not the automatic source archive.

This adds optional Windows Zadig/WinUSB steps for an Echo that reaches fastboot but isn't detected by the Windows fastboot tool. Skip those steps if fastboot already works. BROM still uses UsbDk.

The device payloads are unchanged from v0.2.0: **RAM-map-fixed Kaeru only**, the paired TEE1 loader, and the 2019 BOOT0 reference. The unknown-BOOT0 warning and hash-specific approval are included. The ZIP contains the installer, pinned USB transport, payloads, checksums, and simple Windows/Linux instructions with download links.

[Read the instructions](https://github.com/davidwatters/echo-plus-2-unlock/blob/v0.2.1/docs/ONE_SESSION_BOOTCHAIN_INSTALL.md) before flashing. This is a boot-chain kit, not a full Echo operating-system setup.

All 15 offline tests passed from the extracted ZIP. An earlier installed Lidar was confirmed reaching unlocked Kaeru fastboot by the owner. The new unknown-hash approval flow, Linux instructions, and optional Zadig procedure do not have a fresh hardware test.
