# -*- coding: utf-8 -*-
"""炮王 KS 渲染一键打包器 v3.0 —— 核心调度、校验与报告模块。

设计原则：
1. 仅使用 KeyShot 官方桌面脚本接口（lux.savePackage）生成 KSP。
2. 先写唯一临时 KSP，完整校验通过后才原子替换正式文件；任何异常保护旧包。
3. 不隐藏警告、不做假成功；资源歧义/缺失单独列出。
4. 不修改、不删除任何原始 BIP、贴图、HDR、PSD 等资源。
"""
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
from pathlib import Path

APP_NAME = '炮王 KS 渲染一键打包器'
VERSION = '3.0.0'
HOME = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'PaowangKSP3'
HOME.mkdir(parents=True, exist_ok=True)
RECORD = HOME / 'last.json'
SUPPORTED_EXTS = {
    '.png', '.jpg', '.jpeg', '.psd', '.hdr', '.exr', '.hdz', '.tif',
    '.tiff', '.bmp', '.tga', '.dds', '.webp', '.ico', '.pic', '.hdr',
    '.mp4', '.mov', '.avi', '.pdf', '.svg', '.ies', '.lua', '.json',
}
MIN_FREE_BYTES = 2 * 1024 ** 3          # 至少预留 2GB 磁盘空间
FREE_WARN_BYTES = 512 * 1024 ** 2       # 运行中低于 512MB 立即中止


def asset_path(name):
    """兼容源码运行与 PyInstaller 单文件打包后的资源定位。"""
    if getattr(sys, 'frozen', False):
        return Path(getattr(sys, '_MEIPASS', Path(sys.executable).parent)) / name
    return Path(__file__).resolve().parent / name

# 多路径同名 KeyShot 自动编号后缀，例如 黑猫.psd -> 黑猫_1.psd
DEDUP_SUFFIX = re.compile(r'^(?P<stem>.+)_(?P<num>\d+)$')


# ----------------------------- 基础工具 -----------------------------

def atomic_write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name('.' + uuid.uuid4().hex + '.tmp')
    try:
        temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str), encoding='utf8')
        os.replace(temp, path)
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf8'))


def stamp(path):
    st = Path(path).stat()
    return [st.st_size, st.st_mtime_ns]


def sha256_file(path, stop=None, chunk=1024 * 1024):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            if stop is not None and stop.is_set():
                raise InterruptedError('已取消')
            data = f.read(chunk)
            if not data:
                break
            h.update(data)
    return h.hexdigest()


def disk_free(path):
    """返回目标所在盘剩余字节数。"""
    p = str(Path(path))
    if not Path(p).exists():
        p = str(Path(p).parent)
        while p and not Path(p).exists():
            parent = str(Path(p).parent)
            if parent == p:
                break
            p = parent
    free = ctypes.c_ulonglong(0)
    total = ctypes.c_ulonglong(0)
    ok = ctypes.windll.kernel32.GetDiskFreeSpaceExW(
        ctypes.c_wchar_p(p), ctypes.byref(free), ctypes.byref(total), None)
    return free.value if ok else None


def decode_zip_name(info):
    name = info.filename
    if not (info.flag_bits & 0x800):
        try:
            name = name.encode('cp437').decode('utf8')
        except UnicodeError:
            try:
                name = name.encode('cp437').decode('gbk')
            except UnicodeError:
                pass
    return name


def norm_ref(ref):
    """规范化 KeyShot 返回的资源路径。"""
    s = str(ref).replace('/', '\\')
    s = os.path.normpath(s)
    return s


def ref_key(ref):
    return norm_ref(ref).casefold()


def detect_keyshot():
    """自动检测本机安装的 KeyShot 桌面版，返回 [{name, path, version}]。"""
    candidates = []
    roots = [
        Path(os.environ.get('LOCALAPPDATA', '')) / 'KeyShot Studio',
        Path(os.environ.get('LOCALAPPDATA', '')) / 'KeyShot12',
        Path(os.environ.get('PROGRAMFILES', '')) / 'KeyShot Studio',
        Path(os.environ.get('PROGRAMFILES(X86)', '')) / 'KeyShot Studio',
        Path('D:/Program Files/KeyShot Studio'),
    ]
    for root in roots:
        exe = root / 'bin' / 'keyshot.exe'
        if exe.is_file():
            candidates.append(exe)
    # 扫描 Program Files 下所有 KeyShot* 目录
    for base in [Path(os.environ.get('PROGRAMFILES', '')), Path('D:/Program Files')]:
        if base.is_dir():
            for d in base.glob('KeyShot*'):
                exe = d / 'bin' / 'keyshot.exe'
                if exe.is_file():
                    candidates.append(exe)
    # 去重
    seen = set()
    result = []
    for exe in candidates:
        key = str(exe).casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append({'path': str(exe), 'name': guess_version(exe), 'version': guess_version(exe)})
    # 优先 KeyShot Studio（2024.3 已实测可用）
    result.sort(key=lambda x: (0 if 'Studio' in x['path'] else 1, x['path']))
    return result


def guess_version(exe):
    p = str(exe)
    low = p.casefold()
    if 'keyshot12' in low or 'keyshot 12' in low:
        return 'KeyShot 2023 (12)'
    if 'studio' in low:
        return 'KeyShot Studio 2024.3'
    m = re.search(r'keyshot[ _]?(20\d\d)', low)
    if m:
        return 'KeyShot ' + m.group(1)
    return 'KeyShot 桌面版'


# ----------------------------- 包校验 -----------------------------

def verify_package(temp_path, source, data, extra_dirs=None, stop=None):
    """对临时 KSP 做完整校验，返回报告字典。

    报告字段：
      errors   —— 致命错误（列表），非空则禁止提交
      warnings —— 待核对项（列表），非空则标记“待核对”，保护已有旧包
      notes    —— 已确认的说明信息（如多路径同名但内容一致）
    """
    report = {
        'source': str(source),
        'temp': str(temp_path),
        'errors': [],
        'warnings': [],
        'notes': [],
        'members': [],
        'resources': [],
        'missing': [],
        'dup_paths': [],
    }
    temp_path = Path(temp_path)
    source = Path(source)

    if not data.get('saved'):
        report['errors'].append('KeyShot 未完成保存：' + str(data.get('error', '未知原因')))
        return report
    scene = data.get('scene') or {}
    if not scene and ('objects' in data or 'file' in data):
        scene = {'objects': data.get('objects'), 'file': data.get('file')}
    if scene:
        if scene.get('file'):
            if not same_file(scene['file'], source):
                report['errors'].append('KeyShot 加载的场景与输入文件不一致')
        else:
            report['notes'].append('缺少场景路径元数据，场景一致性由 KeyShot 脚本端保证')
        if int(scene.get('objects', 0) or 0) <= 0:
            report['errors'].append('场景对象数量为 0')
    else:
        report['notes'].append('缺少场景元数据，场景一致性由 KeyShot 脚本端保证')

    if not temp_path.is_file() or temp_path.stat().st_size <= 0:
        report['errors'].append('临时 KSP 不存在或为空')
        return report

    # 1. 完整读取 + CRC 校验 + 包内清单
    try:
        with zipfile.ZipFile(temp_path, 'r') as archive:
            entries = archive.infolist()
            if not entries:
                report['errors'].append('KSP 包内无任何成员')
                return report
            bip_entries = []
            seen_names = set()
            for entry in entries:
                if stop and stop.is_set():
                    raise InterruptedError('已取消')
                name = decode_zip_name(entry)
                key = name.casefold()
                if key in seen_names:
                    report['errors'].append('包内存在重复成员名：' + name)
                seen_names.add(key)
                h = hashlib.sha256()
                with archive.open(entry) as stream:
                    while True:
                        chunk = stream.read(1024 * 1024)
                        if not chunk:
                            break
                        h.update(chunk)
                if entry.filename.lower().endswith('.bip'):
                    bip_entries.append((name, entry.file_size))
                report['members'].append({
                    'name': name,
                    'size': entry.file_size,
                    'crc': '%08X' % entry.CRC,
                    'sha256': h.hexdigest(),
                })
    except zipfile.BadZipFile as exc:
        report['errors'].append('KSP 文件结构损坏：' + str(exc))
        return report
    except InterruptedError:
        raise
    except Exception as exc:
        report['errors'].append('CRC 校验失败：' + str(exc))
        return report

    if len(bip_entries) != 1:
        report['errors'].append('包内 BIP 场景数量异常：%d' % len(bip_entries))
    else:
        bip_name, bip_size = bip_entries[0]
        if Path(bip_name).name.casefold() != source.name.casefold():
            report['errors'].append('包内场景名与输入不符：' + bip_name)
        if bip_size <= 0:
            report['errors'].append('包内场景为空')
        else:
            report['notes'].append('包内场景 %s（%d 字节）' % (bip_name, bip_size))

    member_map = {}
    for m in report['members']:
        member_map.setdefault(Path(m['name']).name.casefold(), []).append(m)

    # 2. 核对 KeyShot 官方接口返回的外部资源引用
    refs = data.get('external_files') or data.get('resources')
    if data.get('resource_error') or refs is None:
        report['warnings'].append('无法获取 KeyShot 外部资源列表，需人工核对包内资源')
        refs = []
    report['reference_count'] = len(refs)

    by_basename = {}
    for ref in refs:
        if not isinstance(ref, str) or not ref.strip():
            report['warnings'].append('KeyShot 返回了空资源引用')
            continue
        rk = ref_key(ref)
        base = Path(norm_ref(ref)).name
        by_basename.setdefault(base.casefold(), set()).add(rk)

    # 3. 多路径同名资源核对（真实路径 + 内容哈希）
    dup_groups = {}
    disk_hashes = {}
    for base_cf, paths in by_basename.items():
        if len(paths) <= 1:
            continue
        display = next(iter(paths))
        name = Path(display).name
        hashes = {}
        for p in sorted(paths):
            fp = Path(p)
            if fp.is_file():
                try:
                    h = sha256_file(fp, stop)
                    hashes[p] = (fp.stat().st_size, h)
                except OSError:
                    hashes[p] = None
            else:
                hashes[p] = None
        disk_hashes[base_cf] = hashes
        distinct = {v[1] for v in hashes.values() if v}
        missing_cnt = sum(1 for v in hashes.values() if v is None)
        entry = {
            'name': name,
            'paths': sorted(paths),
            'distinct_contents': len(distinct),
            'missing': missing_cnt,
        }
        report['dup_paths'].append(entry)
        if missing_cnt:
            report['warnings'].append('多路径同名 %s 有 %d 个源路径已丢失' % (name, missing_cnt))
        if len(distinct) > 1:
            report['warnings'].append('多路径同名 %s 包含 %d 份不同内容，请核对引用关系' % (name, len(distinct)))
        else:
            report['notes'].append('多路径同名 %s：%d 个路径内容一致' % (name, len(paths)))
        # 包内应有足够副本承载不同内容
        if len(distinct) > 1 and len(member_map.get(base_cf, [])) < len(distinct):
            report['warnings'].append('多路径同名 %s 包内副本少于内容版本数' % name)

    # 4. 逐条核对资源引用与包内成员的对应关系
    matched_members = set()
    for ref in refs:
        if not isinstance(ref, str) or not ref.strip():
            continue
        nr = norm_ref(ref)
        base = Path(nr).name
        base_cf = base.casefold()
        exists = Path(nr).is_file()
        item = {'ref': nr, 'name': base, 'exists': exists, 'member': None, 'status': ''}
        if not exists:
            report['missing'].append(nr)
            alt = find_in_extra_dirs(base, extra_dirs or [])
            if alt:
                item['extra'] = alt
                report['warnings'].append('资源源路径已丢失：%s（补充目录找到 %s）' % (nr, alt))
            else:
                report['warnings'].append('资源源路径已丢失：%s' % nr)
        # 在包内查找对应成员：精确文件名，或 KeyShot 自动编号后缀 stem_N.ext
        found = None
        candidates = member_map.get(base_cf, [])
        if candidates:
            found = candidates[0]
        else:
            stem = Path(base).stem
            ext = Path(base).suffix
            pattern = re.compile(r'^' + re.escape(stem.casefold()) + r'_\d+' + re.escape(ext.casefold()) + r'$')
            for key, members in member_map.items():
                if pattern.match(key):
                    found = members[0]
                    break
        if found is None:
            report['warnings'].append('包内未找到引用对应资源：%s' % nr)
            item['status'] = '包内缺失'
        else:
            item['member'] = found['name']
            matched_members.add(found['name'].casefold())
            item['status'] = 'ok'
            # 核对包内成员与磁盘源文件内容一致（针对单一路径引用）
            if exists and base_cf in disk_hashes:
                # 多路径同名时内容比对已在 dup_groups 中完成，这里仅做大小核对
                if found['size'] != Path(nr).stat().st_size:
                    report['warnings'].append('包内资源与磁盘大小不符：%s' % found['name'])
            elif exists:
                try:
                    if found['size'] != Path(nr).stat().st_size or found['sha256'] != sha256_file(nr, stop):
                        report['warnings'].append('包内资源与磁盘内容不一致：%s' % found['name'])
                except OSError:
                    pass
        report['resources'].append(item)

    # 5. 包内未被任何外部引用覆盖的资源成员（除 BIP 外）给出说明
    # KeyShot 对多路径同名资源会自动生成 _1/_2 副本，属正常现象
    dup_stems = {Path(d['name']).stem.casefold() for d in report['dup_paths']}
    bip_names = {b[0].casefold() for b in bip_entries}
    extra_members = [m['name'] for m in report['members']
                     if m['name'].casefold() not in matched_members and m['name'].casefold() not in bip_names]
    dup_copies, unlisted = [], []
    for name in extra_members:
        p = Path(name)
        m = DEDUP_SUFFIX.match(p.stem)
        if m and m.group('stem').casefold() in dup_stems:
            dup_copies.append(name)
        else:
            unlisted.append(name)
    if dup_copies:
        report['notes'].append('多路径同名资源自动副本 %d 个：%s' % (
            len(dup_copies), ', '.join(dup_copies[:8])))
    if unlisted:
        report['notes'].append('包内另有 %d 个资源成员未在外部引用清单中：%s' % (
            len(unlisted), ', '.join(unlisted[:8])))

    report['scene_objects'] = scene.get('objects')
    report['members_count'] = len(report['members'])
    report['crc'] = '通过' if not report['errors'] else '失败'
    return report


def same_file(a, b):
    try:
        return os.path.samefile(str(a), str(b))
    except OSError:
        return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def find_in_extra_dirs(filename, extra_dirs):
    target = filename.casefold()
    for d in extra_dirs:
        root = Path(d)
        if not root.is_dir():
            continue
        for p in root.rglob('*'):
            if p.is_file() and p.name.casefold() == target:
                return str(p)
    return None


# ----------------------------- 批处理调度 -----------------------------

def prepare_rows(files, folder, replace_mode, resume_history, emit):
    """根据输入与同名策略生成任务行。"""
    rows = []
    taken = set()
    for item in files:
        src = Path(item).resolve()
        if src.suffix.lower() != '.bip':
            emit('log', '跳过非 BIP 文件：%s' % src.name)
            continue
        if not src.is_file():
            emit('log', '文件不存在：%s' % src)
            continue
        old = (resume_history or {}).get(str(src))
        if old and old.get('state') == '通过':
            try:
                if stamp(src) == old.get('source_stamp') and stamp(old['path']) == old.get('stamp'):
                    emit('log', '已通过，跳过：%s' % src.name)
                    emit('item', str(src), '已通过')
                    continue
            except OSError:
                pass
        base_dir = Path(folder) if folder else src.parent
        dest = base_dir / (src.stem + '.ksp')
        dest.parent.mkdir(parents=True, exist_ok=True)
        stem = dest.stem
        number = 1
        while dest in taken or dest.exists():
            if replace_mode == 'overwrite' and dest not in taken:
                break
            if replace_mode == 'skip' and dest not in taken and dest.exists():
                emit('log', '同名已存在，跳过：%s' % dest.name)
                emit('item', str(src), '已跳过')
                dest = None
                break
            number += 1
            dest = dest.with_name('%s-%d.ksp' % (stem, number))
        if dest is None:
            continue
        taken.add(dest)
        temp = dest.with_name('.ks-' + uuid.uuid4().hex + '.ksp')
        rows.append({
            'source': str(src),
            'dest': str(dest),
            'temp': str(temp),
            'source_stamp': stamp(src),
        })
    return rows


def terminate_process(proc):
    """仅终止本次启动的 KeyShot 子进程树，不影响用户已打开的 KeyShot 窗口。"""
    if proc.poll() is not None:
        return
    try:
        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def run_batch(files, folder, exe, replace_mode='auto', extra_dirs=None,
              resume=None, stop=None, emit=None, timeout_per_file=None):
    """执行批次打包。emit(kind, *args) 用于向界面推送事件。"""
    emit = emit or (lambda *a: None)
    stop = stop or threading.Event()
    extra_dirs = extra_dirs or []
    job = Path(tempfile.mkdtemp(prefix='job-', dir=HOME))
    history = dict((resume or {}).get('history', {}))
    settings = dict(files=files, folder=folder, exe=exe, replace=replace_mode,
                    extra_dirs=extra_dirs, history=history)

    def checkpoint():
        atomic_write(RECORD, settings)

    rows = []
    proc = None
    try:
        rows = prepare_rows(files, folder, replace_mode, history, emit)
        if not rows:
            emit('log', '没有需要打包的任务（已全部通过或跳过）')
            emit('done', {})
            return
        checkpoint()
        # 磁盘空间预检
        need = max(MIN_FREE_BYTES, max(r['source_stamp'][0] for r in rows) * 2)
        for d in {Path(r['dest']).parent for r in rows}:
            free = disk_free(d)
            if free is not None and free < need:
                raise RuntimeError('磁盘剩余空间不足：%s（可用 %.1f GB，建议至少 %.1f GB）' % (
                    d, free / 1024 ** 3, need / 1024 ** 3))
        # 总超时：按文件大小动态估算，单个文件至少 10 分钟
        if timeout_per_file is None:
            timeout_per_file = max(600, min(3600, int(max(r['source_stamp'][0] for r in rows) / (1024 * 1024) * 3)))
        script = job / 'run.py'
        script.write_text(
            'from pathlib import Path\njob=Path(' + repr(str(job)) + ')\n' +
            asset_path('native3.py').read_text(encoding='utf8'),
            encoding='utf8')
        atomic_write(job / 'tasks.json', [
            {'source': r['source'], 'target': r['temp'], 'index': i} for i, r in enumerate(rows)])
        emit('log', '已启动 KeyShot 官方接口，开始原生打包（%d 个文件）' % len(rows))
        emit('total', len(rows))
        proc = subprocess.Popen([exe, '-script', str(script)], cwd=str(job))
        emit('log', '打包在后台独立进程进行，不影响您已打开的 KeyShot 工作场景。')

        passed = warned = failed = skipped = 0
        start_all = time.monotonic()
        last_stage = None
        report_dir = HOME / ('验收报告-' + time.strftime('%Y%m%d-%H%M%S'))
        report_dir.mkdir(parents=True, exist_ok=True)

        for idx, row in enumerate(rows):
            if stop.is_set():
                (job / 'stop').touch()
                break
            src = Path(row['source'])
            dest = Path(row['dest'])
            temp = Path(row['temp'])
            resp = job / ('%d.json' % idx)
            t0 = time.monotonic()
            item_timeout = timeout_per_file
            # 等待 KeyShot 完成该任务
            while not resp.exists():
                if stop.is_set():
                    (job / 'stop').touch()
                    break
                if proc.poll() is not None or (job / 'done.json').exists():
                    if resp.exists():
                        break
                    if stop.is_set():
                        break
                    fatal = job / 'fatal.json'
                    msg = read_json(fatal) if fatal.exists() else 'KeyShot 提前退出，可续打或重试'
                    raise RuntimeError(str(msg))
                if time.monotonic() - t0 > item_timeout:
                    emit('log', '%s 超时（%d 秒），终止本次 KeyShot 进程并保护原文件' % (src.name, item_timeout))
                    terminate_process(proc)
                    raise TimeoutError('打包超时，可续打或重试')
                prog = job / 'progress.json'
                if prog.exists():
                    try:
                        stage = read_json(prog)
                    except Exception:
                        stage = None
                    if isinstance(stage, dict) and stage.get('index') == idx:
                        text = '%d/%d  %s · %s' % (idx + 1, len(rows), stage.get('name', src.name), stage.get('stage', ''))
                        if text != last_stage:
                            last_stage = text
                            emit('log', text)
                    elif isinstance(stage, dict) and stage.get('index', -1) >= 0:
                        pass
                # 运行中磁盘空间保护
                if temp.exists():
                    free = disk_free(temp)
                    if free is not None and free < FREE_WARN_BYTES:
                        emit('log', '磁盘空间不足，安全中止')
                        terminate_process(proc)
                        raise RuntimeError('磁盘剩余空间不足，已中止并清理临时文件')
                time.sleep(0.4)
            if stop.is_set() and not resp.exists():
                break
            data = read_json(resp)
            item = {'source': str(src), 'dest': str(dest), 'source_stamp': row['source_stamp'],
                    'state': '失败', 'seconds': round(time.monotonic() - t0, 1)}
            history[str(src)] = item
            try:
                if data.get('error'):
                    raise RuntimeError(str(data['error']).strip().splitlines()[-1])
                emit('log', '%d/%d  校验 %s' % (idx + 1, len(rows), src.name))
                report = verify_package(temp, src, data, extra_dirs, stop)
                item['report'] = report
                if report['errors']:
                    raise ValueError('；'.join(report['errors']))
                if stamp(src) != row['source_stamp']:
                    raise ValueError('打包期间源文件已变化，已保护旧包')
                if stop.is_set():
                    raise InterruptedError('已取消')
                warnings = report['warnings']
                dest_existed = dest.exists()
                if warnings and dest_existed and replace_mode != 'auto':
                    # 有警告且要覆盖已有正常包时，保护旧包
                    raise ValueError('资源待核对，已保护原有 KSP')
                if dest.exists() and replace_mode == 'overwrite':
                    os.replace(temp, dest)
                elif not dest.exists():
                    os.rename(temp, dest)
                else:
                    # auto 模式且有警告但目标已存在：另存编号，保护旧包
                    n = 2
                    while dest.exists():
                        dest = dest.with_name('%s-%d.ksp' % (Path(row['dest']).stem, n))
                        n += 1
                    os.rename(temp, dest)
                    item['dest'] = str(dest)
                item['state'] = '待核对' if warnings else '通过'
                item['stamp'] = stamp(dest)
                item['size'] = dest.stat().st_size
                if warnings:
                    warned += 1
                else:
                    passed += 1
                emit('log', '%s · %d 个成员 · %s · %.1f 秒' % (
                    item['state'], report['members_count'], dest.name, item['seconds']))
                for w in warnings:
                    emit('log', '  [待核对] ' + w)
                for n in report['notes']:
                    if '多路径同名' in n:
                        emit('log', '  [已核对] ' + n)
            except Exception as error:
                failed += 1
                item['error'] = str(error)
                if 'report' not in item:
                    item['report'] = {'errors': [str(error)], 'warnings': [], 'notes': [], 'members': []}
                emit('log', '失败 · %s · %s' % (src.name, error))
            finally:
                try:
                    temp.unlink(missing_ok=True)
                except OSError as error:
                    emit('log', '临时文件清理失败：%s' % error)
                atomic_write(report_dir / ('%03d-%s.json' % (idx + 1, safe_name(src.stem))), item)
                checkpoint()
                emit('item', str(src), item['state'])
                emit('progress', idx + 1, len(rows))
            if stop.is_set():
                (job / 'stop').touch()
                break
        if proc.poll() is None:
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                terminate_process(proc)
        elapsed = round(time.monotonic() - start_all, 1)
        summary = {
            'passed': passed, 'warned': warned, 'failed': failed, 'skipped': skipped,
            'elapsed': elapsed, 'report_dir': str(report_dir), 'job': str(job),
            'stopped': stop.is_set(),
        }
        atomic_write(report_dir / '验收汇总.json', summary)
        write_text_report(report_dir, summary, history)
        emit('log', '验收通过 %d    待核对 %d    失败 %d    耗时 %.1f 秒' % (
            passed, warned, failed, elapsed))
        emit('log', '验收报告：%s' % report_dir)
        emit('done', summary)
        return summary
    except Exception as error:
        emit('log', '任务异常：%s' % error)
        emit('done', {'error': str(error), 'report_dir': str(HOME)})
        return {'error': str(error)}
    finally:
        # 先结束本次启动的 KeyShot 子进程（不影响用户已打开的工作场景），
        # 再清理所有未提交的临时 KSP，覆盖停止/异常/超时等场景
        if proc is not None and proc.poll() is None:
            terminate_process(proc)
        for row in rows:
            try:
                Path(row['temp']).unlink(missing_ok=True)
            except OSError as error:
                emit('log', '临时 KSP 清理失败：%s · %s' % (Path(row['temp']).name, error))


def safe_name(s):
    return re.sub(r'[\\/:*?"<>|\s]+', '_', str(s))[:80]


def write_text_report(report_dir, summary, history):
    lines = [
        APP_NAME + ' v' + VERSION + ' 验收报告',
        '生成时间：' + time.strftime('%Y-%m-%d %H:%M:%S'),
        '结果：验收通过 %d，待核对 %d，失败 %d，耗时 %.1f 秒' % (
            summary['passed'], summary['warned'], summary['failed'], summary['elapsed']),
        '',
        '说明：CRC 通过仅表示 KSP 文件结构完整，待核对项需人工在 KeyShot 中确认。',
        '',
    ]
    for src, item in history.items():
        lines.append('【%s】%s' % (item.get('state', '未知'), Path(src).name))
        lines.append('  源文件：' + src)
        lines.append('  输出：' + str(item.get('dest', '')))
        if item.get('error'):
            lines.append('  错误：' + str(item['error']))
        rep = item.get('report') or {}
        for w in rep.get('warnings', []):
            lines.append('  待核对：' + w)
        for n in rep.get('notes', []):
            lines.append('  说明：' + n)
        lines.append('')
    (Path(report_dir) / '验收报告.txt').write_text('\n'.join(lines), encoding='utf8')
