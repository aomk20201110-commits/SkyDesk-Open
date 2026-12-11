"""Run the portable SkyDesk release checks. This tool never touches hardware."""
from argparse import ArgumentParser
from pathlib import Path
import json
import shutil
import subprocess
import sys

from build_firmware import inspect_hex
from flash_firmware import manifest

ROOT = Path(__file__).resolve().parents[1]

def check_payload(path):
    expected_stm = {"build-info.json", "SkyDesk.hex"}
    expected_esp = {"build-info.json", "audio.bin", "audio.idx", "dashboard.html", "main.py",
                    "audio_dual.mpy", "dashboard.mpy", "dash_views.mpy", "dual_bridge_v6.mpy",
                    "fastcrc.mpy", "relay_client.mpy", "voice_dual.mpy", "weather.mpy",
                    "weather_codes.mpy", "weather_validate.mpy"}
    for target, expected in (("stm32", expected_stm), ("esp8266", expected_esp)):
        folder = path / target
        files = manifest(folder)
        if set(files) != expected or {p.name for p in folder.iterdir()} != expected | {"SHA256SUMS"}:
            raise ValueError(f"{target}: unexpected or missing candidate files")
        if target == "stm32":
            info = inspect_hex(files["SkyDesk.hex"])
            print(f"STM32 image: {info['programmed_bytes']} programmed bytes; "
                  f"end (exclusive) {info['flash_end_exclusive']}")
        else:
            for name, f in files.items():
                if name.endswith(".mpy") and (len(f.read_bytes()) < 4 or f.read_bytes()[:2] != b"M\x06"):
                    raise ValueError(f"Invalid MPY header: {name}")
        print(f"{target}: {len(files)} SHA-256 digests verified")

def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--browser", help="Optional Chromium-family browser executable (Node 22+)")
    p.add_argument("--payload", type=Path, help="Existing dual-target build to verify")
    p.add_argument("--summary", type=Path, help="Optional local JSON output; no paths or raw logs saved")
    a = p.parse_args()
    python = [sys.executable, "-B"]
    def cmd(file, *args):
        return python + ["tools/" + file, *args]
    group = [
        ("documentation", cmd("check_docs.py")),
        ("privacy_scanner_fixtures", cmd("check_public.py", "--self-test")),
        ("resource_generation", cmd("generate_assets.py")),
        ("resource_roundtrip", cmd("generate_assets.py", "--check")),
        ("atlas_encoder_minimum", cmd("test_atlas_encoder.py")),
        ("esp_protocol_weather_http", cmd("test_firmware.py")),
        ("actual_C_media_decode", cmd("test_media.py")),
        ("actual_C_firmware_core", cmd("test_native_core.py")),
        ("syntax", python + ["-m", "compileall", "-q", "firmware/ESP8266", "tools"]),
    ]
    for path in sorted((ROOT / "tools").glob("test_stm*.py")):
        group.append((path.stem, [*python, str(path)]))
    if (ROOT / ".git").exists():
        group.append(("git_source_privacy", cmd("check_public.py")))
    if a.browser:
        group.append(("browser_smoke", [shutil.which("node") or "node", "tools/test_demo.mjs", a.browser]))
    report = {"evidence": "host tests and static image checks, not a hardware test",
              "checks": {}, "hardware": "not attempted by this host runner"}
    for label, args in group:
        print(f"\n=== {label} ===", flush=True)
        try:
            status = subprocess.run(args, cwd=ROOT).returncode
        except OSError:
            status = 127
        report["checks"][label] = "pass" if status == 0 else "fail"
    if a.payload:
        try:
            check_payload(a.payload)
            report["checks"]["payload_checksums_and_bounds"] = "pass"
        except (OSError, ValueError, KeyError) as e:
            print(e, file=sys.stderr)
            report["checks"]["payload_checksums_and_bounds"] = "fail"
    if a.summary:
        a.summary.parent.mkdir(parents=True, exist_ok=True)
        a.summary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return int("fail" in report["checks"].values())

if __name__ == "__main__":
    sys.exit(main())

