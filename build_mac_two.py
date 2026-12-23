#!/usr/bin/env python3
"""Build two independent, unsigned iOS registration helpers using Apple's SDK."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
WORK = ROOT / 'build-mac-two'
OUT = ROOT / 'dist-mac-two'
TARGETS = (
    ('TurritWidget', 'com.seastar.turrit.Widget', 'Turrit Cleanup', 'TC'),
    ('SwiftgramWidget', 'app.swiftgram.ios.Widget', 'Swiftgram Cleanup', 'SC'),
)


def run(*args):
    return subprocess.check_output([str(a) for a in args], text=True).strip()


def inspect_binary(path):
    raw = path.read_bytes()
    magic, cpu, subtype, kind, ncmds, sizecmds, flags, reserved = struct.unpack_from('<8I', raw)
    assert magic == 0xFEEDFACF and cpu == 0x0100000C and kind == 2
    assert flags & 0x200000  # PIE
    pos, end = 32, 32 + sizecmds
    assert end <= len(raw)
    commands, dependencies, platform, entry = [], [], None, None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from('<II', raw, pos)
        assert size >= 8 and pos + size <= end
        commands.append(cmd)
        if cmd == 0x32:
            platform, minimum, sdk, _ = struct.unpack_from('<4I', raw, pos + 8)
            assert platform == 2 and minimum == 18 << 16
        elif cmd == 0x80000028:
            entry = struct.unpack_from('<Q', raw, pos + 8)[0]
        elif cmd == 0xC:
            off = struct.unpack_from('<I', raw, pos + 8)[0]
            dependencies.append(raw[pos + off:pos + size].split(b'\0', 1)[0].decode())
        pos += size
    assert pos == end and platform == 2 and entry is not None
    assert 0x1D not in commands, 'Unexpected embedded code signature'
    assert raw[entry:entry + 8] == bytes.fromhex('00008052c0035fd6')
    assert dependencies == ['/usr/lib/libSystem.B.dylib']
    return {'architecture': 'arm64', 'platform': 'iOS', 'minimum_os': '18.0',
            'entrypoint_verified': True, 'code': 'return 0', 'unsigned': True,
            'dependencies': dependencies}


def main():
    if sys.platform != 'darwin':
        raise SystemExit('Requires macOS and the iPhoneOS SDK.')
    if WORK.exists() or OUT.exists():
        raise SystemExit('Refusing to overwrite build output.')
    sdk = run('xcrun', '--sdk', 'iphoneos', '--show-sdk-path')
    WORK.mkdir()
    OUT.mkdir()
    source = WORK / 'main.c'
    source.write_text('int main(int argc, char **argv) { return 0; }\n')
    executable = WORK / 'ConflictCleanup'
    run('xcrun', '--sdk', 'iphoneos', 'clang', '-arch', 'arm64', '-O2',
        '-isysroot', sdk, '-miphoneos-version-min=18.0', source, '-o', executable)
    if subprocess.run(['codesign', '-d', str(executable)], capture_output=True).returncode == 0:
        run('codesign', '--remove-signature', executable)
    assert subprocess.run(['codesign', '-d', str(executable)], capture_output=True).returncode != 0
    validation = inspect_binary(executable)
    report = {'source_commit': os.environ.get('GITHUB_SHA', 'local'),
              'toolchain': 'Apple clang and iPhoneOS SDK on GitHub macOS',
              'runner_os': run('sw_vers', '-productVersion'),
              'xcode': run('xcodebuild', '-version'),
              'sdk_version': run('xcrun', '--sdk', 'iphoneos', '--show-sdk-version'),
              'compiler': run('xcrun', '--sdk', 'iphoneos', 'clang', '--version').splitlines()[0],
              'signed': False, 'device_tested': False,
              'binary_validation': validation, 'artifacts': []}
    run('xcrun', 'swiftc', ROOT / 'make_helper_icons.swift', '-o', WORK / 'make-icons')
    for label, bundle_id, display_name, initials in TARGETS:
        base = WORK / label
        app = base / 'Payload' / 'ConflictCleanup.app'
        app.mkdir(parents=True)
        shutil.copyfile(executable, app / 'ConflictCleanup')
        (app / 'ConflictCleanup').chmod(0o755)
        run(WORK / 'make-icons', initials, app)
        info = {'CFBundleIdentifier': bundle_id, 'CFBundleName': 'ConflictCleanup',
                'CFBundleDisplayName': display_name, 'CFBundleExecutable': 'ConflictCleanup',
                'CFBundlePackageType': 'APPL', 'CFBundleInfoDictionaryVersion': '6.0',
                'CFBundleVersion': '3', 'CFBundleShortVersionString': '1.2',
                'MinimumOSVersion': '18.0', 'CFBundleSupportedPlatforms': ['iPhoneOS'],
                'UIDeviceFamily': [1, 2], 'LSRequiresIPhoneOS': True,
                'UIRequiredDeviceCapabilities': ['arm64'],
                'CFBundleIcons': {'CFBundlePrimaryIcon': {'CFBundleIconFiles': ['Icon60x60'],
                                                        'UIPrerenderedIcon': False}},
                'CFBundleIcons~ipad': {'CFBundlePrimaryIcon': {'CFBundleIconFiles': ['Icon76x76', 'Icon83.5x83.5'],
                                                             'UIPrerenderedIcon': False}},
                'IACFUnsignedBuild': True, 'IACFBuildToolchain': 'Apple clang iPhoneOS SDK'}
        (app / 'Info.plist').write_bytes(plistlib.dumps(info))
        run('plutil', '-lint', app / 'Info.plist')
        for icon in app.glob('*.png'):
            raw = icon.read_bytes()
            assert raw[:8] == b'\x89PNG\r\n\x1a\n'
            width, height = struct.unpack_from('>II', raw, 16)
            assert width == height and width in (120, 152, 167, 180)
        ipa = OUT / (label + '-GH-XCODE-UNSIGNED.ipa')
        with zipfile.ZipFile(ipa, 'w', zipfile.ZIP_DEFLATED) as archive:
            for p in sorted((base / 'Payload').rglob('*')):
                if p.is_file():
                    archive.write(p, p.relative_to(base))
        with zipfile.ZipFile(ipa) as archive:
            assert archive.testzip() is None
            packed = plistlib.loads(archive.read('Payload/ConflictCleanup.app/Info.plist'))
            assert packed['CFBundleIdentifier'] == bundle_id
            assert len([n for n in archive.namelist() if n.endswith('.png')]) == 4
            assert not any('_CodeSignature' in n or n.endswith('.mobileprovision') for n in archive.namelist())
        report['artifacts'].append({'filename': ipa.name, 'bundle_id': bundle_id,
                                    'display_name': display_name, 'size': ipa.stat().st_size,
                                    'sha256': hashlib.sha256(ipa.read_bytes()).hexdigest()})
        print('Built and validated:', ipa.name, bundle_id)
    (OUT / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    (OUT / 'SHA256SUMS.txt').write_text(''.join(a['sha256'] + '  ' + a['filename'] + '\n' for a in report['artifacts']))
    shutil.copyfile(ROOT / 'MAC-TWO-README.zh-CN.md', OUT / 'README.zh-CN.md')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
