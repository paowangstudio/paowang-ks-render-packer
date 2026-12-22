# 部署 v3.0 正式程序（执行前请确保已完成真实打包与 KeyShot 渲染验收）
$ErrorActionPreference = 'Stop'
$src = 'D:\炮王电商设计工具\开发源码\炮王KS渲染一键打包器'
$prog = 'D:\炮王电商设计工具\程序\炮王KS渲染一键打包器'
$backup = 'D:\炮王电商设计工具\旧版本备份'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$desktop = 'C:\Users\Administrator\Desktop'

New-Item -ItemType Directory -Path $prog -Force | Out-Null
New-Item -ItemType Directory -Path $backup -Force | Out-Null

# 1. 备份旧版桌面官方接口版 EXE（移动到备份目录，不删除）
$oldExe = Join-Path $desktop 'KSP一键打包器.exe'
if (Test-Path -LiteralPath $oldExe) {
    Move-Item -LiteralPath $oldExe -Destination (Join-Path $backup "KSP一键打包器-官方接口版-$stamp.exe")
    Write-Output "备份旧版桌面EXE完成"
}

# 2. 部署正式程序与文档
Copy-Item -LiteralPath (Join-Path $src 'dist3\KSP3.exe') -Destination (Join-Path $prog '炮王KS渲染一键打包器.exe') -Force
Copy-Item -LiteralPath (Join-Path $src 'ksp.ico') -Destination (Join-Path $prog 'ksp.ico') -Force
Copy-Item -LiteralPath (Join-Path $src '使用说明.txt') -Destination (Join-Path $prog '使用说明.txt') -Force
if (Test-Path -LiteralPath (Join-Path $src '版本更新说明.txt')) {
    Copy-Item -LiteralPath (Join-Path $src '版本更新说明.txt') -Destination (Join-Path $prog '版本更新说明.txt') -Force
}

# 3. 桌面只保留一个正式快捷方式
$lnk = Join-Path $desktop '炮王KS渲染一键打包器.lnk'
$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut($lnk)
$s.TargetPath = Join-Path $prog '炮王KS渲染一键打包器.exe'
$s.WorkingDirectory = $prog
$s.IconLocation = Join-Path $prog '炮王KS渲染一键打包器.exe,0'
$s.Description = '炮王 KS 渲染一键打包器 v3.0'
$s.Save()
Write-Output "部署完成：$prog"
Write-Output "快捷方式：$lnk"
