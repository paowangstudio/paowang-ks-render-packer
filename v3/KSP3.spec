# -*- mode: python ; coding: utf-8 -*-
# 所有相对路径均相对于源码目录（build.ps1 会先 Set-Location 到此处）

a = Analysis(
    ['packer3.py'],
    pathex=[],
    binaries=[],
    datas=[('ksp.ico', '.'), ('native3.py', '.'), ('core3.py', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='KSP3',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['ksp.ico'],
    version='version_info.txt',
)
