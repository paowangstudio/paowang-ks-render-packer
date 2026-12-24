# -*- coding: utf-8 -*-
"""v2.5 KSP 的 KeyShot 打开与渲染诊断（与 v3.0 相同方式：空 resources 目录让 openPackage 自己解压）。"""
import lux, json, os, time, traceback, shutil
from pathlib import Path

OUT = Path(r'D:\炮王电商设计工具\开发源码\炮王KS渲染一键打包器-V2.5界面版\_ks_verify25')
OUT.mkdir(parents=True, exist_ok=True)
KSP = r'D:\炮王电商设计工具\临时验收\v25-ui-real\NTT162-63-主图.ksp'
EXTRACT = OUT / 'pkg_resources'
if EXTRACT.exists():
    shutil.rmtree(EXTRACT)
EXTRACT.mkdir(parents=True)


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
        return lux.RenderOptions(dict=d)
    except Exception:
        return lux.getRenderOptions()


result = {'started': time.strftime('%Y-%m-%d %H:%M:%S'), 'steps': []}
try:
    emit('diag.json', result)
    t0 = time.monotonic()
    result['steps'].append('openPackage_start')
    emit('diag.json', result)
    lux.openPackage(KSP, resources=str(EXTRACT), dontAsk=True)
    result['open_seconds'] = round(time.monotonic() - t0, 2)
    result['steps'].append('openPackage_done')
    emit('diag.json', result)
    result['scene'] = lux.getSceneInfo()
    result['objects'] = int((result['scene'] or {}).get('objects', 0))
    result['has_contents'] = bool(lux.hasContents())
    try:
        refs = list(lux.getExternalFiles())
        result['external_count'] = len(refs)
        result['external_sample'] = refs[:10]
        result['external_missing'] = [r for r in refs if not Path(str(r)).exists()]
    except Exception as e:
        result['external_error'] = str(e)
    try:
        result['camera'] = lux.getCamera()
    except Exception as e:
        result['camera_error'] = str(e)
    result['steps'].append('info_done')
    emit('diag.json', result)
    img = str(OUT / 'ksp_diag.png')
    t1 = time.monotonic()
    try:
        lux.renderImage(img, width=320, height=320, opts=low_opts())
    except Exception as exc:
        result['render_notice'] = str(exc)
    result['render_seconds'] = round(time.monotonic() - t1, 2)
    result['image_size'] = Path(img).stat().st_size if Path(img).is_file() else 0
    result['steps'].append('render_done')
    result['ok'] = result['image_size'] > 0
except Exception:
    result['ok'] = False
    result['error'] = traceback.format_exc()
    result['steps'].append('error')
emit('diag.json', result)
