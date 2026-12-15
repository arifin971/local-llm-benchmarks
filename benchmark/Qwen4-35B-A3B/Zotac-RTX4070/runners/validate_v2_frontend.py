#!/usr/bin/env python3
"""suite_v2 FE2 validation (CPU-only): materialize ===FILE: index.html from a response,
serve it on 127.0.0.1, run playwright-core checks. Writes validation_summary.json.

Usage: python validate_v2_frontend.py --response <FE2_visible.txt> --label <LABEL> [--out-root <dir>]
Exit 0 iff FE2 pass.
"""
import argparse, json, os, re, shutil, socket, subprocess, sys, time
from pathlib import Path

# Path-parameterized copy for publication (env overrides; defaults are relative).
BASE = Path(os.environ.get("BENCH_RUNS_DIR", "runs"))
NODE = os.environ.get("NODE_EXE", "node")
NODE_BIN = str(Path(NODE).parent) if os.sep in NODE else ""
NODE_MODULES = os.environ.get("NODE_MODULES", "")
VAL_SCRIPT = Path(os.environ.get("FE_VALIDATE_CJS", str(Path(__file__).resolve().parent / "frontend_validate_v2.cjs")))
PORT = 18099

def port_open(port):
    s = socket.socket(); s.settimeout(2)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()

def parse_files(text):
    files = []
    for m in re.finditer(r"===FILE:\s*(.+?)\s*===\s*\n(.*?)(?====END FILE===|===FILE:|\Z)", text or "", re.S):
        rel = m.group(1).strip().strip('`').replace("\\", "/")
        body = m.group(2)
        body = re.sub(r"^\s*```[A-Za-z0-9_-]*\s*\n", "", body)
        body = re.sub(r"\n```\s*$", "\n", body)
        parts = [p for p in rel.split("/") if p not in ("", ".", "..")]
        if parts:
            files.append(("/".join(parts), body))
    return files

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--response", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--out-root", default=None)
    a = ap.parse_args()

    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    outroot = Path(a.out_root) if a.out_root else (BASE / "frontend_validation_v2")
    outdir = outroot / f"{a.label}_{ts}"
    outdir.mkdir(parents=True, exist_ok=True)

    entry = {"task": "FE2", "label": a.label, "response": str(a.response)}
    text = Path(a.response).read_text(encoding="utf-8", errors="ignore")
    files = parse_files(text)
    entry["files"] = [r for r, _ in files]
    index_bodies = [b for r, b in files if r.lower().endswith("index.html")]
    if not index_bodies:
        # tolerate a bare HTML document in a fenced block
        m = re.search(r"```(?:html)?\s*\n(.*?)```", text, re.S | re.I)
        if m and "<html" in m.group(1).lower():
            index_bodies = [m.group(1)]
    if not index_bodies:
        entry.update({"pass": False, "stage": "no_index_html"})
        (outdir / "validation_summary.json").write_text(json.dumps(entry, indent=2), encoding="utf-8")
        print(json.dumps(entry))
        return 1

    repo = BASE / "frontend_repos_v2" / f"{a.label}_FE2"
    if repo.exists():
        shutil.rmtree(repo)
    repo.mkdir(parents=True)
    (repo / "index.html").write_text(index_bodies[0], encoding="utf-8")

    env = dict(**__import__("os").environ)
    import os
    env = dict(os.environ)
    env["PATH"] = NODE_BIN + ";" + env.get("PATH", "")
    env["NODE_PATH"] = NODE_MODULES
    env["CI"] = "1"

    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1", "--directory", str(repo)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(30):
            if port_open(PORT):
                break
            time.sleep(1)
        vr = subprocess.run([NODE, str(VAL_SCRIPT), f"http://127.0.0.1:{PORT}/", str(outdir)],
                            capture_output=True, text=True, timeout=600, env=env)
        lines = (vr.stdout or "").strip().splitlines()
        try:
            vres = json.loads(lines[-1]) if lines else {}
        except Exception:
            vres = {"error": "unparsable validator output", "stdout_tail": (vr.stdout or "")[-400:], "stderr_tail": (vr.stderr or "")[-400:]}
        vres["validator_rc"] = vr.returncode
        entry["playwright"] = vres
        entry["pass"] = bool(vres.get("pass"))
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except Exception:
            server.kill()
        time.sleep(2)
    entry["outdir"] = str(outdir)
    (outdir / "validation_summary.json").write_text(json.dumps(entry, indent=2), encoding="utf-8")
    print("VALIDATION_DONE", outdir, "pass=", entry["pass"], flush=True)
    print(json.dumps(entry))
    return 0 if entry["pass"] else 1

if __name__ == "__main__":
    sys.exit(main())
