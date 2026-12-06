"""Verify that the frozen prospective configuration and research engine are unchanged."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "config" / "prospective_freeze_manifest.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify(manifest_path: Path = DEFAULT_MANIFEST) -> list[str]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    failures: list[str] = []
    for relative, expected in manifest["critical_files"].items():
        path = ROOT / relative
        if not path.is_file():
            failures.append(f"MISSING {relative}")
            continue
        actual = sha256(path)
        if actual != expected:
            failures.append(f"DIGEST_MISMATCH {relative}: expected={expected} actual={actual}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    arguments = parser.parse_args()
    failures = verify(arguments.manifest)
    if failures:
        print("PROSPECTIVE_FREEZE_INVALID")
        for failure in failures:
            print(failure)
        return 1
    print("PROSPECTIVE_FREEZE_VERIFIED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
