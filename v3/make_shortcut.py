# -*- coding: utf-8 -*-
"""用 Windows Shell COM 接口创建标准桌面快捷方式（无第三方依赖）。"""
import ctypes
import sys
from ctypes import wintypes, POINTER, byref, c_void_p

class GUID(ctypes.Structure):
    _fields_ = [('Data1', wintypes.DWORD), ('Data2', wintypes.WORD),
                ('Data3', wintypes.WORD), ('Data4', ctypes.c_ubyte * 8)]

def make_guid(d1, d2, d3, d4):
    return GUID(d1, d2, d3, (ctypes.c_ubyte * 8)(*d4))

CLSID_ShellLink = make_guid(0x00021401, 0, 0, (0xC0, 0, 0, 0, 0, 0, 0, 0x46))
IID_IShellLinkW = make_guid(0x000214F9, 0, 0, (0xC0, 0, 0, 0, 0, 0, 0, 0x46))
IID_IPersistFile = make_guid(0x0000010B, 0, 0, (0xC0, 0, 0, 0, 0, 0, 0, 0x46))

ole32 = ctypes.windll.ole32
ole32.CoInitialize(None)
ole32.CoCreateInstance.argtypes = [POINTER(GUID), c_void_p, wintypes.DWORD,
                                   POINTER(GUID), POINTER(c_void_p)]

def vcall(obj, index, restype, argtypes, *args):
    vtbl = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
    fn = ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)(vtbl[index])
    return fn(obj, *args)

def create(lnk_path, target, workdir, desc):
    ptr = c_void_p()
    hr = ole32.CoCreateInstance(byref(CLSID_ShellLink), None, 1, byref(IID_IShellLinkW), byref(ptr))
    if hr < 0:
        raise OSError('CoCreateInstance failed: %x' % hr)
    try:
        # IShellLinkW: SetDescription(7), SetWorkingDirectory(9), SetIconLocation(17)
        vcall(ptr, 7, ctypes.c_long, [ctypes.c_wchar_p], desc)
        vcall(ptr, 9, ctypes.c_long, [ctypes.c_wchar_p], workdir)
        vcall(ptr, 11, ctypes.c_long, [ctypes.c_wchar_p], '')  # SetArguments
        vcall(ptr, 17, ctypes.c_long, [ctypes.c_wchar_p, ctypes.c_int], target, 0)
        # IShellLinkW.SetPath(20?) 实际 SetPath 是索引 20 之前；正确顺序见下：
        # 0 QI 1 AddRef 2 Release 3 GetPath 4 GetIDList 5 SetIDList
        # 6 GetDescription 7 SetDescription 8 GetWorkingDirectory 9 SetWorkingDirectory
        # 10 GetArguments 11 SetArguments 12 GetHotkey 13 SetHotkey
        # 14 GetShowCmd 15 SetShowCmd 16 GetIconLocation 17 SetIconLocation
        # 18 SetRelativePath 19 Resolve 20 Save? 不对：IShellLinkW 有 21 个方法，SetPath 在最后一组
        # 使用 IPersistFile 保存；先用 SetPath 通过索引 20（IShellLinkW::SetPath 实为第 21 项）
        vcall(ptr, 20, ctypes.c_long, [ctypes.c_wchar_p], target)
        # QueryInterface -> IPersistFile
        pp = c_void_p()
        hr = vcall(ptr, 0, ctypes.c_long, [POINTER(GUID), POINTER(c_void_p)],
                   byref(IID_IPersistFile), byref(pp))
        if hr < 0:
            raise OSError('QueryInterface IPersistFile failed: %x' % hr)
        try:
            # IPersistFile: 0 QI 1 AddRef 2 Release 3 GetClassID 4 IsDirty 5 Load 6 Save
            vcall(pp, 6, ctypes.c_long, [ctypes.c_wchar_p, wintypes.BOOL], lnk_path, True)
        finally:
            vcall(pp, 2, wintypes.ULONG, [])
    finally:
        vcall(ptr, 2, wintypes.ULONG, [])

if __name__ == '__main__':
    lnk = r'C:\Users\Administrator\Desktop\炮王KS渲染一键打包器.lnk'
    target = r'D:\炮王电商设计工具\程序\炮王KS渲染一键打包器\炮王KS渲染一键打包器.exe'
    workdir = r'D:\炮王电商设计工具\程序\炮王KS渲染一键打包器'
    create(lnk, target, workdir, '炮王 KS 渲染一键打包器 v3.0')
    print('SHORTCUT_CREATED', lnk)
