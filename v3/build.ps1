$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$py = 'C:\Users\Administrator\AppData\Local\Programs\Python\Python313\python.exe'
& $py -m PyInstaller --noconfirm --clean KSP3.spec --distpath dist3 --workpath build3 2>&1 | Tee-Object -FilePath build3.log
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Get-Item -LiteralPath (Join-Path $PSScriptRoot 'dist3\KSP3.exe') | Select-Object FullName, Length, LastWriteTime
