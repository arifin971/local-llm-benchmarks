#!/usr/bin/env python3
"""Verify SHA-256 hashes for local model/config files against a JSON manifest.

Manifest formats accepted:
  {"path/to/file": "<sha256>", ...}
  {"files": {"path/to/file": "<sha256>" | {"sha256": "..."}}, ...}

Exit code 0 iff every entry exists and matches. Prints one line per file.
"""
import argparse, hashlib, json, sys
from pathlib import Path

def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            b = f.read(8 * 1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest().upper()

def main():
    ap = argparse.ArgumentParser(description="Verify file hashes against a JSON manifest")
    ap.add_argument("--manifest", required=True, help="JSON manifest mapping paths to SHA-256 hashes")
    args = ap.parse_args()
    data = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    entries = data.get("files", data)
    failed = 0
    for rel, expected in entries.items():
        exp = expected["sha256"] if isinstance(expected, dict) else str(expected)
        p = Path(rel)
        if not p.exists():
            print(f"MISSING {rel}")
            failed += 1
            continue
        got = sha256_file(p)
        ok = got == exp.upper()
        print(f"{'OK' if ok else 'MISMATCH'} {rel} sha256={got}")
        failed += 0 if ok else 1
    print(f"RESULT {'PASS' if failed == 0 else 'FAIL'} failures={failed}/{len(entries)}")
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
