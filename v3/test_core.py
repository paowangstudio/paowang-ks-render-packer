# -*- coding: utf-8 -*-
"""核心校验逻辑回归测试（使用已有真实打包样本，不修改任何原始文件）。"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import core3

TEST3 = Path(r'C:\Users\Administrator\Documents\Codex\2026-12-10\c-users-administrator-desktop\work\test3')
SAMPLE = TEST3 / 'sample.ksp'
SOURCE = Path(r'D:\2026\NTT\NTT151\02- 模型源文件\NTT118R- 副本\NTT162-63-主图.bip')
DATA = json.loads((TEST3 / '0.json').read_text(encoding='utf8'))
DATA['external_files'] = DATA.get('resources', DATA.get('external_files', []))

t0 = time.monotonic()
rep = core3.verify_package(SAMPLE, SOURCE, DATA)
print('耗时 %.1f 秒' % (time.monotonic() - t0))
print('成员数:', rep['members_count'], '引用数:', rep['reference_count'], 'CRC:', rep['crc'])
print('errors:', len(rep['errors']))
for e in rep['errors']:
    print('  [ERR]', e)
print('warnings:', len(rep['warnings']))
for w in rep['warnings']:
    print('  [WARN]', w)
print('notes:', len(rep['notes']))
for n in rep['notes']:
    print('  [NOTE]', n)
print('dup_paths:', len(rep['dup_paths']))
for d in rep['dup_paths']:
    print('  [DUP]', d['name'], 'paths=', len(d['paths']), 'distinct=', d['distinct_contents'], 'missing=', d['missing'])
print('missing:', len(rep['missing']))

# 基础功能检查
print('--- core utils ---')
print('detect_keyshot:', core3.detect_keyshot())
print('disk_free(D):', core3.disk_free('D:/'))
