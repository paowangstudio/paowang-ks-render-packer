# -*- coding: utf-8 -*-
"""v2.5 界面版端到端验收：拖拽、批量、递归、跳过、覆盖、停止取消、临时文件清理、旧包保护。"""
import ctypes, hashlib, os, shutil, subprocess, sys, time, tkinter as tk, zipfile
from pathlib import Path

sys.path.insert(0, '.')
import packer25

BASE = Path(r'D:\2026\NTT\NTT151\02- 模型源文件\NTT118R- 副本')
ASSETS = r'D:\2026\NTT\NTT151\02- 模型源文件\KS'
ROOT = Path(r'D:\炮王电商设计工具\临时验收\v25-ui-e2e')
IN = ROOT / 'in'
OUT = ROOT / 'out'
if ROOT.exists():
    shutil.rmtree(ROOT)
(IN / 'sub').mkdir(parents=True)
OUT.mkdir(parents=True)

BIP_A = BASE / 'NTT162-63-主图.bip'   # 109 MB
BIP_B = BASE / 'NTT120-B-.bip'        # 121 MB


def link(src, dst):
    """同盘硬链接，瞬时完成且不占额外空间，不改动源文件。"""
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


link(BIP_A, IN / BIP_A.name)
link(BIP_B, IN / 'sub' / BIP_B.name)


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def ks_pids():
    try:
        out = subprocess.check_output(
            ['tasklist', '/FI', 'IMAGENAME eq keyshot.exe', '/FO', 'CSV', '/NH'],
            text=True, errors='ignore')
        return {p.strip().strip('"') for line in out.splitlines()
                for p in [line.split(',')[1]] if len(line.split(',')) >= 2
                and line.split(',')[0].strip().strip('"').lower() == 'keyshot.exe'}
    except Exception:
        return set()


def decode_name(info):
    try:
        return info.filename.encode('cp437').decode('utf8')
    except Exception:
        return info.filename


def check_ksp(p):
    if not p.exists():
        return None
    with zipfile.ZipFile(p) as z:
        bad = z.testzip()
        return {'size': p.stat().st_size, 'crc': 'OK' if bad is None else bad,
                'members': len(z.namelist()),
                'bip': [decode_name(i) for i in z.infolist()
                        if decode_name(i).lower().endswith('.bip')]}


packer25.enable_dpi()
root = tk.Tk()
app = packer25.App(root)
root.update_idletasks()
ks0 = ks_pids()
results = {}


def pump(timeout=300, stop_after=None):
    """驱动 Tk 事件循环直到任务结束或超时；可选在若干秒后触发取消。"""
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


def stats():
    return {k: v.get() for k, v in app.stat_vars.items()}


def log_tail(n=400):
    return app.log.get('1.0', 'end')[-n:].replace('\n', ' | ')


print('=== 1. 拖拽导入 + 自动识别 + 扫描计数 ===', flush=True)
app.on_drop([str(IN)])
root.update()
print('DROP var_in=', app.var_in.get(), 'assets=', app.var_assets.get(),
      'scan=', app.scan_count.cget('text'), flush=True)
# 临时测试目录附近无 KS 文件夹，assets 自动识别为空属正常；
# 真实路径的自动识别另在 real_accept25 / 单独验证中确认
results['drop'] = (Path(app.var_in.get()) == IN and '2' in app.scan_count.cget('text'))
app.var_assets.set(ASSETS)
app.var_out.set(str(OUT))

print('=== 2. 批量 + 整文件夹递归（each 模式，2 个 BIP） ===', flush=True)
app.set_input(str(IN))
app.var_assets.set(ASSETS)
app.var_out.set(str(OUT))
app._launch(dry=False)
elapsed, _ = pump(timeout=360)
ksp_a = OUT / (BIP_A.stem + '.ksp')
ksp_b = OUT / 'sub' / (BIP_B.stem + '.ksp')
info_a, info_b = check_ksp(ksp_a), check_ksp(ksp_b)
print('ELAPSED', elapsed, 'STATS', stats(), 'TIMING', app.timing.cget('text'), flush=True)
print('KSP_A', info_a, flush=True)
print('KSP_B', info_b, flush=True)
results['batch_recursive'] = (elapsed < 360 and stats()['done'] == '2'
                              and info_a and info_a['crc'] == 'OK'
                              and info_b and info_b['crc'] == 'OK')
sha_a = sha256(ksp_a) if ksp_a.exists() else ''

print('=== 3. 跳过同名（不勾选覆盖，再跑一次） ===', flush=True)
app._launch(dry=False)
elapsed, _ = pump(timeout=120)
print('ELAPSED', elapsed, 'STATS', stats(), 'TIMING', app.timing.cget('text'), flush=True)
results['skip'] = (stats()['skip'] == '2' and sha256(ksp_a) == sha_a)

print('=== 4. 覆盖同名（勾选覆盖，重新打包单个 BIP） ===', flush=True)
app.set_input(str(BIP_A))
app.var_out.set(str(OUT))
app.var_overwrite.set(True)
app._launch(dry=False)
elapsed, _ = pump(timeout=180)
print('ELAPSED', elapsed, 'STATS', stats(), 'TIMING', app.timing.cget('text'), flush=True)
info_a2 = check_ksp(ksp_a)
results['overwrite'] = (stats()['done'] == '1' and info_a2
                        and info_a2['crc'] == 'OK' and info_a2['size'] > 100 * 1024 * 1024)
sha_a = sha256(ksp_a)
app.var_overwrite.set(False)

print('=== 5. 中途停止 + 临时文件清理 + 旧包保护 ===', flush=True)
# 用较大的 BIP_B 触发覆盖打包，写临时文件时取消，检查哨兵 KSP_B 未被破坏
sha_b = sha256(ksp_b)
app.set_input(str(BIP_B))
app.var_out.set(str(OUT / 'sub'))
app.var_overwrite.set(True)
app._launch(dry=False)
elapsed, did_cancel = pump(timeout=180, stop_after=12)
tmp_left = [str(p) for p in OUT.rglob('*.tmp')]
info_b2 = check_ksp(ksp_b)
print('ELAPSED', elapsed, 'CANCELLED', did_cancel, 'STATS', stats(),
      'TIMING', app.timing.cget('text'), flush=True)
print('TMP_LEFT', tmp_left, flush=True)
print('OLD_KSP_B_INTACT', sha256(ksp_b) == sha_b, flush=True)
results['cancel'] = (did_cancel and '已取消' in app.timing.cget('text')
                     and not tmp_left and sha256(ksp_b) == sha_b)

print('=== 汇总 ===', flush=True)
for k, v in results.items():
    print('  %-16s %s' % (k, 'PASS' if v else 'FAIL'), flush=True)
print('KEYSHOT_LAUNCHED', ks_pids() - ks0, flush=True)
print('E2E_ALL', 'PASS' if all(results.values()) and not (ks_pids() - ks0) else 'FAIL', flush=True)
root.destroy()
