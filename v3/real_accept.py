# -*- coding: utf-8 -*-
"""用构建好的 EXE 执行真实 BIP 打包验收（不修改任何原始文件）。"""
import ctypes
import hashlib
import json
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import core3

EXE = Path(__file__).parent / 'dist3' / 'KSP3.exe'
SOURCE = Path(r'D:\2026\NTT\NTT151\02- 模型源文件\NTT118R- 副本\NTT162-63-主图.bip')
OUT = Path(r'D:\炮王电商设计工具\临时验收\v3.0-real')
OUT.mkdir(parents=True, exist_ok=True)

u32 = ctypes.windll.user32
u32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
u32.FindWindowW.restype = wintypes.HWND
u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

def sha(path, chunk=1024 * 1024):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()

before = (SOURCE.stat().st_size, SOURCE.stat().st_mtime_ns, sha(SOURCE))
print('SOURCE_BEFORE', before, flush=True)
reports_before = set(core3.HOME.glob('验收报告-*'))
p = subprocess.Popen([str(EXE), str(SOURCE), '--out', str(OUT), '--auto'])
print('EXE_STARTED', p.pid, flush=True)
t0 = time.monotonic()
summary = None
while time.monotonic() - t0 < 900:
    time.sleep(2)
    new_reports = set(core3.HOME.glob('验收报告-*')) - reports_before
    for d in new_reports:
        sf = d / '验收汇总.json'
        if sf.exists():
            summary = json.loads(sf.read_text(encoding='utf8'))
            print('SUMMARY_READY', d, summary, flush=True)
            break
    if summary:
        break
    if p.poll() is not None:
        print('EXE_EXITED_EARLY', p.returncode, flush=True)
        break
    ksp = OUT / (SOURCE.stem + '.ksp')
    if ksp.exists():
        print('  KSP growing: %.1f MB' % (ksp.stat().st_size / 1024 ** 2), flush=True)
print('ELAPSED %.1f' % (time.monotonic() - t0), flush=True)
hwnd = u32.FindWindowW(None, '炮王 KS 渲染一键打包器  v3.0')
if hwnd:
    u32.PostMessageW(hwnd, 0x0010, 0, 0)
try:
    p.wait(timeout=10)
except subprocess.TimeoutExpired:
    p.kill()

after = (SOURCE.stat().st_size, SOURCE.stat().st_mtime_ns, sha(SOURCE))
print('SOURCE_AFTER ', after, flush=True)
print('SOURCE_UNCHANGED', before == after, flush=True)
ksp = OUT / (SOURCE.stem + '.ksp')
print('OUTPUT_KSP', ksp.exists(), ksp.stat().st_size if ksp.exists() else 0, flush=True)
if summary:
    print('SUMMARY', json.dumps(summary, ensure_ascii=False), flush=True)
    for f in sorted(Path(summary['report_dir']).glob('*.json')):
        if f.name == '验收汇总.json':
            continue
        d = json.loads(f.read_text(encoding='utf8'))
        rep = d.get('report') or {}
        print('ITEM', f.name, 'state=', d.get('state'), 'errors=', rep.get('errors'),
              'warnings=', rep.get('warnings'), 'notes=', rep.get('notes'), flush=True)
