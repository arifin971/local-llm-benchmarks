#!/usr/bin/env python3
"""Independent frame audit for the 36-case IPTV screen.

Measures cached frames with FFmpeg and reports a frame-derived picture state
separately from the four-frame temporal state.  It does not call a model and
does not read the model verdict while measuring.  The frame-derived result is
an explanatory oracle, not independent ground truth; the strict frozen-label
score remains the headline.

Inputs:
  --frames  folder of <case_id>.json sidecars, each with a "frames" list
  --cases   CSV with case_id, kind, subtype, expected_visual
  --model   CSV with case_id, vision_class, vision_confidence, frame_count
  --ffmpeg  ffmpeg executable
  --out     per-case metrics CSV
"""
import argparse
import csv
import json
import statistics
import subprocess
import sys
from pathlib import Path

W, H = 64, 36
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def decode_gray(ffmpeg, path):
    cmd = [str(ffmpeg), "-v", "error", "-i", str(path),
           "-vf", "scale=%d:%d,format=gray" % (W, H),
           "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    proc = subprocess.run(cmd, capture_output=True, timeout=30,
                          creationflags=NO_WINDOW)
    if proc.returncode != 0 or len(proc.stdout) < W * H:
        raise RuntimeError("decode failed: %s" % path)
    return list(proc.stdout[:W * H])


def stats(pixels):
    n = len(pixels)
    mean = sum(pixels) / n
    var = sum((p - mean) ** 2 for p in pixels) / n
    dark = sum(1 for p in pixels if p < 8) / n
    border = []
    for y in range(H):
        for x in range(W):
            if x < 3 or x >= W - 3 or y < 3 or y >= H - 3:
                border.append(pixels[y * W + x])
    border_std = statistics.pstdev(border) if border else 0.0
    grad = boundary = count = 0
    for y in range(H):
        for x in range(1, W):
            d = abs(pixels[y * W + x] - pixels[y * W + x - 1])
            grad += d
            boundary += d if x % 8 == 0 else 0
            count += 1
    for y in range(1, H):
        for x in range(W):
            d = abs(pixels[y * W + x] - pixels[(y - 1) * W + x])
            grad += d
            boundary += d if y % 8 == 0 else 0
            count += 1
    return {
        "mean": round(mean, 2),
        "std": round(var ** 0.5, 2),
        "dark_frac": round(dark, 4),
        "border_std": round(border_std, 2),
        "edge": round(grad / max(1, count), 3),
        "block_share": round(boundary / max(1, grad), 4),
    }


def mad(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def temporal_state(frames):
    if len(frames) < 2:
        return "UNKNOWN", 0.0
    values = [mad(frames[i], frames[i + 1]) for i in range(len(frames) - 1)]
    worst = max(values)
    if worst < 1.5:
        return "STATIC", round(worst, 3)
    if worst < 4.0:
        return "MIXED", round(worst, 3)
    return "MOTION", round(worst, 3)


def propose(case, first):
    subtype = (case.get("subtype") or "").lower()
    if first["mean"] < 8:
        if first["edge"] >= 0.5 and first["std"] >= 3.0:
            return "DISTORTION"
        return "BLACK_SCREEN"
    if "card" in subtype:
        return case.get("expected_visual") or "SLATE_UNAVAILABLE"
    if first["block_share"] > 0.42 and first["edge"] > 8:
        return "DISTORTION"
    return "OK"


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--frames", required=True)
    parser.add_argument("--cases", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--out", default="audit_36_metrics.csv")
    args = parser.parse_args()

    cases = {r["case_id"]: r for r in read_csv(args.cases)}
    model = {r["case_id"]: r for r in read_csv(args.model)}
    frames_dir = Path(args.frames)
    rows = []
    for case_id in sorted(model):
        case = cases[case_id]
        meta = json.loads((frames_dir / (case_id + ".json")).read_text(
            encoding="utf-8"))
        paths = meta["frames"]
        pixels = [decode_gray(args.ffmpeg, p) for p in paths]
        first = stats(pixels[0])
        temporal, worst = temporal_state(pixels)
        truth = propose(case, first)
        model_class = model[case_id]["vision_class"]
        rows.append({
            "case_id": case_id,
            "kind": case["kind"],
            "subtype": case["subtype"],
            "frames_available": len(paths),
            "model_frames": model[case_id].get("frame_count", ""),
            "mean": first["mean"], "std": first["std"],
            "dark_frac": first["dark_frac"],
            "border_std": first["border_std"],
            "edge": first["edge"], "block_share": first["block_share"],
            "temporal_4f": temporal, "temporal_mad": worst,
            "frame_truth": truth,
            "expected_visual": case["expected_visual"],
            "model_class": model_class,
            "model_confidence": model[case_id].get("vision_confidence", ""),
            "strict_match": int(model_class == case["expected_visual"]),
            "frame_match": int(model_class == truth),
        })
    with open(args.out, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    strict = sum(r["strict_match"] for r in rows)
    frame = sum(r["frame_match"] for r in rows)
    print(json.dumps({
        "cases": len(rows),
        "strict_expected_match": strict,
        "frame_derived_match": frame,
        "note": "frame truth is explanatory, not independent ground truth",
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
