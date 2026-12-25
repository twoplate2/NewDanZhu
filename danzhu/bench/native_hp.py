"""固定弹珠输入。每线程一次 CDLL 调用，整个计算阶段释放 GIL。"""
import ctypes as ct
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ENGINE = 'plinko-f64-v2'
ENGINE_LABELS = {'plinko-f64-v1': 'V1', ENGINE: 'V2'}


def engine_label(record):
    return ENGINE_LABELS.get(record.get('phys_engine') or record.get('engine'), '')


def available_workers():
    try:
        return len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        return os.cpu_count() or 1


def library():
    if sys.platform == 'win32':
        path = Path(__file__).resolve().parents[2] / 'temp' / 'danzhu_hp_v2.dll'
    else:
        path = 'libdanzhu_hp.so'
    lib = ct.CDLL(str(path))
    if not hasattr(lib, 'hp_engine_version') or lib.hp_engine_version() != 2:
        raise RuntimeError('物理测试版本不匹配')
    lib.hp_now.restype = ct.c_double
    lib.hp_run.argtypes = [ct.c_double, ct.c_double, ct.POINTER(ct.c_uint64)]
    lib.hp_run.restype = ct.c_int
    return lib


def measure(lib, seconds, start=None):
    """快速和高压共用计时及轨迹校验。线程 CPU 时间仅用于诊断。"""
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError('采样时长无效')
    samples = (ct.c_uint64 * math.ceil(seconds))()
    before = time.thread_time()
    if start is None:
        start = lib.hp_now()
    flights = lib.hp_run(start, seconds, samples)
    used = time.thread_time() - before
    if flights <= 0 or not sum(samples):
        raise RuntimeError('弹珠轨迹校验失败或未完成计算')
    return flights, samples, used


def benchmark_sustained(*, total_wall_sec, window_times, started_at, workers):
    seconds = int(total_wall_sec)
    if workers < 1 or seconds < 1 or seconds != total_wall_sec:
        raise ValueError('高压测试参数无效')
    lib = library()
    start = lib.hp_now() - (time.perf_counter() - started_at)

    def compute():
        _, samples, used = measure(lib, seconds, start)
        return samples, used

    # 单线程直接使用已设置性能核亲和性的工作线程。多线程由系统自由调度。
    if workers == 1:
        results = [compute()]
    else:
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix='Plinko') as pool:
            jobs = [pool.submit(compute) for _ in range(workers)]
            results = [job.result() for job in jobs]
    rows, cpu = zip(*results)
    rates = list(map(sum, zip(*rows)))
    if not all(rates):
        raise RuntimeError('测试中断，缺少完整秒的计算数据')
    window_times.extend((i, i+1) for i in range(seconds))
    return rates, list(cpu)
