#!/usr/bin/env python3
"""Verify a published benchmark tree against RELEASE_MANIFEST.json.

Every listed file must exist with the recorded size and SHA-256.  Every file
in the tree except RELEASE_MANIFEST.json must be listed.  The scan also
rejects the private-address markers used by the source benchmark.

Example:
  python verify_release.py .
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

CHUNK = 1024 * 1024
FORBIDDEN = (b"239." b"255.", b"channel_" b"name")


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(CHUNK)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    manifest_path = root / "RELEASE_MANIFEST.json"
    if not manifest_path.is_file():
        raise SystemExit("missing " + str(manifest_path))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    listed = {item["path"]: item for item in manifest.get("files", [])}
    problems = []
    for rel, item in sorted(listed.items()):
        path = root / rel
        if not path.is_file():
            problems.append("missing: " + rel)
            continue
        if path.stat().st_size != int(item["bytes"]):
            problems.append("size mismatch: " + rel)
            continue
        if sha256(path) != item["sha256"]:
            problems.append("hash mismatch: " + rel)
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if rel == "RELEASE_MANIFEST.json":
            continue
        if rel not in listed:
            problems.append("unlisted: " + rel)
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name == "RELEASE_MANIFEST.json":
            continue
        rel = path.relative_to(root).as_posix()
        data = path.read_bytes()
        for marker in FORBIDDEN:
            if marker in data:
                problems.append("private marker %r in %s" % (
                    marker.decode("ascii", "replace"),
                    path.relative_to(root).as_posix()))
    if problems:
        print("RELEASE FAIL (%d problems)" % len(problems))
        for problem in problems:
            print(" -", problem)
        return 1
    print("RELEASE OK files=%d tag=%s" % (
        len(listed), manifest.get("tag", "")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
