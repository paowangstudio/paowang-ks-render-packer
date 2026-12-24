"""v2.5 界面版补充验收：多样本真实 BIP 覆盖面 + 引用路径可移植性量化 + 边界输入。

只读真实 BIP 与 KS 资源目录，不写任何真实文件；边界输入只在临时目录进行。
"""
import io
import json
import os
import sys
import tempfile
import time
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

import bip_to_ksp as core

SAMPLES = [
    ("BR-10/主图",            r"D:\2026\BR-10\02- 模型源文件\主图.bip",                 r"D:\2026\BR-10\02- 模型源文件\KS"),
    ("BR-10/耳塞",            r"D:\2026\BR-10\02- 模型源文件\耳塞.bip",                 r"D:\2026\BR-10\02- 模型源文件\KS"),
    ("BR-10/BR-10",           r"D:\2026\BR-10\02- 模型源文件\BR-10.bip",               r"D:\2026\BR-10\02- 模型源文件\KS"),
    ("NTT165/NTT162-63-主图", r"D:\2026\NTT\NTT165\NTT162-63-主图.bip",                r"D:\2026\NTT\NTT165\KS"),
    ("NTT151/NTT162-63-主图", r"D:\2026\NTT\NTT151\02- 模型源文件\NTT162-63-主图.bip", r"D:\2026\NTT\NTT151\02- 模型源文件\KS"),
    ("NTT151/NTT14S-主图",    r"D:\2026\NTT\NTT151\02- 模型源文件\NTT14S-主图.bip",    r"D:\2026\NTT\NTT151\02- 模型源文件\KS"),
    ("NTT151/摇杆帽-单独",    r"D:\2026\NTT\NTT151\02- 模型源文件\摇杆帽-单独.bip",    r"D:\2026\NTT\NTT151\02- 模型源文件\KS"),
    ("XBOX/方案02",           r"D:\2026\XBOX风扇外观设计-方案\XBOX风扇外观设计-方案02.bip", r"D:\2026\XBOX风扇外观设计-方案\ks"),
]


def section(title):
    print("\n=== " + title + " ===", flush=True)


def analyze_sample(label, bip_str, ks_str):
    bip = Path(bip_str)
    ks = Path(ks_str)
    t0 = time.monotonic()
    names = core.scan_referenced_names(bip)
    issues = []
    index_cache = {}
    priority = list(dict.fromkeys([ks, bip.parent]))
    resolved = core.resolve_all_references(bip, priority, [bip.parent.parent],
                                           issues, None, index_cache)
    # 引用路径可移植性统计：绝对路径 vs 相对路径
    abs_refs = 0
    rel_refs = 0
    for name in names:
        ref = Path(name.replace("\\", os.sep).replace("/", os.sep))
        if ref.is_absolute() or (len(name) > 1 and name[1] == ":"):
            abs_refs += 1
        else:
            rel_refs += 1
    # 包内资源是否覆盖所有已解析引用
    entries = core._entries([bip, *resolved])
    resolved_names = {p.name.casefold() for p, _ in entries}
    covered = sum(1 for n in names if Path(n.replace("\\", os.sep)).name.casefold() in resolved_names)
    dt = time.monotonic() - t0
    return {
        "label": label,
        "bip_bytes": bip.stat().st_size,
        "candidates": len(names),
        "resolved": len(resolved),
        "issues": len(issues),
        "issue_detail": issues,
        "abs_refs": abs_refs,
        "rel_refs": rel_refs,
        "covered": covered,
        "entries": len(entries),
        "sec": round(dt, 2),
    }


def boundary_tests(tmp):
    results = {}
    # 1. 非 .bip 文件
    p = tmp / "not_bip.txt"
    p.write_text("hello", encoding="utf-8")
    try:
        core.collect_bip_files(p)
        results["non_bip_input"] = "FAIL(no error)"
    except ValueError:
        results["non_bip_input"] = "PASS"

    # 2. 损坏 BIP（虚假 .bip）
    bad = tmp / "corrupt.bip"
    bad.write_bytes(b"\x00\x01broken" * 100)
    try:
        names = core.scan_referenced_names(bad)
        results["corrupt_bip_scan"] = f"PASS(no crash, {len(names)} candidates)"
    except Exception as e:
        results["corrupt_bip_scan"] = f"FAIL({type(e).__name__}: {e})"

    # 3. 不存在输入
    try:
        core.collect_bip_files(tmp / "missing_dir")
        results["missing_input"] = "FAIL(no error)"
    except FileNotFoundError:
        results["missing_input"] = "PASS"

    # 4. 空目录
    empty = tmp / "empty"
    empty.mkdir()
    try:
        core.collect_bip_files(empty)
        results["empty_dir"] = "FAIL(no error)"
    except FileNotFoundError:
        results["empty_dir"] = "PASS"

    # 5. 同名不同内容资源冲突 -> _entries 应拒绝
    d1, d2 = tmp / "a", tmp / "b"
    d1.mkdir(); d2.mkdir()
    f1, f2 = d1 / "dup.png", d2 / "dup.png"
    f1.write_bytes(b"AAA"); f2.write_bytes(b"BBB")
    try:
        core._entries([f1, f2])
        results["dup_conflict"] = "FAIL(no error)"
    except ValueError:
        results["dup_conflict"] = "PASS"

    # 6. 同名相同内容资源 -> _entries 应去重
    f3 = d2 / "dup_same.png"
    f2b = d1 / "dup_same.png"
    f2b.write_bytes(b"SSS"); f3.write_bytes(b"SSS")
    try:
        e = core._entries([f2b, f3])
        results["dup_identical_dedup"] = "PASS" if len(e) == 1 else f"FAIL({len(e)})"
    except Exception as ex:
        results["dup_identical_dedup"] = f"FAIL({ex})"

    # 7. 真实 CLI 对损坏 BIP 的退出码（不应崩溃，返回 0 或 2）
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = core.main(["-i", str(bad), "-o", str(tmp / "out"), "--dry-run"])
    results["corrupt_bip_cli_dry_run"] = f"PASS(rc={rc})" if rc in (0, 1, 2) else f"FAIL(rc={rc})"

    return results


def main():
    section("1. 多样本真实 BIP 覆盖面扫描（只读，dry-run 等价）")
    stats = []
    for label, bip, ks in SAMPLES:
        if not Path(bip).is_file():
            print(f"{label:28s} SKIP(文件不存在)")
            continue
        try:
            r = analyze_sample(label, bip, ks)
            stats.append(r)
            print(f"{label:28s} 候选={r['candidates']:3d} 解析={r['resolved']:3d} "
                  f"待核对={r['issues']:2d} 包内覆盖={r['covered']:3d}/{r['candidates']:3d} "
                  f"绝对={r['abs_refs']:3d} 相对={r['rel_refs']:3d} "
                  f"条目={r['entries']:3d} {r['sec']}s", flush=True)
            for iss in r["issue_detail"]:
                print(f"    待核对: {iss['reference']} ({iss['reason']})", flush=True)
        except Exception as e:
            print(f"{label:28s} ERROR {type(e).__name__}: {e}", flush=True)
            stats.append({"label": label, "error": f"{type(e).__name__}: {e}"})

    section("2. 边界输入与异常鲁棒性")
    with tempfile.TemporaryDirectory(prefix="ksp25_boundary_") as t:
        b = boundary_tests(Path(t))
        for k, v in b.items():
            print(f"{k:28s} {v}", flush=True)

    section("3. 汇总")
    ok = [s for s in stats if "error" not in s]
    total_cand = sum(s["candidates"] for s in ok)
    total_cov = sum(s["covered"] for s in ok)
    total_iss = sum(s["issues"] for s in ok)
    total_abs = sum(s["abs_refs"] for s in ok)
    total_rel = sum(s["rel_refs"] for s in ok)
    print(f"样本数={len(ok)}/{len(SAMPLES)} 候选总数={total_cand} 包内覆盖={total_cov} "
          f"待核对={total_iss} 绝对引用={total_abs} 相对引用={total_rel}", flush=True)
    print(f"覆盖率={total_cov}/{total_cand} = {100*total_cov/max(total_cand,1):.2f}%", flush=True)

    report = {"samples": stats, "boundary": b,
              "summary": {"samples": len(ok), "candidates": total_cand,
                          "covered": total_cov, "issues": total_iss,
                          "abs_refs": total_abs, "rel_refs": total_rel}}
    out = Path(__file__).with_name("coverage_accept25.json")
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("报告写入 " + str(out), flush=True)


if __name__ == "__main__":
    main()
