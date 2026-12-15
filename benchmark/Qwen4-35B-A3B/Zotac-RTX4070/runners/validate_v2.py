#!/usr/bin/env python3
"""suite_v2 execution-backed validators (CPU only, stdlib).

Usage:
  python validate_v2.py cod2 <response_visible.txt>
  python validate_v2.py sql2 <response_visible.txt> <suite_v2/prompts/SQL2.txt>
  python validate_v2.py ret2 <response_visible.txt> <suite_v2/ANSWER_KEY.json>
Prints/final line: JSON {"task":..., "pass":bool, "checks":{...}, "error":str|null}
Exit code 0 iff pass.
"""
import json, re, sqlite3, sys, tempfile, traceback
from pathlib import Path

def extract_fenced(text, lang=None):
    m = re.search(r"```(?:python|sql)?\s*\n(.*?)```", text or "", re.S | re.I)
    return m.group(1) if m else None

def check_cod2(text):
    checks = {}
    code = extract_fenced(text)
    checks["code_block"] = code is not None
    if code is None:
        return False, checks, "no fenced code block"
    try:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "ledger.py"
            p.write_text(code, encoding="utf-8")
            sys.path.insert(0, td)
            import importlib
            for mod in list(sys.modules):
                if mod == "ledger":
                    del sys.modules[mod]
            mod = importlib.import_module("ledger")
            sys.path.remove(td)
    except Exception as e:
        return False, checks, f"import failed: {e}"
    def eq(name, got, want):
        checks[name] = (got == want)
        return checks[name]
    try:
        eq("parse_1234_56", mod.parse_cents("$1,234.56"), 123456)
        eq("parse_neg", mod.parse_cents("-$12.00"), -1200)
        eq("parse_12_5", mod.parse_cents("12.5"), 1250)
        eq("parse_int", mod.parse_cents("12"), 1200)
        eq("parse_zero", mod.parse_cents("0"), 0)
        eq("parse_ws", mod.parse_cents("  $3.07 "), 307)
        for i, bad in enumerate(["", "abc", "1.2.3", "$", "1.234"]):
            try:
                mod.parse_cents(bad)
                checks[f"parse_invalid_{i}"] = False
            except ValueError:
                checks[f"parse_invalid_{i}"] = True
            except Exception:
                checks[f"parse_invalid_{i}"] = False
        eq("summarize_main", mod.summarize([("food", "$10.00"), ("rent", "$500"), ("food", "-$2.50"), ("rent", "100.00")]),
           {"total_cents": 60750, "by_category": {"food": 750, "rent": 60000}, "count": 4, "largest_category": "rent", "negative_count": 1})
        eq("summarize_empty", mod.summarize([]),
           {"total_cents": 0, "by_category": {}, "count": 0, "largest_category": None, "negative_count": 0})
        eq("summarize_tie", mod.summarize([("a", "1.00"), ("b", "1.00")]),
           {"total_cents": 200, "by_category": {"a": 100, "b": 100}, "count": 2, "largest_category": "a", "negative_count": 0})
        eq("summarize_zero_cat", mod.summarize([("x", "1.00"), ("x", "-$1.00")]),
           {"total_cents": 0, "by_category": {"x": 0}, "count": 2, "largest_category": "x", "negative_count": 1})
    except Exception as e:
        return False, checks, f"execution error: {e}\n{traceback.format_exc()[-600:]}"
    passed = all(checks.values())
    return passed, checks, None if passed else "one or more COD2 checks failed"

def check_sql2(text, prompt_text):
    checks = {}
    sql = extract_fenced(text)
    if sql is None:
        sql = (text or "").strip()
    sql = sql.strip().rstrip(";")
    checks["single_statement"] = sql.count(";") == 0 and bool(sql)
    if not checks["single_statement"]:
        return False, checks, "response is not a single SQL statement"
    inserts = re.findall(r"INSERT INTO .*?;", prompt_text, re.S)
    checks["prompt_inserts_parsed"] = len(inserts) == 2
    con = sqlite3.connect(":memory:")
    cur = con.cursor()
    cur.executescript(
        "CREATE TABLE artists (id INTEGER PRIMARY KEY, name TEXT);"
        "CREATE TABLE tracks (id INTEGER PRIMARY KEY, artist_id INTEGER, title TEXT, price_cents INTEGER, active INTEGER);")
    for ins in inserts:
        cur.executescript(ins)
    expected = [tuple(r) for r in cur.execute(
        "SELECT a.name, SUM(t.price_cents) AS total_cents, COUNT(*) AS n_tracks "
        "FROM artists a JOIN tracks t ON t.artist_id = a.id WHERE t.active = 1 "
        "GROUP BY a.id, a.name HAVING COUNT(*) >= 2 ORDER BY total_cents DESC, a.name ASC").fetchall()]
    try:
        got_raw = cur.execute(sql).fetchall()
    except Exception as e:
        return False, checks, f"model SQL execution failed: {e}"
    try:
        got = [(str(r[0]), int(r[1]), int(r[2])) for r in got_raw]
    except Exception as e:
        return False, checks, f"unexpected result shape: {got_raw!r} ({e})"
    checks["columns"] = [d[0] for d in cur.description] == ["name", "total_cents", "n_tracks"] if cur.description else False
    checks["rows_exact_ordered"] = (got == expected)
    checks["_expected"] = expected
    checks["_got"] = got
    passed = checks["rows_exact_ordered"] and checks["columns"]
    err = None if passed else f"rows mismatch: got={got} expected={expected}"
    return passed, checks, err

def check_ret2(text, key):
    checks = {}
    want = key["RET2"]
    obj = None
    try:
        s = text.index("{"); e = text.rindex("}") + 1
        obj = json.loads(text[s:e])
    except Exception:
        obj = None
    checks["json_parsed"] = obj is not None
    if obj is None:
        return False, checks, "no JSON object in response"
    for k in ("early", "mid", "late"):
        checks[f"{k}_exact"] = (obj.get(k) == want[k])
    passed = all(checks.values())
    return passed, checks, None if passed else f"marker mismatch: got={obj} want={want}"

def main():
    mode = sys.argv[1]
    resp = Path(sys.argv[2]).read_text(encoding="utf-8", errors="ignore")
    if mode == "cod2":
        passed, checks, err = check_cod2(resp)
    elif mode == "sql2":
        prompt_text = Path(sys.argv[3]).read_text(encoding="utf-8")
        passed, checks, err = check_sql2(resp, prompt_text)
        for extra in ("_expected", "_got"):
            checks.pop(extra, None)
    elif mode == "ret2":
        key = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
        passed, checks, err = check_ret2(resp, key)
    else:
        print(json.dumps({"task": mode, "pass": False, "checks": {}, "error": "unknown mode"}))
        return 2
    print(json.dumps({"task": mode.upper(), "pass": bool(passed), "checks": checks, "error": err}))
    return 0 if passed else 1

if __name__ == "__main__":
    sys.exit(main())
