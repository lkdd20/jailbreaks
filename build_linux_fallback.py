#!/usr/bin/env python3
"""SDK-free LLVM cross-build of inert helpers; no app/device modification code."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import zipfile

TARGETS = (
    ("EgernWidget", "com.bytecrossing.Egern.EgernWidget"),
    ("SurgeWidget", "com.nssurge.inc.surge-ios.we"),
)
ROOT = Path(__file__).resolve().parent
OUT = ROOT / "dist"
WORK = ROOT / "build-llvm"

def run(*args):
    return subprocess.check_output([str(a) for a in args], text=True).strip()

def inspect_binary(path):
    raw = path.read_bytes()
    magic, cpu, subtype, kind, ncmds, sizecmds, flags, reserved = struct.unpack_from("<8I", raw)
    assert magic == 0xFEEDFACF and cpu == 0x0100000C and kind == 2, "Not an arm64 Mach-O executable"
    assert flags & 0x200000, "PIE missing"
    end = 32 + sizecmds
    assert end <= len(raw)
    pos = 32
    commands = []
    platform = None
    entry = None
    deps = []
    linker = None
    text_segment = None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", raw, pos)
        assert size >= 8 and pos + size <= end
        commands.append(cmd)
        if cmd == 0x32:  # LC_BUILD_VERSION
            platform, minimum, sdk, tools = struct.unpack_from("<4I", raw, pos + 8)
            assert platform == 2 and minimum == (18 << 16), "Wrong iOS platform/minimum"
        elif cmd == 0x80000028:  # LC_MAIN
            entry, stack = struct.unpack_from("<QQ", raw, pos + 8)
        elif cmd == 0xC:  # LC_LOAD_DYLIB
            off = struct.unpack_from("<I", raw, pos + 8)[0]
            deps.append(raw[pos + off:pos + size].split(b"\0", 1)[0].decode())
        elif cmd == 0xE:  # LC_LOAD_DYLINKER
            off = struct.unpack_from("<I", raw, pos + 8)[0]
            linker = raw[pos + off:pos + size].split(b"\0", 1)[0].decode()
        elif cmd == 0x19:  # LC_SEGMENT_64
            name = raw[pos + 8:pos + 24].split(b"\0", 1)[0]
            if name == b"__TEXT":
                vmaddr, vmsize, fileoff, filesize = struct.unpack_from("<4Q", raw, pos + 24)
                text_segment = (fileoff, filesize)
        pos += size
    assert pos == end
    assert 0x1D not in commands, "Unexpected code signature"
    assert platform == 2 and entry is not None and text_segment is not None
    start, length = text_segment
    assert start <= entry < start + length
    # clang -O2 must produce precisely "mov w0, #0; ret" for this source.
    assert raw[entry:entry + 8] == bytes.fromhex("00008052c0035fd6"), "Unexpected helper instructions"
    assert linker == "/usr/lib/dyld"
    assert deps == ["/usr/lib/libSystem.B.dylib"], deps
    return {"architecture": "arm64", "platform": "iOS", "minimum_os": "18.0",
            "entrypoint_verified": True, "code": "return 0", "unsigned": True,
            "dependencies": deps}

def main():
    if OUT.exists() or WORK.exists():
        raise SystemExit("Refusing to overwrite existing output.")
    cc = shutil.which("clang-18") or shutil.which("clang")
    ld = shutil.which("ld64.lld-18") or shutil.which("ld64.lld")
    if not cc or not ld:
        raise SystemExit("Install clang-18 and lld-18.")
    OUT.mkdir()
    WORK.mkdir()
    # This is our link-time description of the existing system library, not
    # library implementation code or an Apple SDK. Nothing from it is bundled.
    stub = WORK / "libSystem.tbd"
    stub.write_text("""--- !tapi-tbd-v3
archs: [ arm64 ]
platform: ios
install-name: '/usr/lib/libSystem.B.dylib'
current-version: 1.0.0
compatibility-version: 1.0.0
exports:
  - archs: [ arm64 ]
    symbols: [ dyld_stub_binder ]
...
""")
    src = WORK / "main.c"
    src.write_text("int main(int argc, char **argv) { return 0; }\n")
    obj = WORK / "main.o"
    run(cc, "--target=arm64-apple-ios18.0", "-O2", "-ffreestanding",
        "-fno-stack-protector", "-c", src, "-o", obj)
    binary = WORK / "ConflictCleanup"
    run(ld, "-arch", "arm64", "-platform_version", "ios", "18.0", "18.0",
        "-e", "_main", "-no_adhoc_codesign", "-o", binary, obj,
        "-L" + str(WORK), "-lSystem")
    validation = inspect_binary(binary)
    binary.chmod(0o755)
    report = {"signed": False, "device_tested": False,
              "toolchain": "Linux LLVM/LLD (not Xcode)",
              "compiler": run(cc, "--version").splitlines()[0],
              "linker": run(ld, "--version"),
              "source_commit": os.environ.get("GITHUB_SHA", "local"),
              "binary_validation": validation, "artifacts": []}
    for label, bundle_id in TARGETS:
        base = WORK / label
        app = base / "Payload" / "ConflictCleanup.app"
        app.mkdir(parents=True)
        shutil.copy2(binary, app / "ConflictCleanup")
        info = {
            "CFBundleIdentifier": bundle_id,
            "CFBundleName": "ConflictCleanup",
            "CFBundleDisplayName": "Conflict Cleanup",
            "CFBundleExecutable": "ConflictCleanup",
            "CFBundlePackageType": "APPL",
            "CFBundleVersion": "1",
            "CFBundleShortVersionString": "1.0",
            "MinimumOSVersion": "18.0",
            "CFBundleSupportedPlatforms": ["iPhoneOS"],
            "UIDeviceFamily": [1, 2],
            "LSRequiresIPhoneOS": True,
            "UIRequiredDeviceCapabilities": ["arm64"],
            "IACFUnsignedBuild": True,
            "IACFBuildToolchain": "LLVM Linux cross-build",
        }
        (app / "Info.plist").write_bytes(plistlib.dumps(info))
        ipa = OUT / (label + "-UNSIGNED.ipa")
        with zipfile.ZipFile(ipa, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted((base / "Payload").rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(base))
        with zipfile.ZipFile(ipa) as z:
            assert z.testzip() is None
            assert set(z.namelist()) == {
                "Payload/ConflictCleanup.app/ConflictCleanup",
                "Payload/ConflictCleanup.app/Info.plist",
            }
            actual = plistlib.loads(z.read("Payload/ConflictCleanup.app/Info.plist"))
            assert actual["CFBundleIdentifier"] == bundle_id
        report["artifacts"].append({
            "filename": ipa.name, "bundle_id": bundle_id, "size": ipa.stat().st_size,
            "sha256": hashlib.sha256(ipa.read_bytes()).hexdigest(),
        })
        print("Built and validated:", ipa.name, bundle_id)
    (OUT / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    (OUT / "SHA256SUMS.txt").write_text(
        "".join(a["sha256"] + "  " + a["filename"] + "\n" for a in report["artifacts"]))
    shutil.copyfile(ROOT / "README.zh-CN.md", OUT / "README.zh-CN.md")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
