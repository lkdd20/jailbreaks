#!/usr/bin/env python3
"""Build two independent, unsigned iOS registration helpers using Apple's SDK."""
import argparse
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
from create_helper_icons import make_icons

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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--linux-reference', action='store_true')
    args = parser.parse_args()
    linux = args.linux_reference
    if sys.platform != 'darwin' and not linux:
        raise SystemExit('Requires macOS and the iPhoneOS SDK.')
    WORK = ROOT / ('build-gh-linux' if linux else 'build-mac-two')
    OUT = ROOT / ('dist-gh-linux' if linux else 'dist-mac-two')
    if WORK.exists() or OUT.exists():
        raise SystemExit('Refusing to overwrite build output.')
    sdk = None if linux else run('xcrun', '--sdk', 'iphoneos', '--show-sdk-path')
    WORK.mkdir()
    OUT.mkdir()
    source = WORK / 'main.c'
    source.write_text('int main(int argc, char **argv) { return 0; }\n')
    executable = WORK / 'ConflictCleanup'
    if linux:
        stub = WORK / 'libSystem.tbd'
        stub.write_text("--- !tapi-tbd-v3\narchs: [ arm64 ]\nplatform: ios\ninstall-name: '/usr/lib/libSystem.B.dylib'\ncurrent-version: 1.0.0\ncompatibility-version: 1.0.0\nexports:\n  - archs: [ arm64 ]\n    symbols: [ dyld_stub_binder ]\n...\n")
        run('clang-18', '--target=arm64-apple-ios18.0', '-O2', '-ffreestanding',
            '-fno-stack-protector', '-c', source, '-o', WORK / 'main.o')
        run('ld64.lld-18', '-arch', 'arm64', '-platform_version', 'ios', '18.0', '18.0',
            '-e', '_main', '-no_adhoc_codesign', '-o', executable, WORK / 'main.o',
            '-L' + str(WORK), '-lSystem')
    else:
        run('xcrun', '--sdk', 'iphoneos', 'clang', '-arch', 'arm64', '-O2',
            '-isysroot', sdk, '-miphoneos-version-min=18.0', source, '-o', executable)
        if subprocess.run(['codesign', '-d', str(executable)], capture_output=True).returncode == 0:
            run('codesign', '--remove-signature', executable)
        assert subprocess.run(['codesign', '-d', str(executable)], capture_output=True).returncode != 0
    validation = inspect_binary(executable)
    report = {'source_commit': os.environ.get('GITHUB_SHA', 'local'),
              'toolchain': 'GitHub Ubuntu LLVM/LLD 18 reference' if linux else 'Apple clang and iPhoneOS SDK on GitHub macOS',
              'runner_os': run('uname', '-sr') if linux else run('sw_vers', '-productVersion'),
              'xcode': None if linux else run('xcodebuild', '-version'),
              'sdk_version': None if linux else run('xcrun', '--sdk', 'iphoneos', '--show-sdk-version'),
              'compiler': run('clang-18', '--version').splitlines()[0] if linux else run('xcrun', '--sdk', 'iphoneos', 'clang', '--version').splitlines()[0],
              'signed': False, 'device_tested': False,
              'binary_validation': validation, 'artifacts': []}
    for label, bundle_id, display_name, initials in TARGETS:
        base = WORK / label
        app = base / 'Payload' / 'ConflictCleanup.app'
        app.mkdir(parents=True)
        shutil.copyfile(executable, app / 'ConflictCleanup')
        (app / 'ConflictCleanup').chmod(0o755)
        make_icons(initials, app)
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
                'IACFUnsignedBuild': True, 'IACFBuildToolchain': 'GitHub LLVM 18 reference' if linux else 'Apple clang iPhoneOS SDK'}
        (app / 'Info.plist').write_bytes(plistlib.dumps(info))
        if not linux:
            run('plutil', '-lint', app / 'Info.plist')
        for icon in app.glob('*.png'):
            raw = icon.read_bytes()
            assert raw[:8] == b'\x89PNG\r\n\x1a\n'
            width, height = struct.unpack_from('>II', raw, 16)
            assert width == height and width in (120, 152, 167, 180)
        ipa = OUT / (label + ('-GH-LLVM18' if linux else '-GH-XCODE') + '-UNSIGNED.ipa')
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
