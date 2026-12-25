# -*- coding: utf-8 -*-
"""独立对照：提前触发取消，验证取消/临时文件清理/旧包保护机制本身完好。
不改动产品代码，不改 e2e_accept25.py；仅调整 stop_after 以适配当前缓存速度。"""
import hashlib, os, shutil, subprocess, sys, time, tkinter as tk, zipfile
from pathlib import Path

sys.path.insert(0, '.')
import packer25

BASE = Path(r'D:\2026\NTT\NTT151\02- 模型源文件\NTT118R- 副本')
ASSETS = r'D:\2026\NTT\NTT151\02- 模型源文件\KS'
ROOT = Path(r'D:\炮王电商设计工具\临时验收\v25-ui-cancel')
IN = ROOT / 'in'
OUT = ROOT / 'out'
if ROOT.exists():
    shutil.rmtree(ROOT)
(IN / 'sub').mkdir(parents=True)
OUT.mkdir(parents=True)
BIP_B = BASE / 'NTT120-B-.bip'


def link(src, dst):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()


def ks_pids():
    r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq keyshot.exe', '/FO', 'CSV', '/NH'],
                       capture_output=True, text=True, errors='ignore')
    return set()


link(BIP_B, IN / 'sub' / BIP_B.name)
# 先打一个哨兵包
packer25.enable_dpi()
root = tk.Tk()
app = packer25.App(root)
root.update_idletasks()
app.set_input(str(IN / 'sub' / BIP_B.name))
app.var_out.set(str(OUT / 'sub'))
app.var_assets.set(ASSETS)
app.var_overwrite.set(True)


def pump(timeout=180, stop_after=None):
    t0 = time.monotonic()
    cancelled = False
    while app._running and time.monotonic() - t0 < timeout:
        if stop_after is not None and not cancelled and time.monotonic() - t0 >= stop_after:
            app.cancel()
            cancelled = True
        root.update()
        time.sleep(0.05)
    root.update()
    time.sleep(0.25)
    root.update()
    return round(time.monotonic() - t0, 1), cancelled


app._launch(dry=False)
pump()
ksp_b = OUT / 'sub' / (BIP_B.stem + '.ksp')
sha_b = sha256(ksp_b)
print('SENTINEL_BUILT', ksp_b.exists(), flush=True)

# 覆盖再打一次，3 秒就触发取消
app.set_input(str(IN / 'sub' / BIP_B.name))
app.var_out.set(str(OUT / 'sub'))
app.var_overwrite.set(True)
app._launch(dry=False)
elapsed, did_cancel = pump(timeout=180, stop_after=3)
tmp_left = [str(p) for p in OUT.rglob('*.tmp')]
timing = app.timing.cget('text')
old_intact = sha256(ksp_b) == sha_b
print('ELAPSED', elapsed, 'CANCELLED', did_cancel, 'TIMING', timing, flush=True)
print('TMP_LEFT', tmp_left, flush=True)
print('OLD_KSP_B_INTACT', old_intact, flush=True)
ok = did_cancel and '已取消' in timing and not tmp_left and old_intact
print('CANCEL_VERIFY', 'PASS' if ok else 'FAIL', flush=True)
root.destroy()
