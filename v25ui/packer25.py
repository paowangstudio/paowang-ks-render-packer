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
        tk.Label(header, text='免开 KeyShot · 后台直接打包 · 本地处理', bg=C_HEADER,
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
        tk.Label(side, text='工作流', bg=C_SIDE, fg='#94A3B8',
                 font=('Microsoft YaHei UI', 9, 'bold')).pack(anchor='w', padx=18, pady=(20, 10))
        for idx, text in enumerate(['1  选择或拖入 BIP', '2  确认资源与输出',
                                    '3  开始打包', '4  结果与验收']):
            btn = tk.Label(side, text=text, bg=C_SIDE, fg='#CBD5E1',
                           font=('Microsoft YaHei UI', 10), anchor='w', padx=18, pady=10,
                           cursor='hand2')
            btn.pack(fill='x')
            btn.bind('<Button-1>', lambda e, i=idx: self.highlight_nav(i))
            self.nav_buttons[idx] = btn
        self.highlight_nav(0)
        tk.Frame(side, bg='#1E3A5F', height=1).pack(fill='x', padx=14, pady=18)
        tk.Label(side, text='无需安装或打开 KeyShot\n扫描候选资源 + 后台打包\n\n不修改原始 BIP / 贴图\n失败保护原有 KSP',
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
        tk.Label(head1, text='第 1 步 · 选择或拖入 BIP 场景', bg=C_CARD, fg=C_TEXT,
                 font=('Microsoft YaHei UI', 11, 'bold')).pack(side='left')
        tk.Label(head1, text='支持单个 BIP 或整个文件夹；可直接拖入窗口', bg=C_CARD,
                 fg=C_SUB, font=('Microsoft YaHei UI', 9)).pack(side='left', padx=12)
        tools = tk.Frame(card1, bg=C_CARD)
        tools.pack(fill='x', padx=16, pady=(0, 8))
        self.btn_add = BlueButton(tools, text='选择文件', command=self.pick_file)
        self.btn_add.pack(side='left', padx=(0, 6))
        self.btn_dir = BlueButton(tools, text='选择目录', command=self.pick_dir)
        self.btn_dir.pack(side='left', padx=6)
        self.scan_count = tk.Label(tools, text='', bg=C_CARD, fg=C_BLUE,
                                   font=('Microsoft YaHei UI', 9))
        self.scan_count.pack(side='right')
        self.var_in = tk.StringVar()
        row = tk.Frame(card1, bg=C_CARD)
        row.pack(fill='x', padx=16, pady=(0, 12))
        tk.Entry(row, textvariable=self.var_in, font=('Microsoft YaHei UI', 9)).pack(
            side='left', fill='x', expand=True)
        self.var_in.trace_add('write', lambda *a: self.refresh_scan_count())
        self.hint1 = tk.Label(card1, text='拖入或选择后会自动识别附近的贴图目录（一般为 KS 文件夹）',
                              bg=C_CARD, fg=C_SUB, font=('Microsoft YaHei UI', 8),
                              anchor='w', padx=16)
        self.hint1.pack(fill='x', pady=(0, 10))

        # 第 2 步：资源和输出设置
        card2 = rounded_card(work)
        card2.pack(fill='x', pady=(0, 10))
        tk.Label(card2, text='第 2 步 · 资源、输出与打包设置', bg=C_CARD, fg=C_TEXT,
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
        tk.Radiobutton(grid, text='每个 BIP 单独一个 KSP（推荐）', variable=self.var_mode,
                       value='each', bg=C_CARD, fg=C_TEXT,
                       font=('Microsoft YaHei UI', 9)).grid(row=2, column=1, sticky='w', pady=2)
        tk.Radiobutton(grid, text='全部合并成一个 KSP', variable=self.var_mode,
                       value='group', bg=C_CARD, fg=C_TEXT,
                       font=('Microsoft YaHei UI', 9)).grid(row=3, column=1, sticky='w', pady=2)
        for r, text in enumerate(['贴图/资源目录（留空自动识别）', 'KSP 输出目录（留空=BIP 旁）',
                                  '打包模式', '']):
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
            ('覆盖已存在的 KSP', self.var_overwrite),
            ('不压缩（更快，文件更大）', self.var_nocompress),
            ('不自动收集贴图（只打包 BIP）', self.var_noscan),
            ('严格模式：有未解决候选引用时不生成', self.var_strict),
            ('收集资源目录内全部贴图', self.var_include_all),
            ('加入 BIP 同级贴图', self.var_include_src),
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
        self.btn_preview = BlueButton(act, text='仅预览', command=self.dryrun)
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
                                  ('fail', '失败', C_RED), ('warn', '待核对', C_AMBER)]:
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
        tk.Label(card4, text='第 4 步 · 运行日志与验收结果', bg=C_CARD, fg=C_TEXT,
                 font=('Microsoft YaHei UI', 11, 'bold')).pack(anchor='w', padx=16, pady=(10, 4))
        self.log = tk.Text(card4, height=6, bg=C_LOG_BG, fg=C_LOG_FG,
                           font=('Consolas', 9), wrap='word', state='disabled', relief='flat')
        self.log.pack(fill='both', expand=True, padx=16, pady=(0, 6))
        bottom = tk.Frame(card4, bg=C_CARD)
        bottom.pack(fill='x', padx=16, pady=(0, 10))
        self.btn_out = BlueButton(bottom, text='打开输出目录', command=self.open_output)
        self.btn_out.pack(side='left', padx=(0, 8))
        tk.Label(bottom, text='提示：扫描为启发式分析，交付前请在 KeyShot 中打开 KSP 复核渲染。',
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
        self.var_in.set(str(p))
        if not self.var_assets.get():
            a = auto_detect_assets(str(p))
            if a:
                self.var_assets.set(a)
                self.log_line('\n自动识别到贴图目录：%s\n' % a)
        self.highlight_nav(0)

    def on_drop(self, paths):
        if paths:
            self.set_input(paths[0])
            if len(paths) > 1:
                self.log_line('\n已拖入多个路径，v2.5 每次处理一个输入；已取第一个，'
                              '如需批量请直接拖入所在文件夹。\n')

    def pick_file(self):
        p = filedialog.askopenfilename(title='选择 .bip 文件',
                                       filetypes=[('BIP 文件', '*.bip'), ('所有文件', '*.*')])
        if p:
            self.set_input(p)

    def pick_dir(self):
        p = filedialog.askdirectory(title='选择包含 .bip 的目录')
        if p:
            self.set_input(p)

    def pick_assets(self):
        p = filedialog.askdirectory(title='选择贴图/资源目录（KS）')
        if p:
            self.var_assets.set(p)

    def pick_out(self):
        p = filedialog.askdirectory(title='选择 KSP 输出目录')
        if p:
            self.var_out.set(p)

    def refresh_scan_count(self):
        src = self.var_in.get().strip()
        if not src or not Path(src).exists():
            self.scan_count.configure(text='')
            return
        try:
            scenes = core.collect_bip_files(Path(src))
            self.scan_count.configure(text='已识别 %d 个 BIP 场景' % len(scenes))
        except Exception:
            self.scan_count.configure(text='')

    # ------------------------- 执行 -------------------------
    def build_argv(self, dry=False):
        src = self.var_in.get().strip()
        if not src:
            messagebox.showwarning('缺少输入', '请先选择或拖入 .bip 文件或所在目录', parent=self.root)
            return None
        if not Path(src).exists():
            messagebox.showerror('路径不存在', '输入路径不存在：%s' % src, parent=self.root)
            return None
        assets = self.var_assets.get().strip()
        if not assets:
            assets = auto_detect_assets(src)
            if assets:
                self.var_assets.set(assets)
                self.log_line('\n自动识别到贴图目录：%s\n' % assets)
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

    def _set_running(self, running):
        self._running = running
        state = 'disabled' if running else 'normal'
        self.btn_start.configure(state=state)
        self.btn_preview.configure(state=state)
        self.btn_add.configure(state=state)
        self.btn_dir.configure(state=state)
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

    def _start(self, argv):
        old_stdout = sys.stdout
        sys.stdout = Redirector(self)
        status, stats = '失败，见日志', {}
        try:
            t0 = time.monotonic()
            rc = core.main(argv, progress=self._on_progress, cancel=self._cancel.is_set)
            elapsed = time.monotonic() - t0
            # 从核心输出的汇总行解析统计（不改动核心，仅读取）
            m = re.search(r'完成\s*(\d+)[，,]\s*跳过\s*(\d+)[，,]\s*失败\s*(\d+)[，,]\s*资源/清单待核对\s*(\d+)',
                          '\n'.join(self._log_lines_snapshot))
            if m:
                stats = {'done': m.group(1), 'skip': m.group(2),
                         'fail': m.group(3), 'warn': m.group(4)}
            if rc == 130:
                status = '已取消 · %.1f 秒' % elapsed
                self._log_queue.put('\n⏹ 已取消；已完成的包保留，当前未完成包已丢弃\n')
            elif rc == 2:
                status = '完成（有资源待核对）· %.1f 秒' % elapsed
                self._log_queue.put('\n⚠ 完成，但有资源/清单待核对，详情见日志\n')
            elif rc:
                status = '失败 · %.1f 秒' % elapsed
                self._log_queue.put('\n⚠ 打包未全部成功，退出码 %d（详情见上方日志）\n' % rc)
            else:
                status = ('预览完成 · %.1f 秒' if '--dry-run' in argv else '完成 · %.1f 秒') % elapsed
                self._log_queue.put('\n✓ 任务结束；生成/跳过数量见上方日志，材质仍需在 KeyShot 核对\n')
        except Exception as error:
            status = '异常，见日志'
            self._log_queue.put('\n出错：%s\n' % error)
        finally:
            sys.stdout = old_stdout
            self._finished_queue.put({'status': status, 'stats': stats})

    def _launch(self, dry=False):
        if self._running:
            return
        argv = self.build_argv(dry=dry)
        if not argv:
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
                self._start(argv)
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
            self.log_line('\n已请求取消，正在停止并清理临时文件…\n')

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
            messagebox.showinfo('提示', '请先选择 BIP 文件或输出目录', parent=self.root)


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
