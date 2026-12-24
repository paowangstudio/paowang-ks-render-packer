# -*- coding: utf-8 -*-
"""KeyShot 实际打开与低分辨率渲染对照验收。

分别打开原始 BIP 与生成的 KSP（KSP 解压到独立目录），用相同参数渲染，
核对场景对象数、资源引用、相机与渲染结果，作为跨电脑可移植性证据。
"""
import lux
import json
import os
import time
import traceback
from pathlib import Path

OUT = Path(r'D:\炮王电商设计工具\开发源码\炮王KS渲染一键打包器-V2.5界面版\_ks_verify25')
OUT.mkdir(parents=True, exist_ok=True)
BIP = r'D:\2026\NTT\NTT151\02- 模型源文件\NTT118R- 副本\NTT162-63-主图.bip'
KSP = r'D:\炮王电商设计工具\临时验收\v25-ui-real\NTT162-63-主图.ksp'
EXTRACT = OUT / 'extracted'
EXTRACT.mkdir(parents=True, exist_ok=True)


def emit(name, value):
    path = OUT / name
    tmp = path.with_suffix('.part')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str), encoding='utf8')
    os.replace(tmp, path)


def low_opts():
    base = lux.getRenderOptions().getDict()
    d = dict(base)
    d['render_mode'] = lux.RENDER_MODE_SAMPLES
    for key in list(d.keys()):
        if key.lower() in ('samples', 'sample_count', 'spp', 'aa_samples', 'samples_per_pixel'):
            d[key] = 16
    try:
        return lux.RenderOptions(dict=d), base
    except Exception:
        return lux.getRenderOptions(), base


def snapshot(label, path, is_package):
    info = {'label': label, 'path': path}
    t0 = time.monotonic()
    try:
        if is_package:
            lux.openPackage(path, resources=str(EXTRACT), dontAsk=True)
        else:
            lux.openFile(path, dontAsk=True)
        info['open_seconds'] = round(time.monotonic() - t0, 2)
        info['scene'] = lux.getSceneInfo()
        info['objects'] = int((info['scene'] or {}).get('objects', 0))
        info['has_contents'] = bool(lux.hasContents())
        try:
            refs = list(lux.getExternalFiles())
            info['external_count'] = len(refs)
            info['external_sample'] = refs[:5]
            info['external_all_under_extract'] = all(
                str(r).replace('/', '\\').casefold().startswith(str(EXTRACT).casefold()) for r in refs)
        except Exception as e:
            info['external_error'] = str(e)
        try:
            info['camera'] = lux.getCamera()
            info['camera_lens'] = lux.getCameraLens()
        except Exception as e:
            info['camera_error'] = str(e)
        opts, base = low_opts()
        info['render_option_keys'] = list(base.keys())
        img = str(OUT / (label + '.png'))
        t1 = time.monotonic()
        try:
            lux.renderImage(img, width=320, height=320, opts=opts)
        except Exception as exc:
            # KeyShot 有时把"去噪仅应用于最终图像"等提示作为异常抛出，
            # 若图片已正确写出则仅记录提示，不视为失败
            info['render_notice'] = str(exc)
        info['render_seconds'] = round(time.monotonic() - t1, 2)
        info['image'] = img
        info['image_size'] = Path(img).stat().st_size if Path(img).is_file() else 0
        info['ok'] = info['image_size'] > 0
    except Exception:
        info['ok'] = False
        info['error'] = traceback.format_exc()
    return info


result = {'started': time.strftime('%Y-%m-%d %H:%M:%S')}
try:
    result['bip'] = snapshot('bip', BIP, False)
    emit('progress.json', {'stage': 'bip_done'})
    result['ksp'] = snapshot('ksp', KSP, True)
except Exception:
    result['fatal'] = traceback.format_exc()
emit('result.json', result)
