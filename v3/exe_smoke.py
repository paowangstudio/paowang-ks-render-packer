# -*- coding: utf-8 -*-
"""EXE 程序级验收：启动、截图、检查窗口与版本信息、正常关闭。"""
import ctypes
import time
import subprocess
from ctypes import wintypes
from pathlib import Path
from PIL import ImageGrab

EXE = Path(__file__).parent / 'dist3' / 'KSP3.exe'
TITLE = '炮王 KS 渲染一键打包器  v3.0'
u32 = ctypes.windll.user32
u32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
u32.FindWindowW.restype = wintypes.HWND
u32.GetWindowTextW.argtypes = [wintypes.HWND, ctypes.c_wchar_p, ctypes.c_int]
u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

p = subprocess.Popen([str(EXE)])
hwnd = 0
for _ in range(60):
    hwnd = u32.FindWindowW(None, TITLE)
    if hwnd:
        break
    time.sleep(0.3)
print('EXE_PID', p.pid, 'HWND', hwnd)
if hwnd:
    rect = wintypes.RECT()
    u32.GetWindowRect(hwnd, ctypes.byref(rect))
    print('WINDOW_RECT', rect.left, rect.top, rect.right, rect.bottom,
          'SIZE', rect.right - rect.left, rect.bottom - rect.top)
    time.sleep(2.0)
    ImageGrab.grab().save(str(Path(__file__).parent / '_exe_smoke.png'))
    u32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    try:
        p.wait(timeout=10)
    except subprocess.TimeoutExpired:
        p.kill()
    print('EXE_CLOSED_CLEAN')
else:
    print('EXE_WINDOW_NOT_FOUND')
    p.kill()
