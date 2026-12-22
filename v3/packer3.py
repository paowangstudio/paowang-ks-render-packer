# -*- coding: utf-8 -*-
"""炮王 KS 渲染一键打包器 v3.0 —— 图形界面入口。"""
import ctypes
import os
import queue
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import core3

APP_TITLE = '炮王 KS 渲染一键打包器'
FULL_TITLE = APP_TITLE + '  v3.0'
ASSETS = Path(__file__).resolve().parent

# 品牌配色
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
    """防止重复启动；若已有实例则激活其窗口并返回 False。"""
    try:
        k32 = ctypes.windll.kernel32
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, ctypes.c_wchar_p]
        k32.CreateMutexW.restype = ctypes.c_void_p
        mutex = k32.CreateMutexW(None, False, 'Local\\PaowangKSP3SingleInstance')
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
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


def rounded_card(parent, bg=C_CARD, border=C_BORDER, radius=12):
    """白色圆角卡片容器。"""
    frame = tk.Frame(parent, bg=bg, highlightthickness=1, highlightbackground=border)
    return frame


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


class App:
    def __init__(self, root):
        self.root = root
        root.title(FULL_TITLE)
        root.iconbitmap(str(ASSETS / 'ksp.ico'))
        root.configure(bg=C_BG)
        root.geometry('1140x920')
        root.minsize(960, 700)
        try:
            scale = root.winfo_fpixels('1i') / 72.0
            root.tk.call('tk', 'scaling', scale)
        except Exception:
            pass
        self.events = queue.Queue()
        self.stop_flag = threading.Event()
        self.started = False
        self.start_time = None
        self.last_summary = None
        self.report_dir = str(core3.HOME)
        self.ks_versions = []
        self.topmost = False
        self.nav_vars = {}
        self.build_ui()
        setup_drag_drop(root, self.on_drop)
        threading.Thread(target=self.load_versions, daemon=True).start()
        argv = sys.argv[1:]
        out = None
        if '--out' in argv:
            i = argv.index('--out')
            if i + 1 < len(argv):
                out = argv[i + 1]
            del argv[i:i + 2]
        cli = [a for a in argv if not a.startswith('--')]
        if out:
            self.folder_var.set(out)
        if cli:
            self.add_paths(cli)
            if '--auto' in sys.argv:
                root.after(1200, self.launch)
        self.poll()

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
        tk.Label(header, text='v3.0', bg='#1D4ED8', fg='#FFFFFF',
                 font=('Segoe UI', 10, 'bold'), padx=8, pady=3).pack(side='left')
        tk.Label(header, text='KeyShot 官方接口 · 原生打包 · 本地处理', bg=C_HEADER,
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
        self.nav_buttons = {}
        for idx, text in enumerate(['1  选择或拖入 BIP', '2  确认文件与输出',
                                    '3  开始打包', '4  结果与验收报告']):
            btn = tk.Label(side, text=text, bg=C_SIDE, fg='#CBD5E1',
                           font=('Microsoft YaHei UI', 10), anchor='w', padx=18, pady=10,
                           cursor='hand2')
            btn.pack(fill='x')
            btn.bind('<Button-1>', lambda e, i=idx: self.highlight_nav(i))
            self.nav_buttons[idx] = btn
        self.highlight_nav(0)
        tk.Frame(side, bg='#1E3A5F', height=1).pack(fill='x', padx=14, pady=18)
        self.ks_info = tk.Label(side, text='正在检测 KeyShot…', bg=C_SIDE, fg='#93C5FD',
                                font=('Microsoft YaHei UI', 9), anchor='w', justify='left',
                                wraplength=160, padx=18)
        self.ks_info.pack(anchor='w', fill='x')
        tk.Label(side, text='\n不修改原始 BIP / 贴图\n打包前后自动校验\n失败保护原有 KSP',
                 bg=C_SIDE, fg='#64748B', font=('Microsoft YaHei UI', 8),
                 anchor='w', justify='left', padx=18).pack(anchor='w', fill='x')

        work = tk.Frame(body, bg=C_BG)
        work.pack(side='left', fill='both', expand=True, padx=16, pady=12)
        self.work = work

        # 第 1 步：选择文件
        card1 = rounded_card(work)
        card1.pack(fill='x', pady=(0, 10))
        head1 = tk.Frame(card1, bg=C_CARD)
        head1.pack(fill='x', padx=16, pady=(12, 6))
        tk.Label(head1, text='第 1 步 · 选择或拖入 BIP 场景', bg=C_CARD, fg=C_TEXT,
                 font=('Microsoft YaHei UI', 11, 'bold')).pack(side='left')
        tk.Label(head1, text='支持单个、批量、整个文件夹递归；可直接拖入窗口', bg=C_CARD,
                 fg=C_SUB, font=('Microsoft YaHei UI', 9)).pack(side='left', padx=12)
        tools = tk.Frame(card1, bg=C_CARD)
        tools.pack(fill='x', padx=16, pady=(0, 8))
        self.btn_add = BlueButton(tools, text='添加场景', command=self.add_files)
        self.btn_add.pack(side='left', padx=(0, 6))
        self.btn_dir = BlueButton(tools, text='添加文件夹', command=self.add_folder)
        self.btn_dir.pack(side='left', padx=6)
        self.btn_remove = BlueButton(tools, text='移除选中', command=self.remove_selected)
        self.btn_remove.pack(side='left', padx=6)
        self.btn_clear = BlueButton(tools, text='清空列表', command=self.clear_list)
        self.btn_clear.pack(side='left', padx=6)
        self.list_count = tk.Label(tools, text='共 0 个文件', bg=C_CARD, fg=C_SUB,
                                   font=('Microsoft YaHei UI', 9))
        self.list_count.pack(side='right')
        cols = ('name', 'size', 'state', 'target')
        self.tree = ttk.Treeview(card1, columns=cols, show='headings', height=5)
        for c, title, w in [('name', '文件名', 300), ('size', '大小', 100),
                            ('state', '状态', 90), ('target', '预计输出位置', 360)]:
            self.tree.heading(c, text=title)
            self.tree.column(c, width=w, anchor='w' if c != 'state' else 'center')
        style = ttk.Style()
        style.configure('Treeview', rowheight=24, font=('Microsoft YaHei UI', 9))
        style.configure('Treeview.Heading', font=('Microsoft YaHei UI', 9, 'bold'))
        sb = ttk.Scrollbar(card1, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side='left', fill='both', expand=True, padx=(16, 0), pady=(0, 10))
        sb.pack(side='left', fill='y', pady=(0, 10), padx=(0, 12))
        self.tree.tag_configure('pass', foreground=C_GREEN)
        self.tree.tag_configure('warn', foreground=C_AMBER)
        self.tree.tag_configure('fail', foreground=C_RED)

        # 第 2 步：输出与设置
        card2 = rounded_card(work)
        card2.pack(fill='x', pady=(0, 10))
        tk.Label(card2, text='第 2 步 · 输出与 KeyShot 设置', bg=C_CARD, fg=C_TEXT,
                 font=('Microsoft YaHei UI', 11, 'bold')).pack(anchor='w', padx=16, pady=(12, 6))
        grid = tk.Frame(card2, bg=C_CARD)
        grid.pack(fill='x', padx=16, pady=(0, 12))
        self.ks_var = tk.StringVar()
        self.folder_var = tk.StringVar()
        self.extra_var = tk.StringVar()
        self.replace_var = tk.StringVar(value='自动编号')
        self.browse_ks = BlueButton(grid, text='…', command=self.pick_ks, padx=8, pady=3)
        self.ks_combo = ttk.Combobox(grid, textvariable=self.ks_var, state='readonly', width=60)
        self.ks_combo.grid(row=0, column=1, sticky='ew', padx=4, pady=3)
        self.browse_ks.grid(row=0, column=2, padx=4)
        tk.Entry(grid, textvariable=self.folder_var, font=('Microsoft YaHei UI', 9)).grid(row=1, column=1, sticky='ew', padx=4, pady=3)
        BlueButton(grid, text='…', command=self.pick_folder, padx=8, pady=3).grid(row=1, column=2, padx=4)
        tk.Entry(grid, textvariable=self.extra_var, font=('Microsoft YaHei UI', 9)).grid(row=2, column=1, sticky='ew', padx=4, pady=3)
        BlueButton(grid, text='…', command=self.pick_extra, padx=8, pady=3).grid(row=2, column=2, padx=4)
        self.replace_combo = ttk.Combobox(grid, textvariable=self.replace_var, state='readonly',
                                          values=('自动编号', '覆盖同名', '跳过同名'), width=18)
        self.replace_combo.grid(row=3, column=1, sticky='w', padx=4, pady=3)
        for r, text in enumerate(['KeyShot 版本', '输出目录（空=原 BIP 旁）', '补充资源目录（可选）', '同名处理']):
            tk.Label(grid, text=text, bg=C_CARD, fg=C_TEXT,
                     font=('Microsoft YaHei UI', 9)).grid(row=r, column=0, sticky='w', pady=3)
        grid.columnconfigure(1, weight=1)

        # 第 3 步：开始打包 + 进度
        card3 = rounded_card(work)
        card3.pack(fill='x', pady=(0, 10))
        tk.Label(card3, text='第 3 步 · 开始打包', bg=C_CARD, fg=C_TEXT,
                 font=('Microsoft YaHei UI', 11, 'bold')).pack(anchor='w', padx=16, pady=(12, 6))
        act = tk.Frame(card3, bg=C_CARD)
        act.pack(fill='x', padx=16, pady=(0, 8))
        self.btn_start = BlueButton(act, text='▶ 开始打包', primary=True, command=self.launch)
        self.btn_start.pack(side='left', padx=(0, 8))
        self.btn_resume = BlueButton(act, text='续打上次 / 重试失败', command=lambda: self.launch(True))
        self.btn_resume.pack(side='left', padx=6)
        self.btn_stop = BlueButton(act, text='■ 停止', command=self.stop_task)
        self.btn_stop.pack(side='left', padx=6)
        self.timing = tk.Label(act, text='就绪', bg=C_CARD, fg=C_SUB,
                               font=('Microsoft YaHei UI', 9))
        self.timing.pack(side='right')
        self.bar = ttk.Progressbar(card3, mode='determinate')
        self.bar.pack(fill='x', padx=16, pady=(0, 6))
        stat = tk.Frame(card3, bg=C_CARD)
        stat.pack(fill='x', padx=16, pady=(0, 10))
        self.stat_vars = {}
        for key, label, color in [('pass', '通过', C_GREEN), ('warn', '待核对', C_AMBER),
                                  ('fail', '失败', C_RED), ('done', '总进度', C_BLUE)]:
            box = tk.Frame(stat, bg='#F8FAFC', highlightthickness=1, highlightbackground=C_BORDER)
            box.pack(side='left', fill='x', expand=True, padx=(0, 8))
            v = tk.StringVar(value='0')
            self.stat_vars[key] = v
            tk.Label(box, textvariable=v, bg='#F8FAFC', fg=color,
                     font=('Microsoft YaHei UI', 13, 'bold')).pack(pady=(4, 0))
            tk.Label(box, text=label, bg='#F8FAFC', fg=C_SUB,
                     font=('Microsoft YaHei UI', 8)).pack(pady=(0, 4))

        # 第 4 步：日志与报告
        card4 = rounded_card(work)
        card4.pack(fill='both', expand=True)
        tk.Label(card4, text='第 4 步 · 运行日志与验收报告', bg=C_CARD, fg=C_TEXT,
                 font=('Microsoft YaHei UI', 11, 'bold')).pack(anchor='w', padx=16, pady=(10, 4))
        self.log = tk.Text(card4, height=6, bg=C_LOG_BG, fg=C_LOG_FG,
                           font=('Consolas', 9), wrap='word', state='disabled', relief='flat')
        self.log.pack(fill='both', expand=True, padx=16, pady=(0, 6))
        bottom = tk.Frame(card4, bg=C_CARD)
        bottom.pack(fill='x', padx=16, pady=(0, 10))
        self.btn_out = BlueButton(bottom, text='打开输出目录', command=self.open_output)
        self.btn_out.pack(side='left', padx=(0, 8))
        self.btn_report = BlueButton(bottom, text='打开验收报告', command=self.open_report)
        self.btn_report.pack(side='left', padx=6)
        self.btn_home = BlueButton(bottom, text='报告存放位置', command=self.open_home)
        self.btn_home.pack(side='left', padx=6)
        tk.Label(bottom, text='提示：CRC 通过仅代表包结构完整，交付前请在 KeyShot 中复核渲染。',
                 bg=C_CARD, fg=C_SUB, font=('Microsoft YaHei UI', 8)).pack(side='right')

    def highlight_nav(self, idx):
        for i, btn in self.nav_buttons.items():
            btn.configure(bg=C_SIDE_ACTIVE if i == idx else C_SIDE,
                          fg='#FFFFFF' if i == idx else '#CBD5E1')

    def log_line(self, text):
        self.log.configure(state='normal')
        self.log.insert('end', str(text) + '\n')
        self.log.see('end')
        self.log.configure(state='disabled')

    # ------------------------- 版本检测 -------------------------
    def load_versions(self):
        versions = core3.detect_keyshot()
        self.ks_versions = versions
        self.root.after(0, self.apply_versions)

    def apply_versions(self):
        if not self.ks_versions:
            self.ks_info.configure(text='未检测到 KeyShot\n请手动选择 keyshot.exe', fg='#FCA5A5')
            return
        labels = [v['name'] for v in self.ks_versions]
        self.ks_combo.configure(values=labels)
        self.ks_combo.current(0)
        self.ks_info.configure(text='已检测到 %d 个版本：\n%s' % (
            len(self.ks_versions), '\n'.join(labels)), fg='#93C5FD')
        self.log_line('检测到 KeyShot：' + '；'.join(
            '%s -> %s' % (v['name'], v['path']) for v in self.ks_versions))

    def current_ks(self):
        label = self.ks_var.get()
        for v in self.ks_versions:
            if v['name'] == label:
                return v['path']
        return label

    def pick_ks(self):
        p = filedialog.askopenfilename(title='选择 keyshot.exe',
                                       filetypes=[('KeyShot', 'keyshot.exe')])
        if p:
            name = Path(p).parent.parent.name + '（手动）'
            self.ks_versions.append({'name': name, 'path': p})
            self.ks_combo.configure(values=[v['name'] for v in self.ks_versions])
            self.ks_var.set(name)
            self.log_line('手动指定 KeyShot：%s -> %s' % (name, p))

    def pick_folder(self):
        p = filedialog.askdirectory(title='选择统一输出目录')
        if p:
            self.folder_var.set(p)

    def pick_extra(self):
        p = filedialog.askdirectory(title='选择补充资源目录')
        if p:
            self.extra_var.set(p)

    # ------------------------- 文件列表 -------------------------
    def add_paths(self, paths):
        added = 0
        known = {self.tree.set(i, 'name') for i in self.tree.get_children()}
        known_full = {self.tree.set(i, 'target') for i in self.tree.get_children()}
        for raw in paths:
            p = Path(raw)
            targets = []
            if p.is_dir():
                targets = sorted(p.rglob('*.bip'))
            elif p.is_file() and p.suffix.lower() == '.bip':
                targets = [p]
            for t in targets:
                t = t.resolve()
                if str(t) in known or str(t) in known_full:
                    continue
                size = t.stat().st_size
                self.tree.insert('', 'end', iid=str(t), values=(
                    t.name, '%.1f MB' % (size / 1024 ** 2), '待打包', str(t.parent)))
                known.add(str(t))
                added += 1
        self.list_count.configure(text='共 %d 个文件' % len(self.tree.get_children()))
        if added:
            self.log_line('已加入 %d 个 BIP 场景' % added)
        if self.started and added:
            self.log_line('任务运行中，新增文件将在下次打包生效')

    def on_drop(self, paths):
        self.add_paths(paths)
        self.highlight_nav(0)

    def add_files(self):
        paths = filedialog.askopenfilenames(title='选择 BIP 场景',
                                            filetypes=[('KeyShot 场景', '*.bip')])
        if paths:
            self.add_paths(paths)

    def add_folder(self):
        p = filedialog.askdirectory(title='选择要递归扫描的文件夹')
        if p:
            self.add_paths([p])

    def remove_selected(self):
        if self.started:
            return
        for iid in self.tree.selection():
            self.tree.delete(iid)
        self.list_count.configure(text='共 %d 个文件' % len(self.tree.get_children()))

    def clear_list(self):
        if self.started:
            return
        self.tree.delete(*self.tree.get_children())
        self.list_count.configure(text='共 0 个文件')

    def on_event(self, event):
        if not event:
            self.started = False
            self.start_time = None
            self.btn_start.configure(state='normal')
            self.btn_resume.configure(state='normal')
            self.btn_stop.configure(state='disabled')
            for b in [self.btn_add, self.btn_dir, self.btn_remove, self.btn_clear]:
                b.configure(state='normal')
            return
        kind = event[0]
        if kind == 'log':
            self.log_line(event[1])
        elif kind == 'total':
            self.bar.configure(maximum=event[1], value=0)
        elif kind == 'progress':
            self.bar.configure(maximum=event[2], value=event[1])
            self.stat_vars['done'].set('%d / %d' % (event[1], event[2]))
        elif kind == 'item':
            iid, state = event[1], event[2]
            if self.tree.exists(iid):
                tag = {'通过': 'pass', '待核对': 'warn', '失败': 'fail',
                       '已通过': 'pass', '已跳过': 'warn'}.get(state, '')
                self.tree.set(iid, 'state', state)
                self.tree.item(iid, tags=(tag,) if tag else ())
                if state == '通过':
                    self.stat_vars['pass'].set(str(int(self.stat_vars['pass'].get()) + 1))
                elif state == '待核对':
                    self.stat_vars['warn'].set(str(int(self.stat_vars['warn'].get()) + 1))
                elif state == '失败':
                    self.stat_vars['fail'].set(str(int(self.stat_vars['fail'].get()) + 1))
        elif kind == 'done':
            self.last_summary = event[1]
            if isinstance(event[1], dict) and 'report_dir' in event[1]:
                self.report_dir = event[1]['report_dir']

    def poll(self):
        while not self.events.empty():
            self.on_event(self.events.get())
        if self.started:
            elapsed = int(time.monotonic() - self.start_time)
            done = self.bar['value']
            total = self.bar['maximum'] or 1
            remain = int(elapsed / max(done, 1) * (total - done)) if done > 0 else 0
            self.timing.configure(text='已用 %d 秒 · 预计剩余 %d 秒' % (elapsed, remain))
        self.root.after(180, self.poll)

    def launch(self, resume=False):
        if self.started:
            return
        history = None
        if resume:
            if not core3.RECORD.exists():
                return messagebox.showinfo('续打', '暂无上次任务记录', parent=self.root)
            previous = core3.read_json(core3.RECORD)
            history = previous.get('history', {})
            self.tree.delete(*self.tree.get_children())
            files = previous.get('files', [])
            self.add_paths(files)
            self.folder_var.set(previous.get('folder', ''))
            self.replace_var.set({'auto': '自动编号', 'overwrite': '覆盖同名', 'skip': '跳过同名'}
                                 .get(previous.get('replace', 'auto'), '自动编号'))
            # 续打/重试只保留非“通过”的项
            if history:
                for iid in list(self.tree.get_children()):
                    old = history.get(iid, {})
                    if old.get('state') == '通过':
                        self.tree.set(iid, 'state', '已通过')
        files = list(self.tree.get_children())
        if not files:
            return messagebox.showinfo('添加场景', '请先选择或拖入 BIP 文件', parent=self.root)
        exe = self.current_ks()
        if not exe or not Path(exe).is_file():
            return messagebox.showerror('KeyShot', '请选择有效的 keyshot.exe', parent=self.root)
        replace = {'自动编号': 'auto', '覆盖同名': 'overwrite', '跳过同名': 'skip'}[self.replace_var.get()]
        extra = [p.strip() for p in self.extra_var.get().split(';') if p.strip()]
        self.events.put(('log', '--- 开始任务 %s ---' % time.strftime('%H:%M:%S')))
        for k in self.stat_vars:
            self.stat_vars[k].set('0')
        self.started = True
        self.start_time = time.monotonic()
        self.stop_flag.clear()
        self.bar.configure(value=0, maximum=len(files))
        self.highlight_nav(2)
        for b in [self.btn_add, self.btn_dir, self.btn_remove, self.btn_clear, self.btn_start, self.btn_resume]:
            b.configure(state='disabled')
        self.btn_stop.configure(state='normal')

        def worker():
            try:
                core3.run_batch(
                    files=files, folder=self.folder_var.get().strip(), exe=exe,
                    replace_mode=replace, extra_dirs=extra, resume=history,
                    stop=self.stop_flag, emit=lambda *a: self.events.put(a))
            except Exception as error:
                self.events.put(('log', '界面任务异常：%s' % error))
                self.events.put(('done', {}))
        threading.Thread(target=worker, daemon=True).start()

    def stop_task(self):
        if self.started:
            self.stop_flag.set()
            self.btn_stop.configure(state='disabled')
            self.events.put(('log', '正在安全停止，等待当前文件校验或清理完成…'))

    def toggle_topmost(self):
        self.topmost = not self.topmost
        self.root.attributes('-topmost', self.topmost)
        self.top_btn.configure(text='↥ 已置顶' if self.topmost else '↥ 置顶',
                               bg='#2563EB' if self.topmost else '#163A66')

    def open_output(self):
        dest = None
        try:
            if core3.RECORD.exists():
                rec = core3.read_json(core3.RECORD)
                for item in reversed(list(rec.get('history', {}).values())):
                    if item.get('state') in ('通过', '待核对') and item.get('dest'):
                        dest = str(Path(item['dest']).parent)
                        break
        except Exception:
            pass
        if not dest:
            files = list(self.tree.get_children())
            dest = self.folder_var.get().strip() or (str(Path(files[0]).parent) if files else '')
        if dest and os.path.isdir(dest):
            os.startfile(dest)
        else:
            self.open_home()

    def open_report(self):
        d = getattr(self, 'report_dir', None)
        if d and os.path.isdir(d):
            os.startfile(d)
        else:
            self.open_home()

    def open_home(self):
        os.startfile(str(core3.HOME))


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
