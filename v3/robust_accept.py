# -*- coding: utf-8 -*-
"""健壮性验收：中途停止保护旧包、临时文件清理、断点续打/失败重试。"""
import hashlib
import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import core3

SOURCE = Path(r'D:\2026\NTT\NTT151\02- 模型源文件\NTT118R- 副本\NTT162-63-主图.bip')
OUT = Path(r'D:\炮王电商设计工具\临时验收\v3.0-robust')
OUT.mkdir(parents=True, exist_ok=True)
for old in OUT.glob('.ks-*.ksp'):
    old.unlink(missing_ok=True)
DEST = OUT / (SOURCE.stem + '.ksp')
SENTINEL = b'OLD_PACKAGE_SENTINEL_DO_NOT_DELETE_' + b'X' * 1000
DEST.write_bytes(SENTINEL)
before_sha = hashlib.sha256(DEST.read_bytes()).hexdigest()
print('SENTINEL_SET', DEST, len(SENTINEL), before_sha, flush=True)

stop = threading.Event()
logs = []
def emit(kind, *args):
    if kind == 'log':
        logs.append(args[0])
        print('  LOG:', args[0], flush=True)

def stopper():
    # 等待 KeyShot 开始写临时包后发出停止，覆盖“写入中中断”场景
    t0 = time.monotonic()
    while time.monotonic() - t0 < 300:
        temps = list(OUT.glob('.ks-*.ksp'))
        if temps and any(t.stat().st_size > 10 * 1024 * 1024 for t in temps):
            time.sleep(3)
            print('STOP_TRIGGERED', flush=True)
            stop.set()
            return
        time.sleep(0.5)
    print('STOP_TIMEOUT', flush=True)
    stop.set()

threading.Thread(target=stopper, daemon=True).start()
t0 = time.monotonic()
s1 = core3.run_batch([str(SOURCE)], str(OUT), core3.detect_keyshot()[0]['path'],
                     replace_mode='auto', stop=stop, emit=emit)
print('RUN1', json.dumps(s1, ensure_ascii=False), 'elapsed=%.1f' % (time.monotonic() - t0), flush=True)
after_sha = hashlib.sha256(DEST.read_bytes()).hexdigest()
print('OLD_PACKAGE_INTACT', after_sha == before_sha, flush=True)
print('TEMP_LEFT', list(OUT.glob('.ks-*.ksp')), flush=True)
print('DEST_IS_SENTINEL', DEST.read_bytes() == SENTINEL, flush=True)

# 续打/重试：从 last.json 恢复，重试失败/未完成项
rec = core3.read_json(core3.RECORD)
print('RESUME_HISTORY', json.dumps(rec.get('history', {}), ensure_ascii=False)[:600], flush=True)
stop2 = threading.Event()
t1 = time.monotonic()
s2 = core3.run_batch(rec['files'], rec['folder'], rec['exe'],
                     replace_mode=rec.get('replace', 'auto'), resume=rec,
                     stop=stop2, emit=emit)
print('RUN2_RESUME', json.dumps(s2, ensure_ascii=False), 'elapsed=%.1f' % (time.monotonic() - t1), flush=True)
print('FINAL_DEST_SIZE', DEST.stat().st_size, 'IS_SENTINEL', DEST.read_bytes() == SENTINEL, flush=True)
print('FINAL_TEMP_LEFT', list(OUT.glob('.ks-*.ksp')), flush=True)
