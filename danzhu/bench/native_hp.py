"""固定弹珠输入。每线程一次 CDLL 调用，整个计算阶段释放 GIL。"""
import ctypes as ct
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ENGINE = 'plinko-f64-v1'


def available_workers():
    try:
        return len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        return os.cpu_count() or 1


def library():
    if sys.platform == 'win32':
        path = Path(__file__).resolve().parents[2] / 'temp' / 'danzhu_hp.dll'
    else:
        path = 'libdanzhu_hp.so'
    lib = ct.CDLL(str(path))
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


def comparison(record, history):
    """只与本机最近一次同负载、相同时段、相反模式的有效记录配对。"""
    if record.get('engine') != ENGINE:
        return None
    for peer in reversed(history):
        if any(peer.get(k) != record.get(k) for k in
               ('engine', 'device', 'sec', 'score_method', 'score_start_s', 'score_end_s', 'group_sec')):
            continue
        if {record.get('mode'), peer.get('mode')} != {'single', 'multi'}:
            continue
        single, multi = (record, peer) if record['mode'] == 'single' else (peer, record)
        n = multi.get('workers', 0)
        if n < 2 or single.get('workers') != 1:
            continue
        if not all(r.get('mean', 0) > 0 and len(r.get('group_means', [])) >= 3
                   and sum(r['group_means'][-3:]) > 0 for r in (single, multi)):
            continue
        ratio = multi['mean'] / single['mean']
        tail = sum(multi['group_means'][-3:]) / sum(single['group_means'][-3:])
        return dict(peer_time=peer['time'], workers=n, speedup=ratio,
                    tail_speedup=tail, efficiency=100*ratio/n)
    return None


def quick_retention(single, quick_history):
    """单核末段的 30 秒均值相对于最近一次同机快速测试五轮平均值。"""
    groups = single.get('group_means', [])
    if (single.get('engine') != ENGINE or single.get('mode') != 'single'
            or single.get('group_sec') != 10 or len(groups) < 3):
        return None
    for quick in reversed(quick_history):
        if (quick.get('phys_engine') == ENGINE and quick.get('device') == single.get('device')
                and quick.get('phys_runs') == 5 and quick.get('phys_fps', 0) > 0):
            return dict(time=quick['time'], score=quick['phys_fps'],
                        percent=100 * sum(groups[-3:]) / (3 * quick['phys_fps']))
    return None
