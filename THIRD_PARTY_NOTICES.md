# Credits and binary provenance

This is a Lidar-specific assembly of existing boot-chain work, preserved device payloads, and a new guarded installer. It is not an official Amazon, Koboreru, or Kaeru release.

- [Kaeru](https://github.com/R0rt1z2/kaeru): upstream ARMv7 MediaTek bootloader work. The historical board source retains its AGPL-3.0-or-later identifier. The RAM-map-fixed binary is a preserved custom Lidar artifact, not a build claimed to match current upstream source.
- [Kamakiri](https://github.com/R0rt1z2/kamakiri): host transport, pinned at `77122812f02562ca19cfba78ba32ef64ce324b69`. The ZIP includes its Python modules, so Git/submodule setup isn't needed to use it.
- Koboreru/amonet: the preserved compact TEE1 loader and related BROM handoff work used in the tested chain. This kit is not the complete upstream Koboreru distribution.
- `brom-payload/` includes existing MediaTek driver and other third-party source. Copyright and license notices inside those files still apply. `nanoprintf.h` includes its own licensing terms.
- The 2019 BOOT0 reference contains stock Amazon/MediaTek firmware. It is a required reference artifact, not original project code or an open-source firmware claim.

The available baseline source does not reproduce the preserved Kaeru or TEE1 binaries. This bundle does not grant additional rights to third-party material or claim that all files share one license. Python, PyUSB, libusb-package, UsbDk, and Android Platform-Tools are separate prerequisites downloaded from their providers.
