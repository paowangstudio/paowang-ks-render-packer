# -*- coding: utf-8 -*-
"""在 KeyShot 内部通过 keyshot.exe -script 执行的原生打包脚本。

由 packer3.py 注入 job 绝对路径后作为临时脚本运行。
所有进度与结果通过 job 目录内的 JSON 文件与宿主进程通信。
只使用 KeyShot 官方脚本接口：lux.openFile / getSceneInfo / hasContents /
getExternalFiles / savePackage，不修改也不删除任何原始 BIP 或资源文件。
"""
import lux
import os
import json
import time
import traceback
from pathlib import Path


def emit(name, value):
    path = job / name
    temp = path.with_name(path.name + '.part')
    temp.write_text(json.dumps(value, ensure_ascii=False, default=str), encoding='utf8')
    os.replace(temp, path)


def stopped():
    return (job / 'stop').exists()


def same_path(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def batch():
    tasks = json.loads((job / 'tasks.json').read_text(encoding='utf8'))
    emit('progress.json', {'index': -1, 'stage': 'KeyShot 已就绪', 'count': len(tasks)})
    for idx, task in enumerate(tasks):
        if stopped():
            break
        source, target = task['source'], task['target']
        result = {'index': idx, 'source': source, 'target': target}
        started = time.monotonic()
        try:
            scene = Path(source)
            if not scene.is_file():
                raise FileNotFoundError(source)
            emit('progress.json', {'index': idx, 'stage': '打开场景', 'name': scene.name, 'count': len(tasks)})
            lux.openFile(source, dontAsk=True)
            info = lux.getSceneInfo() or {}
            # 严格确认加载的确实是指定场景，且场景非空
            if not lux.hasContents():
                raise RuntimeError('KeyShot 报告场景无内容')
            if not info.get('file') or not same_path(info['file'], source):
                raise RuntimeError('加载的场景与输入文件不一致：' + str(info.get('file')))
            if int(info.get('objects', 0)) <= 0:
                raise RuntimeError('场景对象数量为 0')
            result['scene'] = info
            try:
                result['external_files'] = list(lux.getExternalFiles())
            except Exception as exc:
                result['resource_error'] = str(exc)
            # 尝试读取场景树作为对象数量的旁证（某些版本可能无此接口）
            try:
                tree = lux.getSceneTree()
                result['tree'] = str(tree)[:2000]
            except Exception:
                pass
            if stopped():
                break
            emit('progress.json', {'index': idx, 'stage': '写入临时 KSP', 'name': scene.name, 'count': len(tasks)})
            t0 = time.monotonic()
            lux.savePackage(target)
            result['save_seconds'] = round(time.monotonic() - t0, 2)
            out = Path(target)
            if not out.is_file() or out.stat().st_size <= 0:
                raise RuntimeError('KeyShot 未生成有效的临时包')
            result['temp_size'] = out.stat().st_size
            result['saved'] = True
        except Exception:
            result['error'] = traceback.format_exc()
        result['seconds'] = round(time.monotonic() - started, 2)
        emit('progress.json', {'index': idx, 'stage': '完成本机写入', 'name': Path(source).name, 'count': len(tasks)})
        emit('%d.json' % idx, result)


try:
    batch()
except Exception:
    emit('fatal.json', traceback.format_exc())
finally:
    emit('done.json', {'time': time.time()})
