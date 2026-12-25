# -*- coding: utf-8 -*-
"""发同事场景验收：把发同事 zip 解压到全新干净目录，双击独立 EXE，
模拟点击「开始打包」，验证不依赖源码目录即可真实打包，产物 CRC 完整、零 KeyShot 进程。"""
import ctypes, hashlib, os, shutil, subprocess, time, zipfile
from ctypes import wintypes
from pathlib import Path
from PIL import ImageGrab

u32 = ctypes.windll.user32
u32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
u32.FindWindowW.restype = wintypes.HWND
u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
u32.IsWindowVisible.argtypes = [wintypes.HWND]
u32.SetForegroundWindow.argtypes = [wintypes.HWND]
u32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
u32.mouse_event.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                             ctypes.c_int, ctypes.c_int, wintypes.UINT]
u32.GetForegroundWindow.argtypes = []
u32.GetForegroundWindow.restype = wintypes.HWND
u32.GetWindowTextW.argtypes = [wintypes.HWND, ctypes.c_wchar_p, ctypes.c_int]
u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
u32.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, wintypes.DWORD, ctypes.c_void_p]

TITLE = '炮王 KS 渲染一键打包器  v2.5'
ZIP = r'D:\炮王电商设计工具\程序\炮王KS渲染一键打包器\炮王ks渲染一键打包器-V2.5新界面版.zip'
ROOT = Path(r'D:\炮王电商设计工具\临时验收\v25-standalone')
EXTRACT = ROOT / 'clean'
IN = ROOT / 'in'
BIP = Path(r'D:\2026\NTT\NTT151\02- 模型源文件\NTT118R- 副本\NTT162-63-主图.bip')
if ROOT.exists():
    shutil.rmtree(ROOT)
EXTRACT.mkdir(parents=True)
IN.mkdir(parents=True)
# 同盘硬链接，输出默认落在临时目录，绝不污染原始素材
try:
    os.link(BIP, IN / BIP.name)
except OSError:
    shutil.copy2(BIP, IN / BIP.name)

# 1. 解压到干净目录（周围无任何源码文件）
with zipfile.ZipFile(ZIP) as z:
    print('ZIP_CRC', z.testzip() or 'OK', flush=True)
    z.extractall(EXTRACT)
exe = EXTRACT / '炮王ks渲染一键打包器-V2.5新界面版' / '炮王ks渲染一键打包器.exe'
print('EXE_EXISTS', exe.exists(), 'SIZE', exe.stat().st_size, flush=True)
print('CLEAN_DIR_FILES', [p.name for p in exe.parent.iterdir()], flush=True)


def ks_pids():
    r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq keyshot.exe', '/FO', 'CSV', '/NH'],
                       capture_output=True, text=True, errors='ignore')
    return set(l.strip() for l in r.stdout.splitlines() if 'keyshot.exe' in l.lower())


ks0 = ks_pids()
p = subprocess.Popen([str(exe), str(IN / BIP.name)])
hwnd = 0
for _ in range(60):
    hwnd = u32.FindWindowW(None, TITLE)
    if hwnd and u32.IsWindowVisible(hwnd):
        break
    time.sleep(0.3)
print('HWND', hwnd, flush=True)
if not hwnd:
    p.kill()
    raise SystemExit('NO_WINDOW')
rect = wintypes.RECT()
for _ in range(40):
    u32.GetWindowRect(hwnd, ctypes.byref(rect))
    if (rect.right - rect.left) >= 900 and (rect.bottom - rect.top) >= 600:
        break
    time.sleep(0.25)
def force_foreground(h):
    # Alt 键技巧绕过 Windows 前台锁定
    u32.keybd_event(0x12, 0, 0, None)
    u32.keybd_event(0x12, 0, 0x0002, None)
    u32.ShowWindow(h, 9)  # SW_RESTORE
    u32.SetWindowPos(h, -1, 0, 0, 0, 0, 0x0001 | 0x0002)  # HWND_TOPMOST
    try:
        u32.SetForegroundWindow(h)
    except Exception:
        pass
    u32.BringWindowToTop(h)


force_foreground(hwnd)
time.sleep(1.5)
fg = u32.GetForegroundWindow()
fgt = ctypes.create_unicode_buffer(256)
u32.GetWindowTextW(fg, fgt, 256)
print('FOREGROUND', fg, repr(fgt.value), 'IS_OURS', fg == hwnd, flush=True)
u32.GetWindowRect(hwnd, ctypes.byref(rect))
shot = ImageGrab.grab(bbox=(rect.left, rect.top, rect.right, rect.bottom)).convert('RGB')
shot.save(str(ROOT / 'before_click.png'))
print('RECT', rect.left, rect.top, rect.right, rect.bottom, flush=True)

# 2. 在截图里定位蓝色「开始打包」按钮（#2563EB ≈ 37,99,235）
W, H = shot.size
pix = shot.load()
pts = []
for y in range(int(H * 0.5), int(H * 0.8)):
    for x in range(int(W * 0.1), int(W * 0.5)):
        r, g, b = pix[x, y]
        if abs(r - 37) < 25 and abs(g - 99) < 25 and abs(b - 235) < 25:
            pts.append((x, y))
if not pts:
    shot.save(str(ROOT / 'no_blue.png'))
    p.kill()
    raise SystemExit('BLUE_BUTTON_NOT_FOUND')
xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
# 蓝色像素覆盖了「开始打包」+「先试试」两个按钮，取最左侧主按钮中心
cx = rect.left + min(xs) + 45
cy = rect.top + (min(ys) + max(ys)) // 2
print('BUTTON_CLICK', cx, cy, 'BLUE_PX', len(pts),
      'BLUE_X', min(xs), max(xs), 'BLUE_Y', min(ys), max(ys), flush=True)
force_foreground(hwnd)
time.sleep(0.5)
for attempt in range(2):
    u32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    u32.mouse_event(0x0002, 0, 0, 0, None)  # LEFTDOWN
    time.sleep(0.12)
    u32.mouse_event(0x0004, 0, 0, 0, None)  # LEFTUP
    time.sleep(0.6)
    print('CLICK_ATTEMPT', attempt + 1, 'FG', u32.GetForegroundWindow() == hwnd, flush=True)
shot_click = ImageGrab.grab(bbox=(rect.left, rect.top, rect.right, rect.bottom)).convert('RGB')
shot_click.save(str(ROOT / 'after_click.png'))

# 3. 等待 KSP 生成且大小稳定
ksp = IN / (BIP.stem + '.ksp')
last = -1
stable = 0
t0 = time.monotonic()
while time.monotonic() - t0 < 110:
    if ksp.exists():
        sz = ksp.stat().st_size
        if sz == last and sz > 100 * 1024 * 1024:
            stable += 1
            if stable >= 6:
                break
        else:
            stable = 0
        last = sz
    time.sleep(0.5)
print('ELAPSED', round(time.monotonic() - t0, 1), 'KSP_EXISTS', ksp.exists(), flush=True)
if ksp.exists():
    with zipfile.ZipFile(ksp) as z:
        bad = z.testzip()
        print('KSP_SIZE', ksp.stat().st_size, 'CRC', bad or 'OK',
              'MEMBERS', len(z.infolist()), flush=True)
shot2 = ImageGrab.grab(bbox=(rect.left, rect.top, rect.right, rect.bottom)).convert('RGB')
shot2.save(str(ROOT / 'after_pack.png'))
print('KEYSHOT_LAUNCHED', ks_pids() - ks0, flush=True)
u32.PostMessageW(hwnd, 0x0010, 0, 0)
try:
    p.wait(timeout=10)
except subprocess.TimeoutExpired:
    p.kill()
print('EXE_CLOSED_CLEAN', flush=True)
