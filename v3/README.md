# 炮王 KS 渲染一键打包器 v3.0（源码）

v3.0 全面改用 **KeyShot 官方桌面脚本接口**原生打包，取代 v2.5 的「扫描候选字符串 + ZIP 改扩展名」方案。

- 核心接口：`lux.openFile()` / `lux.getSceneInfo()` / `lux.hasContents()` / `lux.getExternalFiles()` / `lux.savePackage()`
- 执行方式：`keyshot.exe -script`，独立子进程，不干扰用户已打开的 KeyShot 工作场景
- 不修改、不删除任何原始 BIP、贴图、HDR、PSD 资源

## 文件说明

| 文件 | 作用 |
| --- | --- |
| `packer3.py` | 图形界面与事件调度（炮王蓝白品牌视觉、拖拽、版本切换、进度/日志） |
| `core3.py` | 批次调度、CRC 与资源完整性校验、原子替换、断点续打、报告生成 |
| `native3.py` | 注入 KeyShot `-script` 执行的原生打包脚本 |
| `ksp.ico` | 原版蓝色方块图标 |
| `KSP3.spec` / `version_info.txt` / `build.ps1` / `requirements-build.txt` | PyInstaller 构建配置 |
| `test_core.py` / `real_accept.py` / `robust_accept.py` / `smoke_gui.py` / `exe_smoke.py` / `ks_render_check.py` | 回归与验收脚本 |
| `evidence/bip.png` / `evidence/ksp.png` | 原始 BIP 与生成 KSP 的 KeyShot 渲染对照图（像素级一致） |
| `使用说明.txt` / `版本更新说明.txt` / `最终验收报告.txt` | 用户文档与验收证据 |

## 构建

```powershell
python -m pip install -r requirements-build.txt
python -m PyInstaller --noconfirm --clean KSP3.spec --distpath dist3 --workpath build3
```

产物：`dist3/KSP3.exe`（单文件，Windows 双击即用，无需安装 Python）。

## 安全与校验机制

- 先写唯一临时 `.ks-*.ksp`，确认加载场景与输入文件完全一致、场景非空、对象数 > 0
- 完整读取与 CRC 校验、包内 BIP 核对、KeyShot 外部资源引用逐条核对
- 多路径同名资源按真实路径与内容 SHA-256 核对，不隐藏警告、不允许假成功
- 校验通过后才原子替换正式文件；异常、取消、失败、超时均保护原有文件并清理临时文件
- 磁盘剩余空间预检与运行中保护、单文件超时保护、断点续打与失败重试

## 验收结果（2026-12-22）

基于真实电商样本 `NTT162-63-主图.bip`、KeyShot Studio 2024.3：

- 真实打包：919,794,949 字节 KSP、27 成员、27 外部资源引用、81.1 秒、CRC 通过，源 BIP SHA-256 未变化
- 多路径同名（黑猫.psd、金属之神.hdr、祖传法线贴图.jpg）经真实路径与内容哈希核对均为内容一致
- KeyShot 打开 KSP 与原始 BIP 的 320×320 渲染对照：102,400 像素零差异，见 `evidence/`
- 中途停止保护旧包、临时文件清理、续打/重试均通过

详见 `最终验收报告.txt`。CRC 与渲染对照通过仅代表所测样本与本机环境；其他场景或跨电脑交付仍建议在目标 KeyShot 中复核。
