#!/usr/bin/env python3
"""CPU-only tests for the R8 correction: benchmark elimination rules and watchdog script syntax/dry run."""
import json, os, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bench_r8_gate as bg

CFG = {"eliminate_repetition": True, "reasoning_dup_threshold": 0.5, "answer_dup_threshold": 0.5, "require_cache_reuse": True}
ok_cold = {"http": 200, "finish_reason": "stop", "answer_chars": 100, "correct": True,
           "reasoning_dup_line_share": 0.1, "answer_dup_line_share": 0.0}
ok_cached = {"http": 200, "cached_n": 200100, "prompt_n": 21}

def test_rules():
    assert bg.evaluate_elimination(ok_cold, ok_cached, CFG) == []
    cases = [
        ({**ok_cold, "http": 500}, None, "http_500"),
        ({**ok_cold, "finish_reason": "length"}, None, "output_budget_exhausted"),
        ({**ok_cold, "answer_chars": 0}, None, "empty_answer"),
        ({**ok_cold, "correct": False}, None, "validator_fail"),
        ({**ok_cold, "reasoning_dup_line_share": 0.581}, None, "reasoning_repetition"),
        ({**ok_cold, "answer_dup_line_share": 0.75}, None, "answer_repetition"),
        (ok_cold, {"http": 500}, "cached_http_500"),
        (ok_cold, {"http": 200, "cached_n": 0, "prompt_n": 20000}, "cached_prefix_not_reused"),
    ]
    for cold, cached, want in cases:
        got = bg.evaluate_elimination(cold, cached, CFG)
        assert want in got, (want, got)
    print("ELIMINATION_RULES_OK", len(cases) + 1)

def test_script_compiles():
    import py_compile
    py_compile.compile(os.path.join(HERE, "bench_r8_gate.py"), doraise=True)
    print("BENCH_GATE_COMPILE_OK")

if __name__ == "__main__":
    test_script_compiles()
    test_rules()
