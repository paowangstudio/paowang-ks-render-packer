# -*- coding: utf-8 -*-
"""静默启动 KeyShot 执行独立 EXE 产物渲染对照脚本。"""
import subprocess
import time
from pathlib import Path

EXE = r'C:\Users\Administrator\AppData\Local\KeyShot Studio\bin\keyshot.exe'
SCRIPT = r'D:\炮王电商设计工具\开发源码\炮王KS渲染一键打包器-V2.5界面版\ks_render_check25_standalone.py'
OUT = Path(r'D:\炮王电商设计工具\开发源码\炮王KS渲染一键打包器-V2.5界面版\_ks_verify25_standalone')
for name in ('result.json', 'progress.json'):
    (OUT / name).unlink(missing_ok=True)

si = subprocess.STARTUPINFO()
si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
si.wShowWindow = 0
t0 = time.monotonic()
p = subprocess.Popen([EXE, '-script', SCRIPT], startupinfo=si,
                     creationflags=subprocess.CREATE_NO_WINDOW)
print('KS_PID', p.pid, flush=True)
while p.poll() is None and time.monotonic() - t0 < 420:
    if (OUT / 'result.json').exists():
        time.sleep(2)
        break
    time.sleep(2)
print('ELAPSED', round(time.monotonic() - t0, 1), 'RC', p.poll(), flush=True)
if p.poll() is None:
    p.terminate()
print('RESULT_EXISTS', (OUT / 'result.json').exists(), flush=True)
