#!/usr/bin/env python3
"""Build an allowlisted release and test its extracted contents without USB."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import install_lidar_bootchain as installer

ROOT = Path(__file__).resolve().parents[1]
TRANSPORT_REVISION = '77122812f02562ca19cfba78ba32ef64ce324b69'
FIXED_KAERU_SHA = '1ab8c5c02b1a0db732ad220243d9d20eca3540632784d815d5363e793aadbd73'
PROJECT_FILES = (
    'README.md', 'THIRD_PARTY_NOTICES.md',
    'requirements-windows.txt', 'requirements-linux.txt',
    'docs/ONE_SESSION_BOOTCHAIN_INSTALL.md', 'docs/BOOT_CHAIN_REQUIREMENTS.md',
    'docs/TEE1_PREVIOUS_PLUS2_HISTORY.md', 'docs/RELEASE_v0.2.1.md',
    'source/lidar-board-kaeru-baseline.c',
    'tools/install_lidar_bootchain.py', 'tools/test_install_lidar_bootchain.py',
    'tools/package_bootchain_release.py',
)
BROM_SOURCE = (
    'Makefile', 'common.c', 'common.h', 'debug.c', 'debug.h', 'io.h',
    'libc.c', 'libc.h', 'nanoprintf.h', 'stage1.c', 'stage1.ld',
    'stage2.c', 'stage2.ld', 'start.S',
    'crypto/hmac-sha256.c', 'crypto/hmac-sha256.h', 'crypto/rotate-bits.h',
    'crypto/sha256.c', 'crypto/sha256.h',
    'drivers/core.h', 'drivers/errno-base.h', 'drivers/errno.h',
    'drivers/mmc.c', 'drivers/mmc.h', 'drivers/mt_sd.h', 'drivers/read.h',
    'drivers/sd.c', 'drivers/sd.h', 'drivers/sdio.h',
    'drivers/sync_write.h', 'drivers/types.h',
)
TRANSPORT_MODULES = ('check_sig.py', 'common.py', 'device.py', 'functions.py',
                     'load_payload.py', 'logger.py', 'main.py')


def main():
    assets = installer.validate_assets()
    if installer.sha(assets['kaeru']) != FIXED_KAERU_SHA:
        raise RuntimeError('Release must contain the RAM-map-fixed Kaeru, never the baseline')
    files = set(PROJECT_FILES)
    files.update(path for path, _ in installer.FILES.values())
    files.update('brom-payload/' + name for name in BROM_SOURCE)
    files.update('third_party/kamakiri/modules/' + name for name in TRANSPORT_MODULES)
    # No recursive workspace scan: private backups, keys and runtime configs stay out.
    content = {name: (ROOT / name).read_bytes() for name in sorted(files)}
    kaeru_bins = [name for name in content if 'kaeru' in name.lower() and name.endswith('.bin')]
    if kaeru_bins != [installer.FILES['kaeru'][0]]:
        raise RuntimeError(f'Unexpected Kaeru binary list: {kaeru_bins}')
    for name, data in content.items():
        if any(marker in data for marker in (b'-----BEGIN ' + b'OPENSSH PRIVATE KEY-----',
                                             b'-----BEGIN ' + b'RSA PRIVATE KEY-----', b'gh' + b'p_')):
            raise RuntimeError(f'Potential secret in release file: {name}')
    manifest = {'version': installer.VERSION, 'kamakiri_commit': TRANSPORT_REVISION,
                'kaeru_variant': 'rammap-fixed-only',
                'payloads': {name: {'path': installer.FILES[name][0],
                                    'sha256': installer.sha(data), 'bytes': len(data)}
                             for name, data in assets.items()}}
    content['ARTIFACTS.json'] = (json.dumps(manifest, indent=2) + '\n').encode()
    sums = ''.join(f'{installer.sha(data)}  {name}\n' for name, data in sorted(content.items()))
    content['SHA256SUMS.txt'] = sums.encode()
    name = f'echo-plus-2-bootchain-v{installer.VERSION}'
    output = ROOT / 'dist'
    output.mkdir(exist_ok=True)
    archive = output / f'{name}.zip'
    # Refuse accidental replacement of an already built release.
    with archive.open('xb') as stream, zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as bundle:
        for relative, data in sorted(content.items()):
            info = zipfile.ZipInfo(f'{name}/{relative}', date_time=(2026, 10, 22, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, data)
    with tempfile.TemporaryDirectory(prefix='lidar-release-test-') as temporary:
        with zipfile.ZipFile(archive) as bundle:
            if bundle.testzip() is not None:
                raise RuntimeError('ZIP integrity failure')
            bundle.extractall(temporary)
        extracted = Path(temporary) / name
        for relative, data in content.items():
            if (extracted / relative).read_bytes() != data:
                raise RuntimeError(f'ZIP readback mismatch: {relative}')
        for script in ('install_lidar_bootchain.py', 'test_install_lidar_bootchain.py'):
            subprocess.run([sys.executable, str(extracted / 'tools' / script)],
                           cwd=extracted, check=True)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum = output / f'{name}.zip.sha256'
    with checksum.open('x', encoding='ascii', newline='\n') as stream:
        stream.write(f'{digest}  {archive.name}\n')
    print(f'RELEASE VERIFIED: {archive}\nSHA256: {digest}\nFiles: {len(content)}')


if __name__ == '__main__':
    main()
