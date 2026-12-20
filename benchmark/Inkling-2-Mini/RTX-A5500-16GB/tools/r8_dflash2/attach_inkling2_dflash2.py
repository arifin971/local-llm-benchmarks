#!/usr/bin/env python3
"""Attach official pinned Inkling-2-Mini-DFlash2 to a SEPARATE copy of the sealed GSQ-RCO IQ3_S pack.

Uses Basalt-Ampere's existing converter logic (tools/convert/checkpoint_inkling2.py::Dflash2)
to create dflash2.* tensors exactly as `checkpoint_inkling2.py --dflash2 DIR` does, writes
them to a new `dflash2` section appended past EOF, and rewrites only `meta` so every original
target section (experts, gguf, tokenizer, experts.layout) stays byte-for-byte in place.

The production pack is never opened for writing. No full-model download, no requantization of
target weights, no in-place mutation of the incumbent pack.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import os
import pathlib
import shutil
import sys
import time

CAMP = r"<R8>"
TOOLS = os.path.join(CAMP, "work", "r6", "Basalt-Ampere", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "convert"))
import model_file as MF  # noqa: E402
import model_sections as S  # noqa: E402
import checkpoint_inkling2 as CI  # noqa: E402

PY = sys.executable
PROD_PACK = os.path.join(CAMP, "models", "A_IQ3S", "Inkling-2-Mini-GSQ-RCO-IQ3_S.basalt")
EXPECTED_SOURCE_SHA = "DB26E45E11B666386DF5B556F1F943C3B78DB9CBB653FDDF52310377E6F6C526"
OFFICIAL_CONFIG_SHA = "d094e435eb939e01fca6297f637c5af35e3da4b552f8e1ab0a181cd278a1cefa"
OFFICIAL_DRAFTER_SHA = "217980ab00d116693fa5946df7bbfd967caf5fac1f529afd541fbd470ddb54ee"
OFFICIAL_REPO = "incoai/Inkling-2-Mini-DFlash2"
OFFICIAL_COMMIT = "4f9088ea66c21f2b99ed657d1941c306b03e84d2"


def sha256_file(path, chunk=8 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def _stub_ck(old_meta):
    kv = old_meta["gguf_kv"]
    tc = {
        "unpadded_vocab_size": len(kv["tokenizer.ggml.tokens"]),
        "hidden_size": int(kv["inkling2.embedding_length"]),
        "vocab_size": int(kv["inkling2.vocab_size"]),
        "num_hidden_layers": int(kv["inkling2.block_count"]),
        "loop_config": {
            "core_start": int(kv["inkling2.loop.start"]),
            "core_end": int(kv["inkling2.loop.end"]),
            "num_passes": int(kv["inkling2.loop.count"]),
        },
    }

    class Stub:
        pass

    ck = Stub()
    ck.text = tc
    return ck, tc


def _q8_bytes(rows, cols):
    return rows * (cols // 32) * 34


def expected_plan_bytes(n_vocab):
    """The exact tensor names, types, ids and byte sizes dflash2.cpp::dflash2_plan expects."""
    E, Q, KV, Dyn, R, ff = 2304, 4096, 1024, 576, 256, 6912
    out = {
        "dflash2.fc.weight": ("Q8_0", 8, [4 * E, E], _q8_bytes(E, 4 * E)),
        "dflash2.hidden_norm.weight": ("F32", 0, [E], E * 4),
        "dflash2.norm.weight": ("F32", 0, [E], E * 4),
        "dflash2.selector.hidden.weight": ("BF16", 30, [E, R], R * E * 2),
        "dflash2.selector.pred": ("BF16", 30, [R, n_vocab], n_vocab * R * 2),
        "dflash2.selector.succ": ("BF16", 30, [R, n_vocab], n_vocab * R * 2),
    }
    for l in range(5):
        b = f"dflash2.blk.{l}."
        out[b + "attn_q.weight"] = ("Q8_0", 8, [E, Q], _q8_bytes(Q, E))
        out[b + "attn_k.weight"] = ("Q8_0", 8, [E, KV], _q8_bytes(KV, E))
        out[b + "attn_v.weight"] = ("Q8_0", 8, [E, KV], _q8_bytes(KV, E))
        out[b + "attn_output.weight"] = ("Q8_0", 8, [Q, E], _q8_bytes(E, Q))
        out[b + "ffn_gate.weight"] = ("Q8_0", 8, [E, ff], _q8_bytes(ff, E))
        out[b + "ffn_up.weight"] = ("Q8_0", 8, [E, ff], _q8_bytes(ff, E))
        out[b + "ffn_down.weight"] = ("Q8_0", 8, [ff, E], _q8_bytes(E, ff))
        out[b + "attn_conv.weight"] = ("Q8_0", 8, [E, Dyn], _q8_bytes(Dyn, E))
        out[b + "ffn_conv.weight"] = ("Q8_0", 8, [E, Dyn], _q8_bytes(Dyn, E))
        out[b + "attn_conv.base"] = ("F32", 0, [E, 2, 2], 4 * E * 4)
        out[b + "ffn_conv.base"] = ("F32", 0, [E, 2, 2], 4 * E * 4)
        out[b + "attn_norm.weight"] = ("F32", 0, [E], E * 4)
        out[b + "post_attention_norm.weight"] = ("F32", 0, [E], E * 4)
        out[b + "attn_q_norm.weight"] = ("F32", 0, [128], 128 * 4)
        out[b + "attn_k_norm.weight"] = ("F32", 0, [128], 128 * 4)
    return out


def validate_runtime_geometry(df, old_meta, tc):
    """Mirror pack.cpp open_pack + dflash2.cpp dflash2_plan geometry checks statically."""
    g = old_meta["gguf_kv"]
    visits = int(g["inkling2.loop.start"]) + int(g["inkling2.loop.count"]) * (
        int(g["inkling2.loop.end"]) - int(g["inkling2.loop.start"])) + (
        int(g["inkling2.block_count"]) - int(g["inkling2.loop.end"]))
    problems = []
    cfg = df.config
    dc = cfg["dflash_config"]
    checks = [
        ("architectures", cfg.get("architectures") == ["DFlash2DraftModel"]),
        ("hidden width 2304", int(cfg["hidden_size"]) == 2304 == int(tc["hidden_size"])),
        ("vocab 201024", int(cfg["vocab_size"]) == 201024 == int(tc["vocab_size"])),
        ("unpadded vocab 200058", df.n_vocab == 200058),
        ("5 layers", int(cfg["num_hidden_layers"]) == 5),
        ("block 8", int(dc["block_size"]) == 8),
        ("heads 32/kv8/128", int(cfg["num_attention_heads"]) == 32 and int(cfg["num_key_value_heads"]) == 8 and int(cfg["head_dim"]) == 128),
        ("ff 6912", int(cfg["intermediate_size"]) == 6912 and 6912 % 256 == 0),
        ("window 2048", int(cfg["sliding_window"]) == 2048),
        ("conv 2/16", int(dc["conv_kernel_size"]) == 2 and int(dc["conv_group_size"]) == 16),
        ("selector 256/16", int(dc["selector_rank"]) == 256 and int(dc["selector_top_k"]) == 16),
        ("softcap 30", float(dc["final_logit_softcapping"]) == 30.0 and dc.get("selector_softcap_mode") == "after_correction"),
        ("mask_token 200056", int(dc["mask_token_id"]) == 200056 < df.n_vocab),
        ("targets [5,23,41,48]", [int(x) for x in dc["target_layer_ids"]] == [5, 23, 41, 48]),
        ("targets end at visit count 48", int(dc["target_layer_ids"][-1]) == visits == 48),
        ("pack embedding 2304", int(g["inkling2.embedding_length"]) == 2304),
        ("noncausal", cfg.get("is_causal") is False),
        ("all sliding_attention", set(cfg.get("layer_types", [])) == {"sliding_attention"}),
        ("no attention bias", cfg.get("attention_bias") is False),
        ("silu", cfg.get("hidden_act", "silu") == "silu"),
    ]
    for name, ok in checks:
        if not ok:
            problems.append("geometry check failed: " + name)
    exp = expected_plan_bytes(df.n_vocab)
    if set(exp) != set(df.tensors):
        problems.append("tensor set mismatch missing=%s extra=%s" % (
            sorted(set(exp) - set(df.tensors))[:5], sorted(set(df.tensors) - set(exp))[:5]))
    for name, (typename, type_id, shape, nbytes) in exp.items():
        t = df.tensors.get(name)
        if t is None:
            continue
        if t.type_name != typename or t.type_id != type_id:
            problems.append(f"{name}: type {t.type_name}/{t.type_id} != {typename}/{type_id}")
        if [int(x) for x in t.ne] != shape:
            problems.append(f"{name}: shape {t.ne} != {shape}")
        if t.expected_bytes() != nbytes:
            problems.append(f"{name}: bytes {t.expected_bytes()} != {nbytes}")
    if problems:
        raise SystemExit("TENSOR_COMPATIBILITY_FAILED:\n  " + "\n  ".join(problems))
    return {"checks": len(checks), "tensors": len(exp), "visits": visits,
            "expected_plan_bytes": sum(v[3] for v in exp.values()), "problems": []}


def build_section(df, section_path, workers, alignment=4096):
    """Write the raw dflash2 section with converter Dflash2 chunks aligned like ModelWriter.add_parts."""
    offsets = {}
    pos = 0
    t0 = time.time()
    pool = multiprocessing.Pool(processes=workers)
    try:
        with open(section_path, "wb") as f:
            for i, (name, t) in enumerate(df.tensors.items(), 1):
                pad = (-pos) % alignment
                if pad:
                    f.write(b"\0" * pad)
                    pos += pad
                offsets[name] = pos
                n = 0
                if t.type_name == "Q8_0":
                    for b in df.chunks(name, pool):
                        f.write(b)
                        n += len(b)
                else:
                    b = df.float_bytes(name)
                    f.write(b)
                    n += len(b)
                want = t.expected_bytes()
                if n != want:
                    raise RuntimeError(f"{name}: wrote {n} bytes, expected {want}")
                pos += n
                if i % 8 == 0 or i == len(df.tensors):
                    print(f"  [{i}/{len(df.tensors)}] {name} {n} bytes (section pos {pos}) {time.time()-t0:.1f}s", flush=True)
    finally:
        pool.close()
        pool.join()
    return offsets, pos


def verify_new_pack(source, out, old_meta, new_meta, df, offsets, section_size, section_sha, source_sections, undo_dir):
    old = MF.ModelFile(source)
    new = MF.ModelFile(out)
    errors = []
    # 1. all original non-meta sections must have identical offset/size/digest and verify
    for name, tup in old.sections.items():
        if name == "meta":
            continue
        if new.sections.get(name) != tup:
            errors.append(f"original section changed in table: {name}")
        elif not new.verify(name):
            errors.append(f"original section bytes/hash mismatch: {name}")
    # 2. new sections verify
    if "dflash2" not in new.sections:
        errors.append("dflash2 section missing")
    elif new.section("dflash2")[1] != section_size:
        errors.append(f"dflash2 section size {new.section('dflash2')[1]} != {section_size}")
    elif not new.verify("dflash2"):
        errors.append("dflash2 section hash mismatch")
    if "dflash2" in new.sections and new.sections["dflash2"][2] != bytes.fromhex(section_sha):
        errors.append("dflash2 section stored digest != section_sha")
    if not new.verify("meta"):
        errors.append("new meta hash mismatch")
    # 3. every original target tensor entry preserved exactly; drafter entries replaced
    old_ts = old_meta["tensors"]
    new_ts = new_meta["tensors"]
    old_targets = {k: v for k, v in old_ts.items() if not k.startswith("dspark.")}
    if len(old_targets) != 656:
        errors.append(f"old target tensor count {len(old_targets)} != 656")
    for k, v in old_targets.items():
        if new_ts.get(k) != v:
            errors.append(f"target tensor meta changed: {k}")
    if any(k.startswith("dspark.") for k in new_ts):
        errors.append("dspark tensor entries still present in new meta")
    # 4. gguf_kv target keys preserved, dspark keys removed, dflash2 keys added
    old_kv = old_meta["gguf_kv"]
    new_kv = new_meta["gguf_kv"]
    for k, v in old_kv.items():
        if k.startswith("inkling2.dspark."):
            if k in new_kv:
                errors.append(f"dspark metadata key remains: {k}")
        elif new_kv.get(k) != v:
            errors.append(f"target gguf_kv changed: {k}")
    for k, v in df.kv().items():
        if new_kv.get(k) != v:
            errors.append(f"dflash2 metadata key missing/changed: {k} ({new_kv.get(k)!r} != {v!r})")
    # 5. dflash2 tensor metadata and layout bounds
    sec_off, sec_size = new.section("dflash2")
    pos = 0
    for name, t in df.tensors.items():
        want_off = pos + ((-pos) % 4096)
        if offsets[name] != want_off:
            errors.append(f"{name}: offset {offsets[name]} != expected aligned {want_off}")
        pos = offsets[name] + t.expected_bytes()
        m = new_ts.get(name)
        if not m:
            errors.append(f"dflash2 tensor meta missing: {name}")
            continue
        want = {"type": t.type_name, "type_id": t.type_id, "shape": [int(x) for x in t.ne],
                "bytes": t.expected_bytes(), "offset": offsets[name], "section": "dflash2"}
        if m != want:
            errors.append(f"dflash2 tensor meta mismatch {name}: {m} != {want}")
        if offsets[name] + t.expected_bytes() > sec_size:
            errors.append(f"dflash2 tensor out of section bounds: {name}")
    if pos != sec_size:
        errors.append(f"dflash2 layout ends at {pos}, section is {sec_size}")
    # 6. content spot checks from new pack section vs converter output / raw drafter
    def read_section_slice(off, n):
        with open(out, "rb") as f:
            f.seek(sec_off + off)
            return f.read(n)
    # F32 hidden_norm independently derived from raw BF16
    import numpy as np
    t = df.tensors["dflash2.hidden_norm.weight"]
    f, raw_off, _, shape, nbytes = df.t[t.src]
    raw = np.fromfile(f, dtype="<u2", count=nbytes // 2, offset=raw_off)
    want = (raw.astype(np.uint32) << 16).view(np.float32).astype("<f4").tobytes()
    got_hn = read_section_slice(offsets["dflash2.hidden_norm.weight"], t.expected_bytes())
    if got_hn != want:
        errors.append("hidden_norm F32 content mismatch len=%d/%d first=%s/%s" % (len(got_hn), len(want), got_hn[:16].hex(), want[:16].hex()))
    # BF16 selector pred prefix independently checked against raw source rows (unpadded vocab)
    t = df.tensors["dflash2.selector.pred"]
    f, raw_off, _, shape, nbytes = df.t[t.src]
    keep = df.n_vocab * shape[1] * 2
    with open(f, "rb") as rf, open(out, "rb") as of:
        rf.seek(raw_off)
        of.seek(sec_off + offsets["dflash2.selector.pred"])
        left = keep
        while left:
            k = min(8 << 20, left)
            if rf.read(k) != of.read(k):
                errors.append("selector.pred content mismatch")
                break
            left -= k
    # One Q8 tensor recomputed through converter _job
    name = "dflash2.blk.0.attn_k.weight"
    t = df.tensors[name]
    f, raw_off, _, shape, nbytes = df.t[t.src]
    ne0, ne1 = t.ne
    got = CI._job(("q8", str(f), raw_off, ne0, 0, ne1))
    if len(got) != t.expected_bytes() or got != read_section_slice(offsets[name], t.expected_bytes()):
        errors.append(f"Q8 content mismatch: {name}")
    if errors:
        raise SystemExit("PACK_VERIFY_FAILED:\n  " + "\n  ".join(errors[:40]))
    return {
        "original_non_meta_sections_preserved": len([n for n in old.sections if n != "meta"]),
        "original_section_digests_verified": True,
        "target_tensors_preserved_exact": len(old_targets),
        "dflash2_tensors_verified": len(df.tensors),
        "dflash2_section_offset": sec_off,
        "dflash2_section_size": sec_size,
        "dflash2_section_stored_digest_matches_file": True,
        "spot_checks": ["hidden_norm F32 vs raw BF16", "selector.pred full unpadded rows vs raw BF16", "blk.0.attn_k Q8 recomputed via converter._job"],
        "undo_dir": undo_dir,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-pack", default=PROD_PACK)
    ap.add_argument("--drafter", default=os.path.join(r"<R2>", "models", "dflash2.safetensors"))
    ap.add_argument("--config", default=os.path.join(CAMP, "work", "r8_dflash2", "official", "config.json"))
    ap.add_argument("--out", default=os.path.join(CAMP, "models", "A_IQ3S_DFLASH2", "Inkling-2-Mini-GSQ-RCO-IQ3_S-DFlash2.basalt"))
    ap.add_argument("--report", default=os.path.join(CAMP, "work", "r8_dflash2", "attach_report.json"))
    ap.add_argument("--undo-dir", default=None)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--plan-only", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    source = os.path.abspath(a.source_pack)
    out = os.path.abspath(a.out)
    if os.path.normcase(source) == os.path.normcase(out):
        raise SystemExit("refusing to write in place over source pack")
    if os.path.normcase(out) == os.path.normcase(os.path.abspath(PROD_PACK)):
        raise SystemExit("refusing to touch production pack path")
    if os.path.exists(out) and not a.force:
        raise SystemExit(f"output exists (use --force): {out}")
    if not os.path.isfile(source) or not os.path.isfile(a.drafter) or not os.path.isfile(a.config):
        raise SystemExit("missing input file")

    config_sha = sha256_file(a.config)
    drafter_sha = sha256_file(a.drafter)
    if config_sha != OFFICIAL_CONFIG_SHA:
        raise SystemExit(f"config sha {config_sha} != official {OFFICIAL_CONFIG_SHA}")
    if drafter_sha != OFFICIAL_DRAFTER_SHA:
        raise SystemExit(f"drafter sha {drafter_sha} != official {OFFICIAL_DRAFTER_SHA}")
    print("inputs verified: config", config_sha, "drafter", drafter_sha, "bytes", os.path.getsize(a.drafter), flush=True)

    m0 = MF.ModelFile(source)
    old_sections = dict(m0.sections)
    old_meta = json.loads(m0.read("meta"))
    if old_meta.get("arch") != "inkling2":
        raise SystemExit("source is not an inkling2 pack")
    source_sha = sha256_file(source)
    print("source pack sha256", source_sha, flush=True)
    if source_sha.upper() != EXPECTED_SOURCE_SHA:
        raise SystemExit(f"source pack sha {source_sha} != expected {EXPECTED_SOURCE_SHA}")

    ck, tc = _stub_ck(old_meta)
    stage_dir = os.path.join(CAMP, "work", "r8_dflash2", "staging")
    if os.path.isdir(stage_dir):
        shutil.rmtree(stage_dir)
    os.makedirs(stage_dir)
    os.link(os.path.abspath(a.drafter), os.path.join(stage_dir, "model.safetensors"))
    shutil.copyfile(a.config, os.path.join(stage_dir, "config.json"))
    df = CI.Dflash2(stage_dir, ck)
    compat = validate_runtime_geometry(df, old_meta, tc)
    plan_bytes = sum(t.expected_bytes() for t in df.tensors.values())
    aligned_bytes = 0
    for t in df.tensors.values():
        aligned_bytes += (-aligned_bytes) % 4096 + t.expected_bytes()
    print("TENSOR_COMPATIBILITY_OK", json.dumps({**compat, "section_bytes": aligned_bytes}), flush=True)
    if a.plan_only:
        return

    out_dir = os.path.dirname(out)
    os.makedirs(out_dir, exist_ok=True)
    work_dir = os.path.join(CAMP, "work", "r8_dflash2")
    os.makedirs(work_dir, exist_ok=True)
    section_path = os.path.join(work_dir, "dflash2.section.tmp")
    tmp_out = out + ".partial"
    if os.path.exists(tmp_out):
        os.remove(tmp_out)
    undo_dir = a.undo_dir or os.path.join(work_dir, "undo", time.strftime("attach_%Y%m%d_%H%M%S"))
    if os.path.exists(undo_dir):
        raise SystemExit(f"undo dir exists: {undo_dir}")

    t0 = time.time()
    print("building dflash2 section via checkpoint_inkling2.Dflash2...", flush=True)
    offsets, section_size = build_section(df, section_path, a.workers, MF.TENSOR_ALIGN)
    section_sha = sha256_file(section_path)
    print(f"section built: {section_size} bytes sha256 {section_sha} in {time.time()-t0:.1f}s", flush=True)
    if section_size != aligned_bytes:
        raise SystemExit(f"section size {section_size} != aligned {aligned_bytes}")

    new_meta = json.loads(json.dumps(old_meta))
    kv = new_meta["gguf_kv"]
    for k in [k for k in list(kv) if k.startswith("inkling2.dspark.")]:
        del kv[k]
    kv.update(df.kv())
    ts = new_meta["tensors"]
    for k in [k for k in list(ts) if k.startswith("dspark.")]:
        del ts[k]
    for name, t in df.tensors.items():
        ts[name] = {"type": t.type_name, "type_id": t.type_id, "shape": [int(x) for x in t.ne],
                    "bytes": t.expected_bytes(), "offset": offsets[name], "section": "dflash2"}
    new_meta["dspark"] = None
    new_meta["dflash2"] = {
        "source": "official pinned DFlash2DraftModel (incoai/Inkling-2-Mini-DFlash2)",
        "repo": OFFICIAL_REPO,
        "commit": OFFICIAL_COMMIT,
        "section": "dflash2",
        "attach_tool": "tools/r8_dflash2/attach_inkling2_dflash2.py",
        "converter_logic": "work/r6/Basalt-Ampere/tools/convert/checkpoint_inkling2.py::Dflash2",
        "form": "projections Q8_0 from BF16, norms and conv base kernels F32, selector BF16 (padded vocabulary rows dropped)",
        "files": [
            {"path": "config.json", "size": os.path.getsize(a.config), "sha256": config_sha},
            {"path": "model.safetensors", "size": os.path.getsize(a.drafter), "sha256": drafter_sha,
             "local_source_alias": "<R2>/models/dflash2.safetensors"},
        ],
        "target_pack_sha256": EXPECTED_SOURCE_SHA,
    }
    if isinstance(new_meta.get("converter"), dict):
        new_meta["converter"] = dict(new_meta["converter"], drafter_attach="tools/r8_dflash2/attach_inkling2_dflash2.py")
    new_meta_bytes = json.dumps(new_meta, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    print("new meta bytes", len(new_meta_bytes), "tensors", len(ts), flush=True)

    print("copying source pack to separate output...", flush=True)
    tcopy = time.time()
    shutil.copyfile(source, tmp_out)
    print(f"copied {os.path.getsize(tmp_out)} bytes in {time.time()-tcopy:.1f}s", flush=True)
    print("appending dflash2 section and new meta (append_section preserves all other sections)...", flush=True)
    MF.append_section(tmp_out, "dflash2", section_path, new_meta_bytes, undo_dir)
    print("verifying new pack...", flush=True)
    tver = time.time()
    verify = verify_new_pack(source, tmp_out, old_meta, new_meta, df, offsets, section_size, section_sha, old_sections, undo_dir)
    print(f"verify ok in {time.time()-tver:.1f}s", flush=True)
    new_sha = sha256_file(tmp_out)
    new_size = os.path.getsize(tmp_out)
    os.replace(tmp_out, out)
    # production source must be untouched
    st = os.stat(source)
    report = {
        "task": "R8 DFlash2 separate pack attachment",
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "source_pack": source,
        "source_pack_sha256_before": source_sha,
        "source_pack_sha256_expected": EXPECTED_SOURCE_SHA,
        "source_pack_size": os.path.getsize(source),
        "source_pack_mtime_after": st.st_mtime,
        "production_pack_written": False,
        "out_pack": out,
        "out_pack_sha256": new_sha,
        "out_pack_size": new_size,
        "out_pack_delta_bytes": new_size - os.path.getsize(source),
        "dflash2_section_sha256": section_sha,
        "dflash2_section_size": section_size,
        "dflash2_section_alignment": MF.TENSOR_ALIGN,
        "dflash2_tensor_count": len(df.tensors),
        "dflash2_plan_bytes": plan_bytes,
        "official_config_sha256": config_sha,
        "official_drafter_sha256": drafter_sha,
        "official_repo": OFFICIAL_REPO,
        "official_commit": OFFICIAL_COMMIT,
        "tensor_compatibility": compat,
        "preservation_verify": verify,
        "undo_dir_for_new_pack": undo_dir,
        "elapsed_s": round(time.time() - t0, 1),
        "note": "All original non-meta sections are byte-identical in place; all 656 original target tensor entries and all non-dspark target metadata keys preserved; dspark metadata removed, orphan dspark/weights section retained byte-identical but unreferenced.",
    }
    os.makedirs(os.path.dirname(a.report), exist_ok=True)
    json.dump(report, open(a.report, "w", encoding="utf-8"), indent=1)
    # remove temporary raw section file (section verified in pack, digest in report)
    try:
        os.remove(section_path)
    except OSError:
        pass
    print("ATTACH_OK", json.dumps({k: report[k] for k in ("out_pack", "out_pack_sha256", "out_pack_size", "dflash2_section_size")}, indent=1), flush=True)


if __name__ == "__main__":
    main()
