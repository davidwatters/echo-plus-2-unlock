# Boot-chain notes for v0.2.0

Use [the Windows/Linux guide](ONE_SESSION_BOOTCHAIN_INSTALL.md) to install. These are technical notes, not an alternative flashing procedure.

## The pieces

- The pinned Kamakiri host transport loads the BROM stages into RAM for the maintenance session. These stages are not the persistent bootloader.
- BOOT0 holds the preloader. This kit uses the preserved `20190926_195940` reference, SHA-256 `ab0869c0820131920bbbc9a4a74d754ac222e7ca232e76cc21a81b3fe4a70cd1`.
- The compact Koboreru loader goes at the beginning of `tee1`, a separate user-area partition. It transfers control to Kaeru in `expdb`.
- Kaeru supplies the Lidar-specific unlocked fastboot path. The only installer input is `lidar-kaeru-fastboot-rammap-fixed.bin`, SHA-256 `1ab8c5c02b1a0db732ad220243d9d20eca3540632784d815d5363e793aadbd73`.

The TEE1 payload is 1,119,760 bytes; the partition is 5 MiB. The script pads only the last payload sector and leaves the rest alone. It also preserves bytes after Kaeru's payload in `expdb`.

## Provenance and limits

The RAM-map-fixed binary is preserved from the working-fastboot snapshot. The available `source/lidar-board-kaeru-baseline.c` is historical baseline source, **not** a recipe that reproduces the fixed binary. The TEE1 loader is also a preserved binary. This release does not claim complete corresponding source or a reproducible build for either artifact.

The older `artifacts/lidar-kaeru-known-good.bin` remains in the repository for research reference. It is excluded from the release ZIP and cannot pass this installer's Kaeru hash check.

The owner reported a completed Lidar installation reaching unlocked fastboot and reporting `kaeru v2.0.0-g8d24a1a-dirty` on 2026-10-22. The new unknown-BOOT0 override has offline fake-device tests, not a fresh hardware test. The Linux instructions have not had a fresh hardware test. Matching a product name alone does not prove compatibility with every revision.

Unknown BOOT0 approval does not bypass structural, partition-layout, payload-integrity, or write-verification checks. It does authorize replacing the entire saved 4 MiB BOOT0, so don't assume an unfamiliar image contains no device-specific data.

[Earlier TEE1 research notes](TEE1_PREVIOUS_PLUS2_HISTORY.md) describe separate historical paths, including a snapshot that retained stock TEE1. They are not instructions for this paired-loader release.
