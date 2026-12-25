# -*- coding: utf-8 -*-
"""截图：展开『根目录勾选清单』的效果（不打包，仅展示）。"""
import sys, time, tkinter as tk
from pathlib import Path
from PIL import ImageGrab
sys.path.insert(0, '.')
import packer25

packer25.enable_dpi()
root = tk.Tk()
app = packer25.App(root)
root.update_idletasks()
root.attributes('-topmost', True)
demo = Path(r'D:\炮王电商设计工具\临时验收\v25-ui-select\in')
if demo.is_dir():
    app.load_root_bips(str(demo))
    root.update_idletasks()
    root.update()
    time.sleep(0.6)
    hwnd = int(root.winfo_id())
    import ctypes
    from ctypes import wintypes
    rect = wintypes.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
    ImageGrab.grab(bbox=(rect.left, rect.top, rect.right, rect.bottom)).save('_exe_picklist25.png')
    print('PICKLIST_SHOT_SAVED', 'items', len(app.bip_vars), app.sel_count.cget('text'))
root.destroy()
