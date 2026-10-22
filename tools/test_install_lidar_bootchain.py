"""Offline tests: never import USB drivers or access hardware."""
import contextlib
import io
import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

import install_lidar_bootchain as installer


class FakeDevice:
    def __init__(self, data):
        self.data = {0: bytearray(data), 1: bytearray(data)}
        self.part = 0
        self.writes = []
        self.corrupt = False

    def emmc_switch(self, part):
        self.part = part

    def kick_watchdog(self):
        pass

    def emmc_read(self, lba):
        return bytes(self.data[self.part][lba * 512:(lba + 1) * 512])

    def emmc_write(self, lba, data):
        self.writes.append((self.part, lba))
        self.data[self.part][lba * 512:(lba + 1) * 512] = data
        if self.corrupt:
            self.data[self.part][lba * 512] ^= 1


class InstallerTests(unittest.TestCase):
    def test_local_assets(self):
        self.assertIn('kaeru', installer.validate_assets())

    def test_older_kaeru_cannot_be_substituted(self):
        self.assertEqual(installer.FILES['kaeru'][1],
                         '1ab8c5c02b1a0db732ad220243d9d20eca3540632784d815d5363e793aadbd73')
        self.assertTrue(installer.FILES['kaeru'][0].endswith('lidar-kaeru-fastboot-rammap-fixed.bin'))
        read_bytes = Path.read_bytes
        def swapped(path):
            return b'wrong Kaeru' if path.name == 'lidar-kaeru-fastboot-rammap-fixed.bin' else read_bytes(path)
        with patch.object(Path, 'read_bytes', swapped):
            with self.assertRaisesRegex(RuntimeError, 'kaeru: checksum mismatch'):
                installer.validate_assets()

    def test_prefix_preserves_tail_and_optional_padding(self):
        before = b'x' * 1024
        self.assertEqual(installer.desired_prefix(before, b'a'), b'a' + b'x' * 1023)
        self.assertEqual(installer.desired_prefix(before, b'a', True),
                         b'a' + b'\0' * 511 + b'x' * 512)
        with self.assertRaises(RuntimeError):
            installer.desired_prefix(before, b'a' * 1025)

    def test_skip_unchanged(self):
        dev = FakeDevice(b'x' * 1024)
        installer.write_verified(dev, 0, 0, b'x' * 1024, b'x' * 1024)
        self.assertEqual(dev.writes, [])

    def test_boot0_header_last(self):
        dev = FakeDevice(b'x' * 1024)
        installer.write_verified(dev, 1, 0, b'x' * 1024, b'y' * 1024)
        self.assertEqual(dev.writes, [(1, 1), (1, 0)])

    def test_write_corruption_stops(self):
        dev = FakeDevice(b'x' * 1024)
        dev.corrupt = True
        with self.assertRaisesRegex(RuntimeError, 'verification failed'):
            installer.write_verified(dev, 0, 0, b'x' * 1024, b'y' * 1024)
        self.assertEqual(len(dev.writes), 1)

    def test_stale_backup_stops_before_write(self):
        dev = FakeDevice(b'z' * 1024)
        with self.assertRaisesRegex(RuntimeError, 'changed since backup'):
            installer.write_verified(dev, 0, 0, b'x' * 1024, b'y' * 1024)
        self.assertEqual(dev.writes, [])

    def test_short_read(self):
        with self.assertRaisesRegex(RuntimeError, 'short read'):
            installer.read_range(FakeDevice(b'x'), 0, 1, 'test')

    def test_backup_never_overwrites(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'backup.bin'
            installer.save_new(path, b'original')
            with self.assertRaises(FileExistsError):
                installer.save_new(path, b'replacement')
            self.assertEqual(path.read_bytes(), b'original')

    def test_gpt_crc_and_layout(self):
        entries = bytearray(512)
        for i, (name, (start, count)) in enumerate(installer.LAYOUT.items()):
            offset = i * 128
            entries[offset:offset + 16] = b'G' * 16
            struct.pack_into('<QQ', entries, offset + 32, start, start + count - 1)
            encoded = name.encode('utf-16le')
            entries[offset + 56:offset + 56 + len(encoded)] = encoded
        header = bytearray(512)
        header[:8] = b'EFI PART'
        struct.pack_into('<I', header, 12, 92)
        struct.pack_into('<QQ', header, 40, 34, 1000000)
        struct.pack_into('<QIII', header, 72, 2, 4, 128, zlib.crc32(entries))
        struct.pack_into('<I', header, 16, zlib.crc32(header[:92]))
        dev = FakeDevice(b'\0' * 512 + header + entries)
        installer.read_gpt(dev)
        dev.data[0][1024] ^= 1
        with self.assertRaisesRegex(RuntimeError, 'entry-array CRC'):
            installer.read_gpt(dev)

    def test_known_2019_skip_and_2023_downgrade_plans(self):
        assets = installer.validate_assets()
        for digest, expected_boot_write in [(installer.OLD_SHA, False),
                                            (installer.NEW_SHA, True),
                                            (installer.JUNE_2023_SHA, True), ('unknown', None)]:
            dev = FakeDevice(b'')
            boot = assets['boot0'] if digest == installer.OLD_SHA else b'new-boot'
            if digest != installer.OLD_SHA:
                boot = b'EMMC_BOOT' + b'\0' * (512 - 9) + b'BRLYT' + b'\0' * (installer.BOOT_SIZE - 517)
            # Mock transport reads; the planning/write orchestration remains real.
            def read(dev, start, count, label):
                return boot if label == 'BOOT0 backup' else b'\0' * (count * 512)
            actual_sha = installer.sha
            def digest_override(data):
                return digest if data == boot else actual_sha(data)
            with tempfile.TemporaryDirectory() as directory, \
                    patch.object(installer, 'read_gpt', return_value=(b'h', b'e')), \
                    patch.object(installer, 'read_range', side_effect=read), \
                    patch.object(installer, 'sha', side_effect=digest_override), \
                    patch.object(installer, 'write_verified') as writer, \
                    patch('builtins.input', return_value='INSTALL LIDAR BOOTCHAIN'):
                if expected_boot_write is None:
                    installer.install(dev, assets, Path(directory), True)
                    writer.assert_not_called()
                    self.assertFalse((Path(directory) / 'UNKNOWN_BOOT0_APPROVAL.json').exists())
                else:
                    installer.install(dev, assets, Path(directory), True)
                    self.assertEqual([call.args[0:3] for call in writer.call_args_list],
                                     [(dev, 0, 30720), (dev, 0, 8192), (dev, 1, 0)])
                    # Actual sector-level skip is exercised in test_skip_unchanged.
                    before, after = writer.call_args_list[-1].args[3:5]
                    self.assertEqual(before == after, not expected_boot_write)

    def test_check_and_cancel_never_write(self):
        assets = installer.validate_assets()
        for write, confirmation in [(False, None), (True, 'cancel')]:
            with tempfile.TemporaryDirectory() as directory, \
                    patch.object(installer, 'read_gpt', return_value=(b'h', b'e')), \
                    patch.object(installer, 'read_range', side_effect=lambda dev, start, count, label:
                                 assets['boot0'] if label == 'BOOT0 backup' else b'\0' * count * 512), \
                    patch.object(installer, 'write_verified') as writer, \
                    patch('builtins.input', return_value=confirmation):
                installer.install(FakeDevice(b''), assets, Path(directory), write)
                writer.assert_not_called()
                self.assertFalse((Path(directory) / 'SUCCESS.json').exists())

    def test_unknown_requires_hash_approval_then_normal_write_confirmation(self):
        assets = installer.validate_assets()
        digest = '9' * 64
        phrase = f'APPROVE UNKNOWN BOOT0 {digest}'
        cases = [(False, [], False, False),
                 (True, [''], False, False),
                 (True, ['APPROVE UNKNOWN BOOT0 wrong'], False, False),
                 (True, [phrase, 'cancel'], False, True),
                 (True, [phrase, 'INSTALL LIDAR BOOTCHAIN'], True, True)]
        for write, answers, writes, approved in cases:
            with self.subTest(write=write, answers=answers), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                remaining = iter(answers)
                def confirm(prompt):
                    for name in ('boot0.bin', 'tee1.bin', 'expdb.bin', 'manifest.json'):
                        self.assertTrue((root / name).is_file(), name)
                    return next(remaining)
                with patch.object(installer, 'read_gpt', return_value=(b'h', b'e')), \
                        patch.object(installer, 'read_range', side_effect=lambda dev, start, count, label:
                                     assets['boot0'] if label == 'BOOT0 backup' else b'\0' * count * 512), \
                        patch.object(installer, 'sha', return_value=digest), \
                        patch.object(installer, 'write_verified') as writer, \
                        patch('builtins.input', side_effect=confirm) as prompt:
                    installer.install(FakeDevice(b''), assets, root, write)
                    self.assertEqual(writer.call_count, 3 if writes else 0)
                    self.assertEqual((root / 'SUCCESS.json').exists(), writes)
                    self.assertEqual((root / 'UNKNOWN_BOOT0_APPROVAL.json').exists(), approved)
                    self.assertEqual(prompt.call_count, len(answers))
                    self.assertTrue(json.loads((root / 'manifest.json').read_text())['unknown_boot0'])

    def test_invalid_boot_header_cannot_be_overridden(self):
        assets = installer.validate_assets()
        for boot in (b'\xff' * installer.BOOT_SIZE, b'EMMC_BOOT' + b'\0' * (installer.BOOT_SIZE - 9)):
            with tempfile.TemporaryDirectory() as directory, \
                    patch.object(installer, 'read_gpt', return_value=(b'h', b'e')), \
                    patch.object(installer, 'read_range', return_value=boot), \
                    patch.object(installer, 'write_verified') as writer, patch('builtins.input') as prompt:
                with self.assertRaisesRegex(RuntimeError, 'Invalid BOOT0'):
                    installer.install(FakeDevice(b''), assets, Path(directory), True)
                writer.assert_not_called()
                prompt.assert_not_called()

    def test_invalid_gpt_aborts_before_storage_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            dev = FakeDevice(b'\0' * 1536)
            with self.assertRaisesRegex(RuntimeError, 'Invalid GPT'):
                installer.install(dev, {}, Path(directory), True)
            self.assertEqual(dev.writes, [])


if __name__ == '__main__':
    with contextlib.redirect_stdout(io.StringIO()):
        unittest.main()
