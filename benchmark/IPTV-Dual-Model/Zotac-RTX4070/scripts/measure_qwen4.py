#!/usr/bin/env python3
"""Send N concurrent chat requests to a local Qwen4 server and time them.

This is the helper used for the four-player concurrency evidence.  It only
uses the public OpenAI-compatible endpoint on 127.0.0.1 and records latency
and token counts; it does not read model internals or change server state.

Example:
  python measure_qwen4.py --n 4 --out qwen4_under_load.json
"""
import argparse
import json
import statistics
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PROMPT = ("List five common causes of packet loss in an IPTV multicast network. "
          "One short line each, no preamble.")


def post(url, payload, timeout):
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer local"})
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = json.loads(response.read().decode("utf-8", "replace"))
    return body, (time.perf_counter() - started) * 1000.0


def one(index, base_url, model, max_tokens, timeout):
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": PROMPT}],
        "max_tokens": max_tokens,
        "temperature": 0.0,
    }
    started = time.perf_counter()
    try:
        body, http_ms = post(base_url.rstrip("/") + "/v1/chat/completions",
                             payload, timeout)
        usage = body.get("usage") or {}
        completion = usage.get("completion_tokens")
        wall = (time.perf_counter() - started) * 1000.0
        return {
            "index": index,
            "wall_ms": round(wall, 1),
            "http_ms": round(http_ms, 1),
            "ok": True,
            "completion_tokens": completion,
            "prompt_tokens": usage.get("prompt_tokens"),
            "tokens_per_s": (round(completion / (wall / 1000.0), 2)
                             if completion else None),
            "content": (body["choices"][0]["message"].get("content") or "")[:120],
            "error": "",
        }
    except Exception as exc:  # noqa: BLE001 - recorded per request
        return {
            "index": index,
            "wall_ms": round((time.perf_counter() - started) * 1000.0, 1),
            "http_ms": None,
            "ok": False,
            "completion_tokens": None,
            "prompt_tokens": None,
            "tokens_per_s": None,
            "content": "",
            "error": "%s: %s" % (type(exc).__name__, str(exc)[:160]),
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=4)
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--model", default="qwen4-35b-a3b-gsq-rco-iq3_xxs")
    parser.add_argument("--max-tokens", type=int, default=200)
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.n) as pool:
        rows = list(pool.map(
            lambda i: one(i, args.base_url, args.model, args.max_tokens,
                          args.timeout),
            range(args.n)))
    seconds = time.perf_counter() - started
    walls = [row["wall_ms"] for row in rows if row["ok"]]
    summary = {
        "requests": len(rows),
        "ok": sum(1 for row in rows if row["ok"]),
        "seconds": round(seconds, 1),
        "wall_ms_p50": round(statistics.median(walls), 1) if walls else None,
        "wall_ms_max": round(max(walls), 1) if walls else None,
        "tokens_per_s_p50": (
            round(statistics.median(row["tokens_per_s"] for row in rows
                                    if row.get("tokens_per_s")), 2)
            if walls else None),
        "rows": rows,
    }
    print(json.dumps({k: v for k, v in summary.items()
                      if k != "rows"}, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(summary, indent=2),
                                  encoding="utf-8")
    return 0 if summary["ok"] == summary["requests"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
