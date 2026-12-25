# -*- coding: utf-8 -*-
"""炮王 KS 渲染一键打包器 v2.5 —— 蓝白品牌界面 + v2.5 原版打包核心。

打包逻辑完全由 bip_to_ksp.py（v2.5 原版，一字未改）执行，
不使用 KeyShot 官方接口，不启动/不需要打开 KeyShot，后台直接打包。
"""
import ctypes
import os
import queue
import re
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import bip_to_ksp as core

APP_TITLE = '炮王 KS 渲染一键打包器'
FULL_TITLE = APP_TITLE + '  v2.5'
ASSETS = Path(__file__).resolve().parent

# 品牌配色（与 v3.0 一致）
C_HEADER = '#0B2545'
C_SIDE = '#102A43'
C_SIDE_ACTIVE = '#1E4E8C'
C_BG = '#F1F5F9'
C_CARD = '#FFFFFF'
C_BORDER = '#DCE5F0'
C_BLUE = '#2563EB'
C_BLUE_HOVER = '#1D4ED8'
C_TEXT = '#0F172A'
C_SUB = '#64748B'
C_GREEN = '#16A34A'
C_AMBER = '#D97706'
C_RED = '#DC2626'
C_LOG_BG = '#142238'
C_LOG_FG = '#E3EEFB'


def enable_dpi():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def single_instance():
    """防止重复启动；若已有实例则激活其窗口并返回 None。"""
    try:
        k32 = ctypes.windll.kernel32
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, ctypes.c_wchar_p]
        k32.CreateMutexW.restype = ctypes.c_void_p
        mutex = k32.CreateMutexW(None, False, 'Local\\PaowangKSP25UiSingleInstance')
        if ctypes.get_last_error() == 183:
            u32 = ctypes.windll.user32
            hwnd = u32.FindWindowW(None, FULL_TITLE)
            if hwnd:
                u32.ShowWindow(hwnd, 9)
                u32.SetForegroundWindow(hwnd)
            return None
        return mutex
    except Exception:
        return True


def setup_drag_drop(root, callback):
    """通过 Win32 WM_DROPFILES 为窗口启用文件/文件夹拖拽。"""
    try:
        u32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32
        u32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
        u32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        u32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        u32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
        u32.CallWindowProcW.argtypes = [ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                        wintypes.WPARAM, wintypes.LPARAM]
        u32.CallWindowProcW.restype = ctypes.c_ssize_t
        shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT,
                                           ctypes.c_wchar_p, wintypes.UINT]
        shell32.DragQueryFileW.restype = wintypes.UINT
        shell32.DragFinish.argtypes = [wintypes.HANDLE]

        root.update_idletasks()
        hwnd = int(root.winfo_id())
        GWL_WNDPROC = -4
        old_proc = u32.GetWindowLongPtrW(hwnd, GWL_WNDPROC)
        holder = {}

        def wndproc(h, msg, wp, lp):
            if msg == 0x0233:  # WM_DROPFILES
                hdrop = wintypes.HANDLE(wp)
                count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
                paths = []
                for i in range(count):
                    n = shell32.DragQueryFileW(hdrop, i, None, 0)
                    buf = ctypes.create_unicode_buffer(n + 1)
                    shell32.DragQueryFileW(hdrop, i, buf, n + 1)
                    paths.append(buf.value)
                shell32.DragFinish(hdrop)
                root.after(0, lambda: callback(paths))
                return 0
            return u32.CallWindowProcW(old_proc, h, msg, wp, lp)

        proto = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                   wintypes.WPARAM, wintypes.LPARAM)
        holder['proc'] = proto(wndproc)
        holder['old'] = old_proc
        u32.SetWindowLongPtrW(hwnd, GWL_WNDPROC, ctypes.cast(holder['proc'], ctypes.c_void_p))
        shell32.DragAcceptFiles(hwnd, True)
        root._dnd_holder = holder
        return True
    except Exception as exc:
        print('拖拽初始化失败:', exc)
        return False


def rounded_card(parent, bg=C_CARD, border=C_BORDER):
    return tk.Frame(parent, bg=bg, highlightthickness=1, highlightbackground=border)


class BlueButton(tk.Button):
    def __init__(self, master, primary=False, **kw):
        kw.setdefault('relief', 'flat')
        kw.setdefault('bd', 0)
        kw.setdefault('cursor', 'hand2')
        kw.setdefault('font', ('Microsoft YaHei UI', 10, 'bold' if primary else 'normal'))
        kw.setdefault('padx', 14)
        kw.setdefault('pady', 6)
        if primary:
            kw.setdefault('bg', C_BLUE)
            kw.setdefault('fg', '#FFFFFF')
            kw.setdefault('activebackground', C_BLUE_HOVER)
            kw.setdefault('activeforeground', '#FFFFFF')
        else:
            kw.setdefault('bg', '#E8F0FE')
            kw.setdefault('fg', '#1D4ED8')
            kw.setdefault('activebackground', '#D7E5FD')
            kw.setdefault('activeforeground', '#1D4ED8')
        super().__init__(master, **kw)


def auto_detect_assets(input_path):
    """v2.5 原版的贴图目录自动识别逻辑（搬运，行为一致）。"""
    if not input_path:
        return ''
    try:
        p = Path(input_path)
        base = p if p.is_dir() else p.parent
        if not base.exists():
            return ''
        suffixes = core.TEXTURE_SUFFIXES

        def count(d):
            n = 0
            try:
                with os.scandir(d) as it:
                    for e in it:
                        if e.is_file() and Path(e.name).suffix.lower() in suffixes:
                            n += 1
                            if n >= 5000:
                                break
            except Exception:
                return 0
            return n

        cands = [base, base.parent]
        try:
            cands += [d for d in base.parent.iterdir() if d.is_dir()]
        except Exception:
            pass
        best, best_score = '', 0
        for d in cands:
            if not d.is_dir():
                continue
            n = count(d)
            name = d.name.upper()
            if name == 'KS' or '贴图' in d.name or name in ('TEXTURES', 'MAPS', 'TEX'):
                n += 1000
            if n > best_score:
                best_score, best = n, str(d)
        return best if best_score > 0 else ''
    except Exception:
        return ''


class Redirector:
    """把 v2.5 核心的 print 输出重定向到界面日志队列。"""

    def __init__(self, app):
        self.app = app

    def write(self, s):
        if s:
            self.app._log_queue.put(s)

    def flush(self):
        pass


class App:
    def __init__(self, root):
        self.root = root
        root.title(FULL_TITLE)
        try:
            root.iconbitmap(str(ASSETS / 'ksp.ico'))
        except Exception:
            pass
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('bip2ksp.packer.2.5.ui')
        except Exception:
            pass
        root.configure(bg=C_BG)
        root.geometry('1140x920')
        root.minsize(960, 700)
        try:
            scale = root.winfo_fpixels('1i') / 72.0
            root.tk.call('tk', 'scaling', scale)
        except Exception:
            pass
        root.protocol('WM_DELETE_WINDOW', self.close)

        self._log_queue = queue.Queue()
        self._prog_queue = queue.Queue()
        self._finished_queue = queue.Queue()
        self._cancel = threading.Event()
        self._running = False
        self._closing = False
        self.start_time = None
        self.last_out = ''
        self.topmost = False
        self.nav_buttons = {}
        # 根目录勾选清单（None=未启用，走原来的单输入逻辑；list=勾选中的 BIP 路径）
        self.selected_bips = None
        self.bip_vars = []
        self.bip_rows = {}
        self.build_ui()
        setup_drag_drop(root, self.on_drop)
        self.drain_log()
        self.drain_progress()
        self.root.after(80, self.drain_finished)

        # 命令行 / 拖拽传入的默认输入
        argv = [a for a in sys.argv[1:] if not a.startswith('--')]
        if argv:
            self.set_input(argv[0])

    # ------------------------- 界面构建 -------------------------
    def build_ui(self):
        root = self.root
        header = tk.Frame(root, bg=C_HEADER, height=66)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text='  ⬛', bg=C_HEADER, fg='#60A5FA',
                 font=('Segoe UI', 18)).pack(side='left')
        tk.Label(header, text=APP_TITLE, bg=C_HEADER, fg='#FFFFFF',
                 font=('Microsoft YaHei UI', 16, 'bold')).pack(side='left', padx=(6, 8))
        tk.Label(header, text='v2.5', bg='#1D4ED8', fg='#FFFFFF',
                 font=('Segoe UI', 10, 'bold'), padx=8, pady=3).pack(side='left')
        tk.Label(header, text='不用装 KeyShot · 直接打包 · 只在本机处理', bg=C_HEADER,
                 fg='#93C5FD', font=('Microsoft YaHei UI', 9)).pack(side='left', padx=16)
        self.top_btn = tk.Button(header, text='↥ 置顶', bg='#163A66', fg='#DBEAFE',
                                 relief='flat', bd=0, cursor='hand2',
                                 font=('Microsoft YaHei UI', 9), padx=10, pady=4,
                                 command=self.toggle_topmost)
        self.top_btn.pack(side='right', padx=14)

        body = tk.Frame(root, bg=C_BG)
        body.pack(fill='both', expand=True)
        side = tk.Frame(body, bg=C_SIDE, width=196)
        side.pack(side='left', fill='y')
        side.pack_propagate(False)
        tk.Label(side, text='操作步骤', bg=C_SIDE, fg='#94A3B8',
                 font=('Microsoft YaHei UI', 9, 'bold')).pack(anchor='w', padx=18, pady=(20, 10))
        for idx, text in enumerate(['1  选文件或拖进来', '2  确认贴图与保存位置',
                                    '3  点开始打包', '4  看打包结果']):
            btn = tk.Label(side, text=text, bg=C_SIDE, fg='#CBD5E1',
                           font=('Microsoft YaHei UI', 10), anchor='w', padx=18, pady=10,
                           cursor='hand2')
            btn.pack(fill='x')
            btn.bind('<Button-1>', lambda e, i=idx: self.highlight_nav(i))
            self.nav_buttons[idx] = btn
        self.highlight_nav(0)
        tk.Frame(side, bg='#1E3A5F', height=1).pack(fill='x', padx=14, pady=18)
        tk.Label(side, text='不用装、也不用打开 KeyShot\n自动找齐贴图，后台直接打包\n\n不会改动你的原文件\n打包失败不会弄坏原有包',
                 bg=C_SIDE, fg='#93C5FD', font=('Microsoft YaHei UI', 9),
                 anchor='w', justify='left', padx=18).pack(anchor='w', fill='x')

        work = tk.Frame(body, bg=C_BG)
        work.pack(side='left', fill='both', expand=True, padx=16, pady=12)
        self.work = work

        # 第 1 步：选择/拖入
        card1 = rounded_card(work)
        card1.pack(fill='x', pady=(0, 10))
        head1 = tk.Frame(card1, bg=C_CARD)
        head1.pack(fill='x', padx=16, pady=(12, 6))
        tk.Label(head1, text='第 1 步 · 选择或拖入要打包的文件', bg=C_CARD, fg=C_TEXT,
                 font=('Microsoft YaHei UI', 11, 'bold')).pack(side='left')
        tk.Label(head1, text='可以选一个文件，也可以选整个文件夹；直接拖进来也行', bg=C_CARD,
                 fg=C_SUB, font=('Microsoft YaHei UI', 9)).pack(side='left', padx=12)
        tools = tk.Frame(card1, bg=C_CARD)
        tools.pack(fill='x', padx=16, pady=(0, 8))
        self.btn_add = BlueButton(tools, text='选择文件', command=self.pick_file)
        self.btn_add.pack(side='left', padx=(0, 6))
        self.btn_dir = BlueButton(tools, text='选择文件夹', command=self.pick_dir)
        self.btn_dir.pack(side='left', padx=6)
        self.btn_pick = BlueButton(tools, text='选文件夹并挑文件', command=self.pick_root_select)
        self.btn_pick.pack(side='left', padx=6)
        self.scan_count = tk.Label(tools, text='', bg=C_CARD, fg=C_BLUE,
                                   font=('Microsoft YaHei UI', 9))
        self.scan_count.pack(side='right')
        self.var_in = tk.StringVar()
        row = tk.Frame(card1, bg=C_CARD)
        row.pack(fill='x', padx=16, pady=(0, 12))
        tk.Entry(row, textvariable=self.var_in, font=('Microsoft YaHei UI', 9)).pack(
            side='left', fill='x', expand=True)
        self.var_in.trace_add('write', lambda *a: self.refresh_scan_count())

        # 根目录勾选清单（默认隐藏，点「选文件夹并挑文件」后展开）
        self.pick_frame = tk.Frame(card1, bg='#F8FAFC', highlightthickness=1,
                                   highlightbackground=C_BORDER)
        pick_head = tk.Frame(self.pick_frame, bg='#F8FAFC')
        pick_head.pack(fill='x', padx=10, pady=(8, 4))
        tk.Label(pick_head, text='勾上要打包的文件（默认全选，去掉不想打的）',
                 bg='#F8FAFC', fg=C_TEXT, font=('Microsoft YaHei UI', 9, 'bold')).pack(side='left')
        self.sel_count = tk.Label(pick_head, text='', bg='#F8FAFC', fg=C_BLUE,
                                  font=('Microsoft YaHei UI', 9))
        self.sel_count.pack(side='left', padx=10)
        BlueButton(pick_head, text='全选', padx=8, pady=3,
                   command=lambda: self._set_all_bips(True)).pack(side='right', padx=(4, 0))
        BlueButton(pick_head, text='全不选', padx=8, pady=3,
                   command=lambda: self._set_all_bips(False)).pack(side='right', padx=(4, 0))
        BlueButton(pick_head, text='收起', padx=8, pady=3,
                   command=self._hide_pick_list).pack(side='right', padx=(4, 0))
        list_wrap = tk.Frame(self.pick_frame, bg='#F8FAFC')
        list_wrap.pack(fill='x', padx=10, pady=(0, 8))
        self.pick_canvas = tk.Canvas(list_wrap, height=132, bg='#F8FAFC',
                                     highlightthickness=0, bd=0)
        self.pick_scroll = ttk.Scrollbar(list_wrap, orient='vertical',
                                         command=self.pick_canvas.yview)
        self.pick_inner = tk.Frame(self.pick_canvas, bg='#F8FAFC')
        self.pick_inner.bind('<Configure>',
                             lambda e: self.pick_canvas.configure(scrollregion=self.pick_canvas.bbox('all')))
        self.pick_canvas.create_window((0, 0), window=self.pick_inner, anchor='nw')
        self.pick_canvas.configure(yscrollcommand=self.pick_scroll.set)
        self.pick_canvas.pack(side='left', fill='x', expand=True)
        self.pick_scroll.pack(side='right', fill='y')
        self.pick_canvas.bind('<MouseWheel>',
                              lambda e: self.pick_canvas.yview_scroll(int(-e.delta / 120), 'units'))

        self.hint1 = tk.Label(card1, text='选好后会自动找到旁边的贴图文件夹（一般是 KS 文件夹），不用手动填',
                              bg=C_CARD, fg=C_SUB, font=('Microsoft YaHei UI', 8),
                              anchor='w', padx=16)
        self.hint1.pack(fill='x', pady=(0, 10))

        # 第 2 步：资源和输出设置
        card2 = rounded_card(work)
        card2.pack(fill='x', pady=(0, 10))
        tk.Label(card2, text='第 2 步 · 贴图放哪、打包好存哪', bg=C_CARD, fg=C_TEXT,
                 font=('Microsoft YaHei UI', 11, 'bold')).pack(anchor='w', padx=16, pady=(12, 6))
        grid = tk.Frame(card2, bg=C_CARD)
        grid.pack(fill='x', padx=16, pady=(0, 8))
        self.var_assets = tk.StringVar()
        self.var_out = tk.StringVar()
        self.var_mode = tk.StringVar(value='each')
        tk.Entry(grid, textvariable=self.var_assets, font=('Microsoft YaHei UI', 9)).grid(
            row=0, column=1, sticky='ew', padx=4, pady=3)
        BlueButton(grid, text='…', command=self.pick_assets, padx=8, pady=3).grid(row=0, column=2, padx=4)
        tk.Entry(grid, textvariable=self.var_out, font=('Microsoft YaHei UI', 9)).grid(
            row=1, column=1, sticky='ew', padx=4, pady=3)
        BlueButton(grid, text='…', command=self.pick_out, padx=8, pady=3).grid(row=1, column=2, padx=4)
        tk.Radiobutton(grid, text='每个文件各打一个包（推荐）', variable=self.var_mode,
                       value='each', bg=C_CARD, fg=C_TEXT,
                       font=('Microsoft YaHei UI', 9)).grid(row=2, column=1, sticky='w', pady=2)
        tk.Radiobutton(grid, text='全部合成一个包', variable=self.var_mode,
                       value='group', bg=C_CARD, fg=C_TEXT,
                       font=('Microsoft YaHei UI', 9)).grid(row=3, column=1, sticky='w', pady=2)
        for r, text in enumerate(['贴图文件夹（留空自动找）', '打包好存到哪里（留空=放原文件旁边）',
                                  '打包方式', '']):
            if text:
                tk.Label(grid, text=text, bg=C_CARD, fg=C_TEXT,
                         font=('Microsoft YaHei UI', 9)).grid(row=r, column=0, sticky='w', pady=3)
        grid.columnconfigure(1, weight=1)

        opt = tk.Frame(card2, bg=C_CARD)
        opt.pack(fill='x', padx=16, pady=(0, 12))
        self.var_overwrite = tk.BooleanVar(value=False)
        self.var_nocompress = tk.BooleanVar(value=False)
        self.var_noscan = tk.BooleanVar(value=False)
        self.var_strict = tk.BooleanVar(value=False)
        self.var_include_all = tk.BooleanVar(value=False)
        self.var_include_src = tk.BooleanVar(value=False)
        checks = [
            ('重新打包，覆盖原来的包', self.var_overwrite),
            ('打包更快，但文件会更大', self.var_nocompress),
            ('只打包文件，不自动收集贴图', self.var_noscan),
            ('有贴图找不到时，先别生成包', self.var_strict),
            ('把贴图文件夹里的图全部带上', self.var_include_all),
            ('也带上文件旁边的贴图', self.var_include_src),
        ]
        for i, (text, var) in enumerate(checks):
            tk.Checkbutton(opt, text=text, variable=var, bg=C_CARD, fg=C_TEXT,
                           activebackground=C_CARD, font=('Microsoft YaHei UI', 9),
                           anchor='w').grid(row=i // 2, column=i % 2, sticky='w', padx=(0, 20), pady=2)

        # 第 3 步：开始打包 + 进度
        card3 = rounded_card(work)
        card3.pack(fill='x', pady=(0, 10))
        tk.Label(card3, text='第 3 步 · 开始打包', bg=C_CARD, fg=C_TEXT,
                 font=('Microsoft YaHei UI', 11, 'bold')).pack(anchor='w', padx=16, pady=(12, 6))
        act = tk.Frame(card3, bg=C_CARD)
        act.pack(fill='x', padx=16, pady=(0, 8))
        self.btn_start = BlueButton(act, text='▶ 开始打包', primary=True, command=self.run)
        self.btn_start.pack(side='left', padx=(0, 8))
        self.btn_preview = BlueButton(act, text='先试试（不生成文件）', command=self.dryrun)
        self.btn_preview.pack(side='left', padx=6)
        self.btn_stop = BlueButton(act, text='■ 停止', command=self.cancel, state='disabled')
        self.btn_stop.pack(side='left', padx=6)
        self.timing = tk.Label(act, text='就绪', bg=C_CARD, fg=C_SUB,
                               font=('Microsoft YaHei UI', 9))
        self.timing.pack(side='right')
        self.pbar = ttk.Progressbar(card3, mode='determinate', maximum=100)
        self.pbar.pack(fill='x', padx=16, pady=(0, 6))
        stat = tk.Frame(card3, bg=C_CARD)
        stat.pack(fill='x', padx=16, pady=(0, 10))
        self.stat_vars = {}
        for key, label, color in [('done', '完成', C_GREEN), ('skip', '跳过', C_SUB),
                                  ('fail', '失败', C_RED), ('warn', '需确认', C_AMBER)]:
            box = tk.Frame(stat, bg='#F8FAFC', highlightthickness=1, highlightbackground=C_BORDER)
            box.pack(side='left', fill='x', expand=True, padx=(0, 8))
            v = tk.StringVar(value='0')
            self.stat_vars[key] = v
            tk.Label(box, textvariable=v, bg='#F8FAFC', fg=color,
                     font=('Microsoft YaHei UI', 13, 'bold')).pack(pady=(4, 0))
            tk.Label(box, text=label, bg='#F8FAFC', fg=C_SUB,
                     font=('Microsoft YaHei UI', 8)).pack(pady=(0, 4))

        # 第 4 步：日志与结果
        card4 = rounded_card(work)
        card4.pack(fill='both', expand=True)
        tk.Label(card4, text='第 4 步 · 打包过程与结果', bg=C_CARD, fg=C_TEXT,
                 font=('Microsoft YaHei UI', 11, 'bold')).pack(anchor='w', padx=16, pady=(10, 4))
        self.log = tk.Text(card4, height=6, bg=C_LOG_BG, fg=C_LOG_FG,
                           font=('Consolas', 9), wrap='word', state='disabled', relief='flat')
        self.log.pack(fill='both', expand=True, padx=16, pady=(0, 6))
        bottom = tk.Frame(card4, bg=C_CARD)
        bottom.pack(fill='x', padx=16, pady=(0, 10))
        self.btn_out = BlueButton(bottom, text='打开打包好的文件', command=self.open_output)
        self.btn_out.pack(side='left', padx=(0, 8))
        tk.Label(bottom, text='提示：打包完成后，建议在 KeyShot 中打开确认一下效果。',
                 bg=C_CARD, fg=C_SUB, font=('Microsoft YaHei UI', 8)).pack(side='right')

    def highlight_nav(self, idx):
        for i, btn in self.nav_buttons.items():
            btn.configure(bg=C_SIDE_ACTIVE if i == idx else C_SIDE,
                          fg='#FFFFFF' if i == idx else '#CBD5E1')

    def log_line(self, text):
        self.log.configure(state='normal')
        self.log.insert('end', str(text))
        self.log.see('end')
        self.log.configure(state='disabled')

    def toggle_topmost(self):
        self.topmost = not self.topmost
        self.root.attributes('-topmost', self.topmost)
        self.top_btn.configure(text='↥ 已置顶' if self.topmost else '↥ 置顶',
                               bg=C_BLUE if self.topmost else '#163A66')

    # ------------------------- 输入 -------------------------
    def set_input(self, raw):
        p = Path(raw)
        if not p.exists():
            return
        self._clear_pick_list()
        self.var_in.set(str(p))
        if not self.var_assets.get():
            a = auto_detect_assets(str(p))
            if a:
                self.var_assets.set(a)
                self.log_line('\n自动找到贴图文件夹：%s\n' % a)
        self.highlight_nav(0)

    def on_drop(self, paths):
        if paths:
            self.set_input(paths[0])
            if len(paths) > 1:
                self.log_line('\n一次只能打包一个，已取拖进来的第一个；'
                              '想批量打包，请把整个文件夹拖进来。\n')

    def pick_file(self):
        p = filedialog.askopenfilename(title='选择要打包的 .bip 文件',
                                       filetypes=[('BIP 文件', '*.bip'), ('所有文件', '*.*')])
        if p:
            self.set_input(p)

    def pick_dir(self):
        p = filedialog.askdirectory(title='选择装 .bip 文件的文件夹')
        if p:
            self.set_input(p)

    def pick_root_select(self):
        """选一个根目录，列出里面所有 .bip 供勾选（默认全选）。"""
        p = filedialog.askdirectory(title='选一个文件夹，再挑里面要打包的 .bip')
        if p:
            self.load_root_bips(p)

    def load_root_bips(self, root_dir):
        """扫描根目录（含子文件夹）里的 BIP，建立勾选清单，默认全勾。"""
        root = Path(root_dir)
        if not root.is_dir():
            return
        try:
            scenes = core.collect_bip_files(root)
        except Exception as exc:
            messagebox.showinfo('这个文件夹里没有 BIP 文件',
                                '没找到可以打包的 .bip 文件：%s' % exc, parent=self.root)
            return
        self.set_input(str(root))
        # 清空旧清单
        for w in self.pick_inner.winfo_children():
            w.destroy()
        self.bip_vars = []
        self.bip_rows = {}
        for path in scenes:
            var = tk.BooleanVar(value=True)
            try:
                shown = str(path.relative_to(root))
            except ValueError:
                shown = path.name
            row = tk.Checkbutton(self.pick_inner, text=shown, variable=var,
                                 bg='#F8FAFC', fg=C_TEXT, activebackground='#F8FAFC',
                                 font=('Microsoft YaHei UI', 9), anchor='w', justify='left',
                                 command=self._update_sel_count)
            row.pack(fill='x', padx=4, pady=1)
            self.bip_vars.append((path, var))
        self.selected_bips = [str(p) for p in scenes]
        self.pick_frame.pack(fill='x', padx=16, pady=(0, 10))
        self.pick_canvas.yview_moveto(0)
        self._update_sel_count()
        self.log_line('\n已列出文件夹里的 %d 个 BIP，默认全选；去掉不想打的勾即可。\n' % len(scenes))

    def _update_sel_count(self):
        n = sum(1 for _, v in self.bip_vars if v.get())
        self.sel_count.configure(text='已选 %d / %d 个' % (n, len(self.bip_vars)))

    def _set_all_bips(self, value):
        for _, v in self.bip_vars:
            v.set(value)
        self._update_sel_count()

    def _hide_pick_list(self):
        self.pick_frame.pack_forget()
        self.selected_bips = None

    def _clear_pick_list(self):
        """改用单文件/普通文件夹输入时，收起清单并回到原来的单输入逻辑。"""
        if self.selected_bips is not None:
            self.pick_frame.pack_forget()
        self.selected_bips = None

    def pick_assets(self):
        p = filedialog.askdirectory(title='选择贴图文件夹（一般是 KS）')
        if p:
            self.var_assets.set(p)

    def pick_out(self):
        p = filedialog.askdirectory(title='选择打包好保存到哪个文件夹')
        if p:
            self.var_out.set(p)

    def refresh_scan_count(self):
        src = self.var_in.get().strip()
        if not src or not Path(src).exists():
            self.scan_count.configure(text='')
            return
        try:
            scenes = core.collect_bip_files(Path(src))
            self.scan_count.configure(text='找到 %d 个要打包的文件' % len(scenes))
        except Exception:
            self.scan_count.configure(text='')

    # ------------------------- 执行 -------------------------
    def build_argv(self, dry=False):
        src = self.var_in.get().strip()
        if not src:
            messagebox.showwarning('还没选文件', '请先选择或拖入 .bip 文件，或所在的文件夹', parent=self.root)
            return None
        if not Path(src).exists():
            messagebox.showerror('找不到这个位置', '找不到这个文件或文件夹：%s' % src, parent=self.root)
            return None
        assets = self.var_assets.get().strip()
        if not assets:
            assets = auto_detect_assets(src)
            if assets:
                self.var_assets.set(assets)
                self.log_line('\n自动找到贴图文件夹：%s\n' % assets)
        argv = ['-i', src]
        if self.var_out.get().strip():
            argv += ['-o', self.var_out.get().strip()]
        if assets:
            argv += ['-a', assets]
        if self.var_mode.get() == 'group':
            argv += ['--mode', 'group']
        if self.var_overwrite.get():
            argv.append('--overwrite')
        if self.var_nocompress.get():
            argv.append('--no-compress')
        if self.var_noscan.get():
            argv.append('--no-scan')
        if self.var_strict.get():
            argv.append('--strict')
        if self.var_include_all.get():
            argv.append('--include-all')
        if self.var_include_src.get():
            argv.append('--include-source-dir')
        if dry:
            argv.append('--dry-run')
        return argv

    def build_jobs(self, dry=False):
        """返回要依次执行的 argv 列表。清单模式按勾选的 BIP 逐个打包，否则走原单输入。"""
        if self.selected_bips is None:
            argv = self.build_argv(dry=dry)
            return [argv] if argv else None
        picked = [str(p) for p, v in self.bip_vars if v.get()]
        if not picked:
            messagebox.showwarning('还没勾选文件', '请至少勾上一个要打包的 .bip 文件', parent=self.root)
            return None
        src = self.var_in.get().strip()
        assets = self.var_assets.get().strip()
        if not assets:
            assets = auto_detect_assets(src)
            if assets:
                self.var_assets.set(assets)
                self.log_line('\n自动找到贴图文件夹：%s\n' % assets)
        jobs = []
        for one in picked:
            argv = ['-i', one]
            if self.var_out.get().strip():
                argv += ['-o', self.var_out.get().strip()]
            if assets:
                argv += ['-a', assets]
            if self.var_mode.get() == 'group':
                argv += ['--mode', 'group']
            if self.var_overwrite.get():
                argv.append('--overwrite')
            if self.var_nocompress.get():
                argv.append('--no-compress')
            if self.var_noscan.get():
                argv.append('--no-scan')
            if self.var_strict.get():
                argv.append('--strict')
            if self.var_include_all.get():
                argv.append('--include-all')
            if self.var_include_src.get():
                argv.append('--include-source-dir')
            if dry:
                argv.append('--dry-run')
            jobs.append(argv)
        return jobs

    def _set_running(self, running):
        self._running = running
        state = 'disabled' if running else 'normal'
        self.btn_start.configure(state=state)
        self.btn_preview.configure(state=state)
        self.btn_add.configure(state=state)
        self.btn_dir.configure(state=state)
        self.btn_pick.configure(state=state)
        self.btn_stop.configure(state='normal' if running else 'disabled')
        if not running:
            try:
                self.pbar.stop()
            except Exception:
                pass
            self.pbar.configure(mode='determinate', value=0)
            self.timing.configure(text='就绪')
        else:
            for v in self.stat_vars.values():
                v.set('0')

    def _on_progress(self, label, done, total):
        self._prog_queue.put((label, done, total))

    def drain_log(self):
        chunks = []
        try:
            while True:
                chunks.append(self._log_queue.get_nowait())
        except queue.Empty:
            pass
        if chunks:
            self.log_line(''.join(chunks))
        self.root.after(80, self.drain_log)

    def drain_progress(self):
        latest = None
        try:
            while True:
                latest = self._prog_queue.get_nowait()
        except queue.Empty:
            pass
        if latest is not None and self._running:
            label, done, total = latest
            if total > 0:
                if str(self.pbar.cget('mode')) != 'determinate':
                    self.pbar.stop()
                    self.pbar.configure(mode='determinate')
                self.pbar.configure(maximum=total, value=done)
                self.timing.configure(text='%s（%d%%）' % (label, done * 100 // total))
            else:
                if str(self.pbar.cget('mode')) != 'indeterminate':
                    self.pbar.configure(mode='indeterminate')
                    self.pbar.start(60)
                self.timing.configure(text=label)
            if self._cancel.is_set():
                self.timing.configure(text='正在取消…')
        self.root.after(80, self.drain_progress)

    def drain_finished(self):
        try:
            info = self._finished_queue.get_nowait()
        except queue.Empty:
            pass
        else:
            self._set_running(False)
            for k, v in info.get('stats', {}).items():
                if k in self.stat_vars:
                    self.stat_vars[k].set(str(v))
            self.timing.configure(text=info.get('status', '就绪'))
            if self._closing:
                self.root.destroy()
                return
        self.root.after(80, self.drain_finished)

    def _start(self, jobs):
        old_stdout = sys.stdout
        sys.stdout = Redirector(self)
        status, stats = '没成功，请看下方记录', {}
        try:
            t0 = time.monotonic()
            total = len(jobs)
            agg = {'done': 0, 'skip': 0, 'fail': 0, 'warn': 0}
            rc_final = 0
            pat = re.compile(r'完成\s*(\d+)[，,]\s*跳过\s*(\d+)[，,]\s*失败\s*(\d+)[，,]\s*资源/清单待核对\s*(\d+)')
            for idx, argv in enumerate(jobs, 1):
                if self._cancel.is_set():
                    rc_final = 130
                    break
                mark = len(self._log_lines_snapshot)
                if total > 1:
                    self._log_queue.put('\n>>> 第 %d / %d 个：%s\n' % (idx, total, Path(argv[1]).name))

                def make_progress(i, n):
                    def cb(label, done, tot):
                        self._on_progress('(%d/%d) %s' % (i, n, label) if n > 1 else label, done, tot)
                    return cb

                rc = core.main(argv, progress=make_progress(idx, total), cancel=self._cancel.is_set)
                # 从核心输出的汇总行解析本次统计（不改动核心，仅读取）
                for m in pat.finditer('\n'.join(self._log_lines_snapshot[mark:])):
                    agg['done'] += int(m.group(1))
                    agg['skip'] += int(m.group(2))
                    agg['fail'] += int(m.group(3))
                    agg['warn'] += int(m.group(4))
                if rc == 130:
                    rc_final = 130
                    break
                elif rc == 2:
                    if rc_final != 1:
                        rc_final = 2
                elif rc:
                    rc_final = 1
            elapsed = time.monotonic() - t0
            stats = {k: str(v) for k, v in agg.items()}
            rc = rc_final
            if rc == 130:
                status = '已取消 · %.1f 秒' % elapsed
                self._log_queue.put('\n⏹ 已取消；已完成的包保留，当前未完成包已丢弃\n')
            elif rc == 2:
                status = '完成（有贴图需确认）· %.1f 秒' % elapsed
                self._log_queue.put('\n⚠ 打包完成，但有贴图没找到，详见下方记录\n')
            elif rc:
                status = '失败 · %.1f 秒' % elapsed
                self._log_queue.put('\n⚠ 有文件没打包成功，详见下方记录\n')
            else:
                status = ('检查完成 · %.1f 秒' if '--dry-run' in jobs[0] else '完成 · %.1f 秒') % elapsed
                self._log_queue.put('\n✓ 打包结束；数量和结果见上方记录，建议再用 KeyShot 打开确认效果\n')
        except Exception as error:
            status = '出错了，见下方记录'
            self._log_queue.put('\n出错：%s\n' % error)
        finally:
            sys.stdout = old_stdout
            self._finished_queue.put({'status': status, 'stats': stats})

    def _launch(self, dry=False):
        if self._running:
            return
        jobs = self.build_jobs(dry=dry)
        if not jobs:
            return
        self._cancel.clear()
        self._log_lines_snapshot = []
        # 备份 log()，同步记录本次输出行用于统计解析（不改核心文件）
        self._orig_log = core.log
        app = self

        def tap(message=''):
            app._log_lines_snapshot.append(str(message))
            return app._orig_log(message)

        core.log = tap
        self._set_running(True)
        self.start_time = time.monotonic()
        self.highlight_nav(2)
        self.log_line('\n--- 开始任务 %s ---\n' % time.strftime('%H:%M:%S'))

        def worker():
            try:
                self._start(jobs)
            finally:
                core.log = self._orig_log
        threading.Thread(target=worker, daemon=True).start()

    def run(self):
        self._launch(dry=False)

    def dryrun(self):
        self._launch(dry=True)

    def cancel(self):
        if self._running and not self._cancel.is_set():
            self._cancel.set()
            self.btn_stop.configure(state='disabled')
            self.log_line('\n正在停止，并清理没打完的临时文件…\n')

    def close(self):
        if self._running:
            self._closing = True
            self.cancel()
        else:
            self.root.destroy()

    def open_output(self):
        out = self.var_out.get().strip()
        if out and os.path.isdir(out):
            os.startfile(out)
            return
        src = self.var_in.get().strip()
        if os.path.isfile(src):
            os.startfile(str(Path(src).parent))
        elif os.path.isdir(src):
            os.startfile(src)
        else:
            messagebox.showinfo('提示', '请先选要打包的文件，或打包好保存的位置', parent=self.root)


def main():
    enable_dpi()
    mutex = single_instance()
    if mutex is None:
        return
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
