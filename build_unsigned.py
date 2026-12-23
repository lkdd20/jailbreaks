#!/usr/bin/env python3
"""Build two unsigned, inert iOS helper IPAs. Does not connect to a device."""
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

TARGETS = (
    ("EgernWidget", "com.bytecrossing.Egern.EgernWidget"),
    ("SurgeWidget", "com.nssurge.inc.surge-ios.we"),
)
ROOT = Path(__file__).resolve().parent
OUT = ROOT / "dist"
WORK = ROOT / "build"

def run(*args):
    return subprocess.check_output([str(x) for x in args], text=True).strip()

def main():
    if sys.platform != "darwin":
        raise SystemExit("Requires macOS with Xcode; use the included GitHub Actions workflow.")
    if OUT.exists() or WORK.exists():
        raise SystemExit("Refusing to overwrite an existing dist/ or build/ directory.")
    sdk = run("xcrun", "--sdk", "iphoneos", "--show-sdk-path")
    OUT.mkdir()
    WORK.mkdir()
    src = WORK / "main.c"
    src.write_text("int main(int argc, char **argv) { return 0; }\n")
    report = {"signed": False, "device_tested": False,
              "source_commit": os.environ.get("GITHUB_SHA", "local"),
              "purpose": "Inert standalone helpers; no repair, uninstall or device access code.",
              "artifacts": []}
    for label, bundle_id in TARGETS:
        base = WORK / label
        app = base / "Payload" / "ConflictCleanup.app"
        app.mkdir(parents=True)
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
        }
        (app / "Info.plist").write_bytes(plistlib.dumps(info))
        binary = app / "ConflictCleanup"
        run("xcrun", "--sdk", "iphoneos", "clang", "-arch", "arm64",
            "-isysroot", sdk, "-miphoneos-version-min=18.0", src, "-o", binary)
        # The linker may add an ad-hoc signature. Remove it so delivery is
        # unambiguously unsigned, for legitimate signing on the user's computer.
        inspection = subprocess.run(["codesign", "-d", str(binary)], capture_output=True)
        if inspection.returncode == 0:
            run("codesign", "--remove-signature", binary)
        check = subprocess.run(["codesign", "-d", str(binary)], capture_output=True)
        if check.returncode == 0:
            raise RuntimeError("Expected an unsigned executable.")
        raw = binary.read_bytes()
        magic, cpu = struct.unpack_from("<II", raw)
        if magic != 0xFEEDFACF or cpu != 0x0100000C:
            raise RuntimeError("Expected a 64-bit arm64 Mach-O executable.")
        binary.chmod(0o755)
        ipa = OUT / (label + "-UNSIGNED.ipa")
        with zipfile.ZipFile(ipa, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted((base / "Payload").rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(base))
        with zipfile.ZipFile(ipa) as z:
            if z.testzip() is not None:
                raise RuntimeError("IPA archive integrity check failed.")
            actual = plistlib.loads(z.read("Payload/ConflictCleanup.app/Info.plist"))
            if actual["CFBundleIdentifier"] != bundle_id:
                raise RuntimeError("Bundle ID changed unexpectedly.")
            if any("mobileprovision" in n or "_CodeSignature" in n for n in z.namelist()):
                raise RuntimeError("Unsigned build unexpectedly contains signing material.")
        report["artifacts"].append({
            "filename": ipa.name, "bundle_id": bundle_id, "size": ipa.stat().st_size,
            "sha256": hashlib.sha256(ipa.read_bytes()).hexdigest(),
            "mach_o_arm64": True, "zip_integrity": True,
        })
        print("Built and checked:", ipa.name, bundle_id)
    (OUT / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    shutil.copyfile(ROOT / "README.zh-CN.md", OUT / "README.zh-CN.md")
    checksums = [a["sha256"] + "  " + a["filename"] for a in report["artifacts"]]
    (OUT / "SHA256SUMS.txt").write_text("\n".join(checksums) + "\n")

if __name__ == "__main__":
    main()
