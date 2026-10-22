#!/usr/bin/env python3
"""Single-session Lidar BROM installer. Default is offline validation only.

Writes only BOOT0, the RAM-map-fixed Kaeru prefix of expdb, and the padded
Koboreru prefix of tee1. Never writes MISC, BOOT1, RPMB, or reboots.
"""

import argparse
import hashlib
import json
import os
import struct
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = '0.2.0'
SECTOR = 512
BOOT_SIZE = 4 * 1024 * 1024
OLD_SHA = 'ab0869c0820131920bbbc9a4a74d754ac222e7ca232e76cc21a81b3fe4a70cd1'
NEW_SHA = 'd5c5192efc025b7415a7251a6b132fbd3ee90a2ea51dea1dd0d54bf928117d65'
JUNE_2023_SHA = '254c93727d79dfd55a25c2fde93cee595ee982f853e80895dd5541184cc77c21'
# Exact reviewed images, not approval based on an editable date string.
# June build added after backup inspection and explicit owner approval.
DOWNGRADE_BUILDS = {
    NEW_SHA: '20231103_093456',
    JUNE_2023_SHA: '20230607_235122',
}
LAYOUT = {'expdb': (30720, 20480), 'tee1': (8192, 10240)}
FILES = {
    'stage1': ('brom-payload/stage1/stage1.bin',
               '5e1ffc99355dee201b49dd8c3db090ad51247746005a40729a02e03ff5e4d0ba'),
    'stage2': ('brom-payload/stage2/stage2.bin',
               '8636dcdc0ab2b206284702d8959aff7e9600ee0bab40939d0c4008b013b5df96'),
    'boot0': ('lidar_2019_preloader_downgrade_boot0.bin', OLD_SHA),
    'kaeru': ('evidence/working-fastboot-20260928/lidar-kaeru-fastboot-rammap-fixed.bin',
              '1ab8c5c02b1a0db732ad220243d9d20eca3540632784d815d5363e793aadbd73'),
    'tee1': ('artifacts/lidar-koboreru-tee1.img',
             '95ecb55ce28c9e5e54001e3328770277748f33b015d51297ab8a54e6f1380bf5'),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def windows_usb_runtime():
    """Keep the returned DLL-directory handle alive for the entire USB session."""
    if os.name != 'nt':
        return None
    if struct.calcsize('P') != 8:
        raise RuntimeError('Use 64-bit Python and 64-bit UsbDk on Windows')
    try:
        import libusb_package
        library = libusb_package.get_library_path()
    except ImportError as exc:
        raise RuntimeError('Install Windows dependencies: python -m pip install -r requirements-windows.txt') from exc
    if not library or not Path(library).is_file():
        raise RuntimeError('libusb-package does not contain a usable libusb DLL')
    handle = os.add_dll_directory(str(Path(library).parent))
    import usb.backend.libusb1
    if usb.backend.libusb1.get_backend(find_library=lambda _: 'libusb-1.0.dll') is None:
        handle.close()
        raise RuntimeError('Could not load the Windows libusb-1.0.dll')
    return handle


def validate_assets():
    assets = {}
    for name, (relative, digest) in FILES.items():
        data = (ROOT / relative).read_bytes()
        if sha(data) != digest:
            raise RuntimeError(f'{name}: checksum mismatch: {ROOT / relative}')
        assets[name] = data
        print(f'[FILE] {name}: {len(data)} bytes, SHA256 {digest}')
    if len(assets['boot0']) != BOOT_SIZE or not assets['boot0'].startswith(b'EMMC_BOOT'):
        raise RuntimeError('Invalid 2019 BOOT0 image')
    if not 0 < len(assets['stage1']) < 0xA00:
        raise RuntimeError('Invalid stage1 size')
    if not 0 < len(assets['stage2']) <= 0x200000:
        raise RuntimeError('Invalid stage2 size')
    for name, part in [('kaeru', 'expdb'), ('tee1', 'tee1')]:
        if not 0 < len(assets[name]) <= LAYOUT[part][1] * SECTOR:
            raise RuntimeError(f'{name}: image exceeds target partition')
    return assets


def read_range(dev, start, count, label):
    data = bytearray()
    for i in range(count):
        if i % 16 == 0:
            dev.kick_watchdog()
        block = bytes(dev.emmc_read(start + i))
        if len(block) != SECTOR:
            raise RuntimeError(f'{label}: short read at LBA {start + i}')
        data.extend(block)
        if i % 1024 == 0:
            print(f'[{label}] {i}/{count}', flush=True)
    return bytes(data)


def save_new(path, data):
    with path.open('xb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    if path.read_bytes() != data:
        raise RuntimeError(f'Backup disk verification failed: {path}')


def read_gpt(dev):
    """Validate primary header and full entry-array CRC, not just four sectors."""
    header = read_range(dev, 1, 1, 'GPT header')
    size = struct.unpack_from('<I', header, 12)[0]
    if header[:8] != b'EFI PART' or not 92 <= size <= SECTOR:
        raise RuntimeError('Invalid GPT header')
    check = bytearray(header[:size])
    expected = struct.unpack_from('<I', check, 16)[0]
    check[16:20] = b'\0' * 4
    if zlib.crc32(check) != expected:
        raise RuntimeError('GPT header CRC mismatch')
    lba, count, entry_size, crc = struct.unpack_from('<QIII', header, 72)
    first_usable, last_usable = struct.unpack_from('<QQ', header, 40)
    if not (2 <= lba < first_usable and 1 <= count <= 4096
            and entry_size == 128 and lba + (count * entry_size + 511) // 512 <= first_usable):
        raise RuntimeError('Unsupported GPT entry geometry')
    entries = read_range(dev, lba, (count * entry_size + 511) // 512,
                         'GPT entries')[:count * entry_size]
    if zlib.crc32(entries) != crc:
        raise RuntimeError('GPT entry-array CRC mismatch')
    parts = {}
    ranges = []
    for offset in range(0, len(entries), entry_size):
        entry = entries[offset:offset + entry_size]
        if entry[:16] == b'\0' * 16:
            continue
        name = entry[56:128].decode('utf-16le').rstrip('\0')
        start, end = struct.unpack_from('<QQ', entry, 32)
        if name in parts or not first_usable <= start <= end <= last_usable:
            raise RuntimeError('Invalid or duplicate GPT entry')
        if any(start <= other_end and other_start <= end for other_start, other_end in ranges):
            raise RuntimeError('Overlapping GPT entries')
        ranges.append((start, end))
        parts[name] = (start, end - start + 1)
    for name, expected_part in LAYOUT.items():
        if parts.get(name) != expected_part:
            raise RuntimeError(f'Unsupported {name} layout: {parts.get(name)}')
    return header, entries


def desired_prefix(before, payload, zero_pad=False):
    size = (len(payload) + 511) // 512 * 512
    if size > len(before):
        raise RuntimeError('Payload exceeds saved target')
    prefix = payload.ljust(size, b'\0') if zero_pad else payload + before[len(payload):size]
    return prefix + before[size:]


def write_verified(dev, part, start, before, after):
    if len(before) != len(after) or len(after) % SECTOR:
        raise RuntimeError('Invalid write geometry')
    dev.emmc_switch(part)
    changed = [i for i in range(len(after) // SECTOR)
               if before[i * SECTOR:(i + 1) * SECTOR] != after[i * SECTOR:(i + 1) * SECTOR]]
    # Keep the old BOOT0 first sector until the other sectors have been verified.
    if part == 1 and 0 in changed:
        changed.remove(0)
        changed.append(0)
    print(f'[WRITE] partition selector {part}, LBA {start}: {len(changed)} changed sectors')
    for i in changed:
        dev.kick_watchdog()
        block = after[i * SECTOR:(i + 1) * SECTOR]
        # Refuse if anything changed since the backup/preflight.
        if bytes(dev.emmc_read(start + i)) != before[i * SECTOR:(i + 1) * SECTOR]:
            raise RuntimeError(f'Target changed since backup at LBA {start + i}')
        dev.emmc_write(start + i, block)
        if bytes(dev.emmc_read(start + i)) != block:
            raise RuntimeError(f'Write verification failed at LBA {start + i}; DO NOT REBOOT')
    if read_range(dev, start, len(after) // SECTOR, 'Full verification') != after:
        raise RuntimeError('Full verification failed; DO NOT REBOOT')


def install(dev, assets, directory, write=False):
    dev.emmc_switch(0)
    header, entries = read_gpt(dev)
    save_new(directory / 'gpt-header.bin', header)
    save_new(directory / 'gpt-entries.bin', entries)
    dev.emmc_switch(1)
    boot = read_range(dev, 0, BOOT_SIZE // SECTOR, 'BOOT0 backup')
    save_new(directory / 'boot0.bin', boot)
    if len(boot) != BOOT_SIZE or boot[:9] != b'EMMC_BOOT' or boot[512:517] != b'BRLYT':
        raise RuntimeError('Invalid BOOT0 boot/layout header. Saved for review; no flash writes.')
    digest = sha(boot)
    unknown = digest != OLD_SHA and digest not in DOWNGRADE_BUILDS
    build = '20190926_195940' if digest == OLD_SHA else DOWNGRADE_BUILDS.get(digest, 'unknown')
    if unknown:
        print(f'WARNING: Unknown BOOT0 SHA256 {digest}')
        print('This firmware has not been identified by this installer. Compatibility is NOT established.')
        print('Continuing replaces the full 4 MiB BOOT0 with the pinned 2019 reference; it may fail to boot or lose BOOT0 data.')
        print('Full target backups will be saved before offering an explicit override. No flash writes yet.')
    else:
        print('[PRELOADER]', '2019 already installed; skip downgrade' if digest == OLD_SHA
              else f'Approved BOOT0 build {build}; downgrade to verified 2019 backup planned')
    dev.emmc_switch(0)
    originals = {}
    for name, (start, count) in LAYOUT.items():
        originals[name] = read_range(dev, start, count, f'{name} backup')
        save_new(directory / f'{name}.bin', originals[name])
    targets = {
        'boot0': assets['boot0'],
        'expdb': desired_prefix(originals['expdb'], assets['kaeru']),
        'tee1': desired_prefix(originals['tee1'], assets['tee1'], zero_pad=True),
    }
    manifest = {'created_utc': datetime.now(timezone.utc).isoformat(),
                'installer_version': VERSION,
                'recognized_boot0_build': build,
                'unknown_boot0': unknown,
                'before': {name: sha(data) for name, data in {'boot0': boot, **originals}.items()},
                'expected': {name: sha(data) for name, data in targets.items()},
                'assets': {name: sha(data) for name, data in assets.items()},
                'state': 'backups_verified_no_flash_writes'}
    save_new(directory / 'manifest.json', json.dumps(manifest, indent=2).encode())
    print(f'[BACKUPS] {directory}')
    if not write:
        print('CHECK COMPLETE. No eMMC data written.')
        return
    if unknown:
        phrase = f'APPROVE UNKNOWN BOOT0 {digest}'
        print('WARNING: Proceed only if you accept the unknown-firmware and recovery risks for this Lidar.')
        if input(f'Type {phrase} to approve THIS backed-up image (anything else cancels): ') != phrase:
            print('Unknown BOOT0 not approved. Cancelled. No eMMC data written.')
            return
        save_new(directory / 'UNKNOWN_BOOT0_APPROVAL.json', json.dumps({
            'approved_utc': datetime.now(timezone.utc).isoformat(),
            'boot0_sha256': digest, 'target_boot0_sha256': OLD_SHA,
            'installer_version': VERSION, 'approval': 'interactive_hash_specific',
        }, indent=2).encode())
    if input('Type INSTALL LIDAR BOOTCHAIN to authorize all three targets: ') != 'INSTALL LIDAR BOOTCHAIN':
        print('Cancelled. No eMMC data written.')
        return
    # Stage the dependent USER payloads first, activate the downgraded preloader last.
    for name in ('expdb', 'tee1'):
        write_verified(dev, 0, LAYOUT[name][0], originals[name], targets[name])
    write_verified(dev, 1, 0, boot, targets['boot0'])
    save_new(directory / 'SUCCESS.json', json.dumps(manifest['expected'], indent=2).encode())
    print('ALL THREE TARGETS VERIFIED. No reboot or boot-mode flag change performed.')
    print('Manually enter fastboot, then check unlock_status and oem kaeru-version.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', action='version', version=VERSION)
    parser.add_argument('--mode', choices=['validate', 'check', 'install'], default='validate',
                        help='validate: offline; check: BROM backups only; install: guarded writes')
    parser.add_argument('--backup-dir', type=Path,
                        help='new, nonexistent directory for this device/session')
    args = parser.parse_args()
    assets = validate_assets()
    modules = ROOT / 'third_party/kamakiri/modules'
    for name in ('device.py', 'load_payload.py'):
        if not (modules / name).is_file():
            raise RuntimeError('Missing pinned Kamakiri submodule')
    if args.mode == 'validate':
        print('OFFLINE VALIDATION PASSED. No USB access or device changes.')
        return
    # The imported transport looks up libusb-1.0.dll by basename. Python 3.8+
    # needs this explicit DLL directory; PATH alone is not sufficient.
    usb_dll_directory = windows_usb_runtime()
    directory = (args.backup_dir or ROOT / 'backups' /
                 datetime.now().strftime('lidar-%Y%m%d-%H%M%S')).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(modules))
    from device import Device
    import load_payload
    # Leave the upstream remove-BROM-short / press-Enter interlock intact.
    original_loader = load_payload.load_payload_file
    def loader(path):
        name = Path(path).name
        if name not in ('stage1.bin', 'stage2.bin'):
            raise RuntimeError(f'Unexpected stage request: {path}')
        key = name.split('.')[0]
        return original_loader(str(ROOT / FILES[key][0]))
    load_payload.load_payload_file = loader
    dev = None
    try:
        print('Connect only the intended Lidar in BROM. Follow the short-removal prompt.')
        dev = Device().find()
        load_payload.load_payload(dev)
        dev.timeout = 5
        install(dev, assets, directory, write=args.mode == 'install')
    finally:
        if dev is not None:
            dev.close()


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        print(f'STOPPED: {exc}\nNo automatic reboot. If writes began, preserve BROM access and backups.',
              file=sys.stderr)
        sys.exit(1)
