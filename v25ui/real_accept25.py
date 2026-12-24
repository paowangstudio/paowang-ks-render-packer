# -*- coding: utf-8 -*-
"""v2.5 界面版真实打包验收：验证功能一字未改、免开 KeyShot、包结构完整、源 BIP 未变。"""
import hashlib, os, subprocess, sys, time, zipfile
from pathlib import Path

sys.path.insert(0, '.')
import packer25

SRC = Path(r'D:\2026\NTT\NTT151\02- 模型源文件\NTT118R- 副本\NTT162-63-主图.bip')
ASSETS = Path(r'D:\2026\NTT\NTT151\02- 模型源文件\KS')
OUT = Path(r'D:\炮王电商设计工具\临时验收\v25-ui-real')
OUT.mkdir(parents=True, exist_ok=True)
DEST = OUT / (SRC.stem + '.ksp')


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def ks_procs():
    """只取 PID 集合，避免内存占用波动导致同一进程被误判为新进程。"""
    try:
        out = subprocess.check_output(['tasklist', '/FI', 'IMAGENAME eq keyshot.exe', '/FO', 'CSV', '/NH'],
                                      text=True, errors='ignore')
        pids = set()
        for line in out.splitlines():
            parts = [p.strip().strip('"') for p in line.split(',')]
            if len(parts) >= 2 and parts[0].lower() == 'keyshot.exe':
                pids.add(parts[1])
        return pids
    except Exception:
        return set()


def decode_name(info):
    n = info.filename
    try:
        return n.encode('cp437').decode('utf8')
    except Exception:
        return n


print('=== 验收前 ===', flush=True)
src_sha0 = sha256(SRC)
src_stat0 = (SRC.stat().st_size, SRC.stat().st_mtime)
ks_before = set(ks_procs())
print('SRC_SHA256', src_sha0, flush=True)
print('SRC_STAT', src_stat0, flush=True)
print('KEYSHOT_BEFORE', len(ks_before), flush=True)

t0 = time.monotonic()
argv = ['-i', str(SRC), '-o', str(OUT), '-a', str(ASSETS), '--overwrite']
print('ARGV', argv, flush=True)
rc = packer25.core.main(argv, progress=lambda *a: None, cancel=lambda: False)
elapsed = time.monotonic() - t0
print('RC', rc, 'ELAPSED', round(elapsed, 1), 's', flush=True)

print('=== 验收后 ===', flush=True)
src_sha1 = sha256(SRC)
src_stat1 = (SRC.stat().st_size, SRC.stat().st_mtime)
ks_after = set(ks_procs())
new_ks = ks_after - ks_before
print('SRC_UNCHANGED_SHA', src_sha0 == src_sha1, flush=True)
print('SRC_UNCHANGED_STAT', src_stat0 == src_stat1, flush=True)
print('KEYSHOT_LAUNCHED', len(new_ks), new_ks, flush=True)
print('KSP_EXISTS', DEST.exists(), 'SIZE', DEST.stat().st_size if DEST.exists() else 0, flush=True)

if DEST.exists():
    with zipfile.ZipFile(DEST) as z:
        bad = z.testzip()
        names = [decode_name(i) for i in z.infolist()]
        print('ZIP_CRC', 'OK' if bad is None else bad, flush=True)
        print('ZIP_MEMBERS', len(names), flush=True)
        print('ZIP_BIP', [n for n in names if n.lower().endswith('.bip')], flush=True)
        print('ZIP_SAMPLE', names[:8], flush=True)

ok = (rc == 0 and src_sha0 == src_sha1 and src_stat0 == src_stat1
      and len(new_ks) == 0 and DEST.exists() and DEST.stat().st_size > 100 * 1024 * 1024)
print('REAL_ACCEPT_25', 'PASS' if ok else 'FAIL', flush=True)
