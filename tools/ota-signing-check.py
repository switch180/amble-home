#!/usr/bin/env python3
# Bench check that a box running a signed release refuses what it must over OTA (port 3232) and takes what it should.
#
#   python3 tools/ota-signing-check.py <box-host> <signed.ota.bin> [--older <older-signed.ota.bin>]
#   python3 tools/ota-signing-check.py --prepare-only <dir> <signed.ota.bin>
#
# From one signed release image it derives an unsigned copy (the signature sector removed) and a copy
# signed with a throwaway key, then uploads, in order: unsigned (expect a signature refusal), wrong key
# (expect a signature refusal), --older if given (expect a downgrade refusal), and the signed image
# itself (expect it accepted; the box reboots into it). Needs ESPHome installed (it brings esptool).
# --prepare-only writes the derived images to <dir> and checks them with espsecure, without a box.
import argparse
import logging
import subprocess
import sys
import tempfile
from pathlib import Path

from esphome import espota2

SECTOR = 4096


def signed(buf: bytes) -> bool:
    return len(buf) >= 2 * SECTOR and len(buf) % SECTOR == 0 and buf[-SECTOR] == 0xE7 and buf[-SECTOR + 1] == 0x02


def espsecure(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "espsecure", *args], capture_output=True, text=True)


def derive(image: Path, out: Path) -> tuple[Path, Path]:
    data = image.read_bytes()
    if not signed(data):
        sys.exit(f"{image} carries no signature block; pass a signed release OTA image")
    (out / "body.bin").write_bytes(data[:-SECTOR])
    # A blank signature sector, not a missing one: the box erases only the image's length, so a sector-less
    # upload would find the previous identical image's signature still in place and pass.
    unsigned = out / "unsigned.ota.bin"
    unsigned.write_bytes(data[:-SECTOR] + b"\xff" * SECTOR)
    key = out / "throwaway.pem"
    for step in (
        ("generate-signing-key", "--version", "2", "--scheme", "rsa3072", str(key)),
        ("sign-data", "--version", "2", "--keyfile", str(key), "--output", str(out / "wrong-key.ota.bin"), str(out / "body.bin")),
    ):
        r = espsecure(*step)
        if r.returncode:
            sys.exit(f"espsecure {step[0]} failed: {r.stderr.strip()}")
    key.unlink()
    (out / "body.bin").unlink()
    return unsigned, out / "wrong-key.ota.bin"


class _Errors(logging.Handler):
    def __init__(self):
        super().__init__(logging.ERROR)
        self.messages: list[str] = []

    def emit(self, record):
        self.messages.append(record.getMessage())


def upload(host: str, image: Path) -> str | None:
    """None when the box accepted the image, else the box's refusal as the uploader logged it."""
    # run_ota_impl_ logs a refusal and returns (1, None); it raises only when the host cannot be resolved.
    errors = _Errors()
    logging.getLogger("esphome.espota2").addHandler(errors)
    try:
        code, _ = espota2.run_ota_impl_(host, 3232, None, image)
    except espota2.OTAError as err:
        return str(err)
    finally:
        logging.getLogger("esphome.espota2").removeHandler(errors)
    return None if code == 0 else (errors.messages[0] if errors.messages else f"refused (code {code})")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("host", nargs="?")
    ap.add_argument("image", type=Path)
    ap.add_argument("--older", type=Path)
    ap.add_argument("--prepare-only", type=Path, metavar="DIR")
    a = ap.parse_args()
    if a.prepare_only:
        a.prepare_only.mkdir(parents=True, exist_ok=True)
        unsigned, wrong = derive(a.image, a.prepare_only)
        ok = espsecure("verify-signature", "--version", "2", "--keyfile", "signing/primary.pub.pem", str(a.image)).returncode == 0 \
            or espsecure("verify-signature", "--version", "2", "--keyfile", "signing/backup.pub.pem", str(a.image)).returncode == 0
        print(f"{'ok  ' if ok else 'FAIL'} the signed image verifies against signing/")
        bad = [p for p in (unsigned, wrong) if espsecure("verify-signature", "--version", "2", "--keyfile", "signing/primary.pub.pem", str(p)).returncode == 0]
        print(f"{'ok  ' if not bad else 'FAIL'} the unsigned and wrong-key images do not verify")
        return 0 if ok and not bad else 1
    if not a.host:
        ap.error("host is required unless --prepare-only")
    sig_refused = espota2._ERROR_MESSAGES[espota2.RESPONSE_ERROR_SIGNATURE_INVALID]
    old_refused = espota2._ERROR_MESSAGES[espota2.RESPONSE_ERROR_VERSION_DOWNGRADE]
    with tempfile.TemporaryDirectory() as tmp:
        unsigned, wrong = derive(a.image, Path(tmp))
        cases = [("unsigned image", unsigned, sig_refused), ("image signed with another key", wrong, sig_refused)]
        if a.older:
            cases.append(("older signed image", a.older, old_refused))
        cases.append(("the signed image", a.image, None))
        failed = 0
        for name, path, want in cases:
            got = upload(a.host, path)
            good = got is None if want is None else (got is not None and want in got)
            failed += not good
            expect = "accepted" if want is None else "refused"
            print(f"{'ok  ' if good else 'FAIL'} {name}: expected {expect}, got {'accepted' if got is None else got}")
    if not a.older:
        print("skip: older signed image (no --older given)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
