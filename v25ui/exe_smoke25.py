# -*- coding: utf-8 -*-
"""EXE 程序级验收：按标题定位主窗口（兼容 PyInstaller onefile 子进程）、截图、干净退出。"""
import ctypes, subprocess, time
from ctypes import wintypes
from PIL import ImageGrab

u32 = ctypes.windll.user32
u32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
u32.FindWindowW.restype = wintypes.HWND
u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
u32.IsWindowVisible.argtypes = [wintypes.HWND]
u32.SetForegroundWindow.argtypes = [wintypes.HWND]
u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

TITLE = '炮王 KS 渲染一键打包器  v2.5'
exe = r'D:\炮王电商设计工具\开发源码\炮王KS渲染一键打包器-V2.5界面版\dist25\KSP25.exe'
p = subprocess.Popen([exe])
hwnd = 0
for _ in range(60):
    hwnd = u32.FindWindowW(None, TITLE)
    if hwnd and u32.IsWindowVisible(hwnd):
        break
    time.sleep(0.3)
print('EXE_PID', p.pid, 'HWND', hwnd, 'TITLE', TITLE, flush=True)
if not hwnd:
    p.kill()
    raise SystemExit('MAIN_WINDOW_NOT_FOUND')
rect = wintypes.RECT()
for _ in range(40):
    u32.GetWindowRect(hwnd, ctypes.byref(rect))
    if (rect.right - rect.left) >= 900 and (rect.bottom - rect.top) >= 600:
        break
    time.sleep(0.25)
print('RECT', rect.left, rect.top, rect.right, rect.bottom, flush=True)
try:
    u32.SetForegroundWindow(hwnd)
except Exception:
    pass
time.sleep(1.0)
u32.GetWindowRect(hwnd, ctypes.byref(rect))
ImageGrab.grab(bbox=(rect.left, rect.top, rect.right, rect.bottom)).save('_exe_smoke25.png')
print('SCREENSHOT_SAVED', flush=True)
u32.PostMessageW(hwnd, 0x0010, 0, 0)
try:
    p.wait(timeout=10)
except subprocess.TimeoutExpired:
    p.kill()
print('EXE_CLOSED_CLEAN', flush=True)
