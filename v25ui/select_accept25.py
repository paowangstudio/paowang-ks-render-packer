# -*- coding: utf-8 -*-
"""v2.5 界面版『根目录选文件 + 勾选清单』专项验收。
验证：默认全选、手动去掉、全选/全不选、只打勾选中的 BIP、收起清单回到原逻辑。
内核 bip_to_ksp.py 一字未改。
"""
import os, shutil, sys, time, tkinter as tk, zipfile
from pathlib import Path
from tkinter import messagebox

sys.path.insert(0, '.')
import packer25

BASE = Path(r'D:\2026\NTT\NTT151\02- 模型源文件\NTT118R- 副本')
ASSETS = r'D:\2026\NTT\NTT151\02- 模型源文件\KS'
ROOT = Path(r'D:\炮王电商设计工具\临时验收\v25-ui-select')
IN = ROOT / 'in'
OUT = ROOT / 'out'
if ROOT.exists():
    shutil.rmtree(ROOT)
(IN / 'sub').mkdir(parents=True)
OUT.mkdir(parents=True)

BIP_A = BASE / 'NTT162-63-主图.bip'
BIP_B = BASE / 'NTT120-B-.bip'


def link(src, dst):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


link(BIP_A, IN / BIP_A.name)
link(BIP_B, IN / 'sub' / BIP_B.name)

packer25.enable_dpi()
root = tk.Tk()
app = packer25.App(root)
root.update_idletasks()

# 屏蔽弹窗（测试里主动触发「全不选」时会弹提示）
messagebox.showwarning = lambda *a, **k: None
messagebox.showinfo = lambda *a, **k: None

results = {}


def pump(timeout=300):
    t0 = time.monotonic()
    while app._running and time.monotonic() - t0 < timeout:
        root.update()
        time.sleep(0.05)
    root.update()
    time.sleep(0.25)
    root.update()
    return round(time.monotonic() - t0, 1)


def has_ksp(path):
    if not path.exists():
        return None
    with zipfile.ZipFile(path) as z:
        return 'OK' if z.testzip() is None else 'BAD'


print('=== 1. 选根目录 → 列出全部 BIP、默认全选 ===', flush=True)
app.load_root_bips(str(IN))
root.update()
print('SELECTED', app.selected_bips, 'SELF_COUNT', len(app.bip_vars),
      'LABEL', app.sel_count.cget('text'), flush=True)
results['list_all_default_checked'] = (
    len(app.bip_vars) == 2 and app.selected_bips is not None
    and '已选 2 / 2' in app.sel_count.cget('text'))

print('=== 2. 全不选 → 不生成任务 ===', flush=True)
app._set_all_bips(False)
root.update()
jobs_none = app.build_jobs(dry=False)
print('JOBS_NONE', jobs_none, 'LABEL', app.sel_count.cget('text'), flush=True)
results['select_none'] = (jobs_none is None and '已选 0 / 2' in app.sel_count.cget('text'))

print('=== 3. 只勾第一个 BIP → 只打这一个 ===', flush=True)
app._set_all_bips(False)
app.bip_vars[0][1].set(True)
app._update_sel_count()
app.var_assets.set(ASSETS)
app.var_out.set(str(OUT))
jobs = app.build_jobs(dry=False)
print('JOBS', [j[1] for j in jobs], 'LABEL', app.sel_count.cget('text'), flush=True)
results['only_checked_build'] = (len(jobs) == 1 and Path(jobs[0][1]).name == BIP_A.name)

app._launch(dry=False)
elapsed = pump(timeout=240)
ksp_a = OUT / (BIP_A.stem + '.ksp')
ksp_b = OUT / (BIP_B.stem + '.ksp')
print('ELAPSED', elapsed, 'STATS', {k: v.get() for k, v in app.stat_vars.items()},
      'TIMING', app.timing.cget('text'), flush=True)
print('KSP_A', has_ksp(ksp_a), 'KSP_B', has_ksp(ksp_b), flush=True)
results['only_checked_pack'] = (has_ksp(ksp_a) == 'OK' and has_ksp(ksp_b) is None
                                and app.stat_vars['done'].get() == '1')

print('=== 4. 全选 → 打包 2 个（跳过已存在的 A，只新增 B） ===', flush=True)
app._set_all_bips(True)
app._launch(dry=False)
elapsed = pump(timeout=240)
print('ELAPSED', elapsed, 'STATS', {k: v.get() for k, v in app.stat_vars.items()},
      'TIMING', app.timing.cget('text'), flush=True)
print('LOG_TAIL', app.log.get('1.0', 'end')[-3000:].replace('\n', ' | '), flush=True)
print('KSP_A', has_ksp(ksp_a), 'KSP_B', has_ksp(ksp_b), flush=True)
results['all_checked_pack'] = (has_ksp(ksp_a) == 'OK' and has_ksp(ksp_b) == 'OK'
                               and app.stat_vars['done'].get() == '1'
                               and app.stat_vars['skip'].get() == '1')

print('=== 5. 收起清单 / 改用单输入 → 回到原逻辑 ===', flush=True)
app.set_input(str(BIP_A))
root.update()
print('SELECTED_AFTER', app.selected_bips, 'LIST_MAPPED',
      app.pick_frame.winfo_ismapped(), 'VAR_IN', app.var_in.get(), flush=True)
results['back_to_single'] = (app.selected_bips is None
                             and not app.pick_frame.winfo_ismapped()
                             and Path(app.var_in.get()) == BIP_A)

print('=== 汇总 ===', flush=True)
for k, v in results.items():
    print('  %-28s %s' % (k, 'PASS' if v else 'FAIL'), flush=True)
print('SELECT_ALL', 'PASS' if all(results.values()) else 'FAIL', flush=True)
root.destroy()
