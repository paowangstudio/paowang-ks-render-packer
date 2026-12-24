r"""炮王ks渲染一键打包器：BIP → KSP，自动收集候选资源。

作者：杨平  1187574340yangping@gmail.com
默认在 BIP 旁输出。扫描为启发式分析，最终材质须在 KeyShot 内验证。
退出码：0 完成/跳过，1 失败，2 已生成但资源待核对，130 取消。
"""

import argparse
import filecmp
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path, PureWindowsPath

VERSION = "2.5"
TEXTURE_EXTS = [
    b".png", b".jpg", b".jpeg", b".hdr", b".exr", b".psd",
    b".tif", b".tiff", b".hdz", b".bmp", b".tga",
]
TEXTURE_SUFFIXES = {extension.decode() for extension in TEXTURE_EXTS}
_BACK = re.compile(rb'[^\x00-\x1f\x7f"<>|?*]{1,32768}$')
_EXTENSION = re.compile(rb"\.(?:png|jpe?g|hdr|exr|psd|tiff?|hdz|bmp|tga)", re.I)


class _Cancelled(Exception):
    pass


def log(message=""):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}")


def _check_cancel(cancel):
    if cancel is not None and cancel():
        raise _Cancelled()


def _decode_with_enc(raw):
    for encoding in ("utf-8", "gbk"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            pass
    return "", "invalid"


def _candidate(data, end):
    lower_bound = max(0, end - 32768)
    boundary = data.rfind(b"\0\0", lower_bound, end)
    while boundary >= lower_bound:
        start = boundary + 2
        if start >= 4 and start < end:
            length = struct.unpack_from("<I", data, start - 4)[0]
            if length == end - start:
                raw = data[start:end]
                if _BACK.fullmatch(raw):
                    return raw
        boundary = data.rfind(b"\0\0", lower_bound, boundary + 1)
    if end < len(data) and data[end] not in b'\0\t\r\n"':
        return b""
    match = _BACK.search(data[lower_bound:end])
    return match.group() if match else b""


def scan_referenced_names(bip_path, cancel=None):
    found = {}
    previous = b""
    overlap = 32772
    with open(bip_path, "rb") as stream:
        while True:
            _check_cancel(cancel)
            block = stream.read(1 << 24)
            data = previous + block
            cutoff = len(data) - overlap if block else len(data)
            for match in _EXTENSION.finditer(data):
                _check_cancel(cancel)
                if match.end() > cutoff:
                    continue
                raw = _candidate(data, match.end())
                name, encoding = _decode_with_enc(raw)
                name = name.strip()
                if encoding != "invalid" and Path(name).suffix.lower() in TEXTURE_SUFFIXES:
                    if len(PureWindowsPath(name).stem) and name.casefold() not in found:
                        found[name.casefold()] = name
            if not block:
                break
            previous = data[-(overlap * 2):]
    return list(found.values())


def build_asset_index(roots, cancel=None):
    index = {}
    seen = set()
    for root in roots:
        _check_cancel(cancel)
        if not root.is_dir():
            continue
        def walk_error(error):
            raise error
        for directory, subdirs, filenames in os.walk(root, onerror=walk_error):
            _check_cancel(cancel)
            subdirs.sort(key=str.casefold)
            for filename in sorted(filenames, key=str.casefold):
                if Path(filename).suffix.lower() in TEXTURE_SUFFIXES:
                    path = (Path(directory) / filename).resolve()
                    key = str(path).casefold()
                    if key not in seen:
                        index.setdefault(filename.casefold(), []).append(path)
                        seen.add(key)
    return index


def _indexed_reference(name, index):
    reference = PureWindowsPath(name)
    matches = index.get(reference.name.casefold(), [])
    if not matches:
        return None
    if len(matches) == 1:
        return matches[0]
    wanted = [part.casefold() for part in reference.parts]
    ranked = []
    for path in matches:
        score = 0
        for actual, expected in zip(reversed(path.parts), reversed(wanted)):
            if actual.casefold() != expected:
                break
            score += 1
        ranked.append((score, path))
    best = max(score for score, path in ranked)
    winners = [path for score, path in ranked if score == best]
    if len(winners) == 1:
        return winners[0]
    if all(filecmp.cmp(winners[0], path, shallow=False) for path in winners[1:]):
        return winners[0]
    raise ValueError(f"同名资源无法唯一定位：{name} → " + "；".join(map(str, winners)))


def resolve_all_references(bip_path, priority_roots, fallback_roots=None,
                           issues=None, cancel=None, index_cache=None):
    issues = issues if issues is not None else []
    index_cache = index_cache if index_cache is not None else {}
    fallback_roots = fallback_roots or []
    resolved = {}

    def get_index(roots):
        key = tuple(str(root.resolve()).casefold() for root in roots)
        if key not in index_cache:
            index_cache[key] = build_asset_index(roots, cancel)
        return index_cache[key]

    for name in scan_referenced_names(bip_path, cancel):
        _check_cancel(cancel)
        reference = PureWindowsPath(name)
        normalized = name.replace("\\", os.sep).replace("/", os.sep)
        absolute = bool(reference.drive or reference.root)
        hit = None
        try:
            for root in priority_roots:
                candidates = [] if absolute else [root / normalized]
                candidates.append(root / reference.name)
                for candidate in candidates:
                    if candidate.is_file():
                        hit = candidate.resolve()
                        break
                if hit is None:
                    hit = _indexed_reference(name, get_index([root]))
                if hit is not None:
                    break
            if hit is None and absolute and Path(normalized).is_file():
                hit = Path(normalized).resolve()
            if hit is None:
                hit = _indexed_reference(name, get_index(fallback_roots))
        except (OSError, ValueError) as error:
            issues.append({"scene": str(bip_path), "reference": name, "reason": str(error)})
            continue
        if hit is None:
            issues.append({"scene": str(bip_path), "reference": name, "reason": "未找到候选资源"})
        else:
            if not any(hit.is_relative_to(root.resolve()) for root in priority_roots):
                log(f"    外部资源：{hit}")
            resolved[str(hit).casefold()] = hit
    return sorted(resolved.values(), key=lambda path: str(path).casefold())


def collect_bip_files(source):
    if source.is_file():
        if source.suffix.lower() != ".bip":
            raise ValueError(f"输入文件不是 .bip：{source}")
        return [source]
    if not source.is_dir():
        raise FileNotFoundError(f"输入路径不存在：{source}")
    scenes = sorted(path for path in source.rglob("*")
                    if path.is_file() and path.suffix.lower() == ".bip")
    if not scenes:
        raise FileNotFoundError(f"在 {source} 中未找到 .bip 文件")
    return scenes


def _entries(paths, cancel=None):
    entries = []
    sources = set()
    names = {}
    for path in paths:
        _check_cancel(cancel)
        path = path.resolve()
        key = str(path).casefold()
        if key in sources:
            continue
        sources.add(key)
        name = path.name.casefold()
        if name in names:
            if filecmp.cmp(names[name], path, shallow=False):
                continue
            raise ValueError(f"包内同名文件内容不同，不能安全改名：{names[name]}；{path}。"
                             "请在 KeyShot 中重命名资源并更新引用，或分别打包场景。")
        names[name] = path
        entries.append((path, path.name))
    return entries


def _official_attr(source):
    return (0o100666 if os.access(source, os.W_OK) else 0o100444) << 16


def _write(ksp_path, entries, dry_run, compression, progress=None, cancel=None,
           overwrite=True):
    temporary = None
    try:
        _check_cancel(cancel)
        if dry_run:
            log(f"  [预演] {ksp_path}（{len(entries)} 个文件），不写入")
            for source, archive_name in entries:
                log(f"    {archive_name} ← {source}")
            return True
        ksp_path.parent.mkdir(parents=True, exist_ok=True)
        total = sum(source.stat().st_size for source, name in entries)
        required = total + total // 100 + len(entries) * 1024 + (1 << 20)
        if shutil.disk_usage(ksp_path.parent).free < required:
            raise OSError(f"磁盘空间不足：需要约 {required / 1024**3:.2f} GB")
        with tempfile.NamedTemporaryFile(prefix=ksp_path.name + ".", suffix=".tmp",
                                         dir=ksp_path.parent, delete=False) as handle:
            temporary = Path(handle.name)
        completed = 0
        last_progress = 0.0
        with zipfile.ZipFile(temporary, "w", compression=compression) as archive:
            archive._seekable = False
            for source, archive_name in entries:
                _check_cancel(cancel)
                before = source.stat()
                stamp = time.localtime(before.st_mtime)[:6]
                if not 1980 <= stamp[0] <= 2107:
                    stamp = (1980, 1, 1, 0, 0, 0)
                info = zipfile.ZipInfo(archive_name, date_time=stamp)
                info.compress_type = compression
                info.create_version = 30
                info.create_system = 3
                info.external_attr = _official_attr(source)
                info.file_size = before.st_size
                with source.open("rb") as reader, archive.open(info, "w") as writer:
                    while True:
                        _check_cancel(cancel)
                        block = reader.read(1024 * 1024)
                        if not block:
                            break
                        writer.write(block)
                        completed += len(block)
                        now = time.monotonic()
                        if progress is not None and now - last_progress >= 0.15:
                            progress(f"写入 {ksp_path.name}", completed, max(total, 1))
                            last_progress = now
                after = source.stat()
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    raise OSError(f"打包期间源文件发生变化：{source}")
        _check_cancel(cancel)
        checked = 0
        with zipfile.ZipFile(temporary) as archive:
            for member in archive.infolist():
                with archive.open(member) as reader:
                    while True:
                        _check_cancel(cancel)
                        block = reader.read(1024 * 1024)
                        if not block:
                            break
                        checked += len(block)
                        now = time.monotonic()
                        if progress is not None and now - last_progress >= 0.15:
                            progress(f"校验 {ksp_path.name}", checked, max(total, 1))
                            last_progress = now
        _check_cancel(cancel)
        if overwrite:
            os.replace(temporary, ksp_path)
        else:
            if os.name == "nt":
                os.rename(temporary, ksp_path)
            else:
                os.link(temporary, ksp_path)
        log(f"  已生成：{ksp_path}（{len(entries)} 个文件，"
            f"{ksp_path.stat().st_size / 1024 / 1024:.1f} MiB，CRC 通过）")
        return True
    except _Cancelled:
        log("  已取消当前包，保留已有输出")
        return False
    except Exception as error:
        log(f"  打包失败：{error}")
        return False
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError as error:
                log(f"  临时文件未能清理：{temporary}：{error}")


def _save_report(package, report):
    destination = package.with_name(package.name + ".report.json")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                         dir=destination.parent, suffix=".tmp",
                                         delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(report, handle, ensure_ascii=False, indent=2)
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _run(args, progress, cancel):
    source = Path(args.input).expanduser().resolve()
    output = Path(args.output).expanduser().resolve() if args.output else None
    assets = [Path(path).expanduser().resolve() for path in args.assets]
    for root in assets:
        if not root.is_dir():
            raise ValueError(f"资源目录不存在：{root}")
    if args.include_all and not assets:
        raise ValueError("--include-all 需要用 -a 指定资源目录")
    scenes = collect_bip_files(source)
    compression = zipfile.ZIP_STORED if args.no_compress else zipfile.ZIP_DEFLATED
    log(f"炮王ks渲染一键打包器 v{VERSION}，发现 {len(scenes)} 个场景")
    log(f"输出：{output or '各 BIP 文件旁'}；模式：{args.mode}")
    index_cache = {}
    all_assets = []
    if args.include_all:
        all_assets = [path for paths in build_asset_index(assets, cancel).values() for path in paths]
    jobs = []
    if args.mode == "group":
        group_dir = output or (source if source.is_dir() else source.parent)
        jobs.append((group_dir / f"{group_dir.name or 'combined'}.ksp", scenes))
    else:
        for scene in scenes:
            if output is None:
                package = scene.with_suffix(".ksp")
            elif source.is_dir():
                package = (output / scene.relative_to(source)).with_suffix(".ksp")
            else:
                package = output / scene.with_suffix(".ksp").name
            jobs.append((package, [scene]))
    succeeded = skipped = failed = warned = 0
    for package, members in jobs:
        _check_cancel(cancel)
        if package.exists() and not args.overwrite:
            log(f"跳过（已存在，未勾选覆盖）：{package}")
            skipped += 1
            continue
        try:
            paths = []
            issues = []
            for scene in members:
                _check_cancel(cancel)
                if progress is not None:
                    progress(f"分析 {scene.name}", 0, 0)
                priority = list(dict.fromkeys(assets + [scene.parent]))
                if args.include_all:
                    references = all_assets
                elif args.no_scan:
                    references = []
                else:
                    references = resolve_all_references(scene, priority, [scene.parent.parent],
                                                        issues, cancel, index_cache)
                paths.extend([scene, *references])
                if args.include_source_dir:
                    paths.extend(path for path in scene.parent.iterdir()
                                 if path.is_file() and path.suffix.lower() in TEXTURE_SUFFIXES)
            for issue in issues:
                log(f"  待核对：{issue['reference']}（{issue['reason']}）")
            if issues and args.strict:
                raise ValueError(f"严格模式：{len(issues)} 个候选引用未解决，未生成或覆盖 KSP")
            entries = _entries(paths, cancel)
            log(f"{'预览' if args.dry_run else '打包'} {package.name}：{len(entries)} 个文件")
            if not _write(package, entries, args.dry_run, compression, progress, cancel,
                          overwrite=args.overwrite):
                _check_cancel(cancel)
                failed += 1
                continue
            succeeded += 1
            if issues:
                warned += 1
            if not args.dry_run:
                report = {
                    "version": VERSION, "created_at": datetime.now().isoformat(),
                    "package": str(package), "crc_verified": True,
                    "keyshot_verified": False, "scan_enabled": not (args.no_scan or args.include_all),
                    "issues": issues,
                    "entries": [{"source": str(path), "member": name,
                                 "bytes": path.stat().st_size} for path, name in entries],
                }
                try:
                    _save_report(package, report)
                except OSError as error:
                    warned += not bool(issues)
                    log(f"  包已生成，但验收清单保存失败：{error}")
        except _Cancelled:
            raise
        except Exception as error:
            log(f"  失败 {package.name}：{error}")
            failed += 1
    log(f"{'预览结束' if args.dry_run else '任务结束'}：完成 {succeeded}，跳过 {skipped}，"
        f"失败 {failed}，资源/清单待核对 {warned}")
    if failed:
        return 1
    return 2 if warned else 0


def main(argv=None, progress=None, cancel=None):
    parser = argparse.ArgumentParser(description="BIP 打包为 KSP，默认输出在原文件旁")
    parser.add_argument("-i", "--input", required=True, help="BIP 文件或目录")
    parser.add_argument("-o", "--output", help="输出目录；留空放在原 BIP 旁")
    parser.add_argument("-a", "--assets", nargs="*", default=[], help="资源搜索目录，可多个")
    parser.add_argument("--mode", choices=["each", "group"], default="each")
    parser.add_argument("--include-all", action="store_true", help="收集资源目录内所有贴图")
    parser.add_argument("--include-source-dir", action="store_true", help="加入 BIP 同级贴图")
    parser.add_argument("--no-scan", action="store_true", help="关闭候选资源扫描")
    parser.add_argument("--overwrite", action="store_true", help="覆盖已有包，默认跳过")
    parser.add_argument("--dry-run", action="store_true", help="预览，不创建输出或清单")
    parser.add_argument("--no-compress", action="store_true", help="不压缩")
    parser.add_argument("--strict", action="store_true", help="有未解决候选引用时不生成包")
    parser.add_argument("--version", action="version", version=f"%(prog)s v{VERSION}")
    args = parser.parse_args(argv)
    try:
        return _run(args, progress, cancel)
    except _Cancelled:
        log("任务已取消；此前完成的包保留，当前未完成的包已丢弃")
        return 130
    except Exception as error:
        log(f"错误：{error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
