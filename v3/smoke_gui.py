# -*- coding: utf-8 -*-
"""界面冒烟测试：启动窗口、检查布局无异常、截图后自动关闭。"""
import sys
import tkinter as tk
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import packer3
from PIL import ImageGrab

errors = []
def on_err(exc, val, tb):
    errors.append(''.join(traceback.format_exception(exc, val, tb)))
tk.Tk.report_callback_exception = on_err

packer3.enable_dpi()
root = tk.Tk()
app = packer3.App(root)

def finish():
    try:
        root.update_idletasks()
        ImageGrab.grab().save(str(Path(__file__).parent / '_smoke.png'))
        print('SMOKE_OK', 'versions=', len(app.ks_versions), 'ks=', app.ks_var.get(),
              'errors=', len(errors))
        for e in errors:
            print('GUI_ERROR:', e)
    except Exception:
        traceback.print_exc()
    finally:
        root.destroy()

root.after(2200, finish)
root.mainloop()
