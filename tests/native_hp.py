"""Windows 先在项目根目录编译计算库
python -m ziglang cc -x c++ -std=c++17 -O3 -fno-fast-math -ffp-contract=off -shared -fno-exceptions -fno-rtti p4a/hp.cpp -o temp/danzhu_hp_v2.dll
Linux 可编译 libdanzhu_hp.so 并通过 LD_LIBRARY_PATH 提供。
"""
import ctypes
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.hp_board import header, powers
from danzhu.geo import build_geo
from danzhu.physics import advance_flight, launch_ball
from danzhu.bench.native_hp import benchmark_sustained, library


class Neutral:
    def gauss(self, mean, sigma):
        return mean

    def uniform(self, low, high):
        return (low+high)/2


class TestHP(unittest.TestCase):
    def test_board(self):
        self.assertEqual(header(), (ROOT/'p4a/hp_board.h').read_text(encoding='utf8'))

    def test_trajectories(self):
        geo = build_geo()
        native = library()
        for index, power in enumerate(powers()):
            b = launch_ball(power, Neutral())
            b.ceil_knob = (0, 1)
            b.arc_ease = [0, -1, 0, 1]
            for i in range(1, 4001):
                slot = advance_flight(b, geo)
                if slot is not None:
                    break
            actual = ctypes.c_int(-1)
            steps = native.hp_flight(index, ctypes.byref(actual))
            self.assertEqual((steps, actual.value), (i, slot), index)

    def test_version_and_timed_work(self):
        from danzhu.bench.native_hp import measure
        native = library()
        self.assertEqual(native.hp_engine_version(), 2)
        seq = [native.hp_flight(i, ctypes.byref(ctypes.c_int())) for i in range(16)]
        flights, buckets, _ = measure(native, .25)
        cycles, tail = divmod(flights, len(seq))
        self.assertGreater(cycles, 0)
        self.assertEqual(sum(buckets), cycles*sum(seq) + sum(seq[:tail]))
        with patch('danzhu.bench.native_hp.ct.CDLL', return_value=object()):
            with self.assertRaises(RuntimeError):
                library()

    @unittest.skipUnless(sys.platform == 'win32', 'Windows')
    def test_restore_worker(self):
        from concurrent.futures import ThreadPoolExecutor
        from danzhu.platform import benchcpu as cpu
        def check():
            before = cpu._bench_pin_fast_cpus()
            cpu._bench_restore_cpu_affinity(before)
            if before:
                self.assertEqual(cpu._BENCH_CPU_PIN['before'], cpu._BENCH_CPU_PIN['restored'])
        with ThreadPoolExecutor(1) as pool:
            pool.submit(check).result()

    def test_workers(self):
        for workers in (1, 2):
            spans = []
            rates, cpu = benchmark_sustained(total_wall_sec=2, window_times=spans,
                                            started_at=time.perf_counter(), workers=workers)
            self.assertEqual(spans, [(0, 1), (1, 2)])
            self.assertTrue(all(x > 0 for x in rates))
            self.assertEqual(len(cpu), workers)
            self.assertTrue(all(x > 0 for x in cpu))

    def test_frequency_scope(self):
        from danzhu.platform import benchcpu as cpu
        cores = [(0, 1800, 0), (1, 3200, 0)]
        with patch.dict(cpu._BENCH_CPU_PIN, actual=[0]), \
                patch.object(cpu, '_cpufreq_cores', return_value=cores), \
                patch.object(cpu, 'BackgroundThread') as thread:
            for use_pin, expected in ((True, 1800), (False, 3200)):
                values, _ = cpu._freq_sampler_start([1., 1.], use_pin=use_pin)
                thread.call_args.kwargs['target']()
                self.assertEqual(values, [expected])

    def test_quick(self):
        from danzhu.platform.benchcpu import benchmark_trajectories
        progress = []
        flights, frames, rates, cpu = benchmark_trajectories(
            warmup_sec=.05, sample_sec=.125, runs=2, gap_sec=.01,
            on_sample=lambda i, n: progress.append((i, n)))
        self.assertEqual(progress, [(1, 2), (2, 2)])
        self.assertEqual(frames, sum(rates)*.125)
        self.assertGreater(flights, 0)
        self.assertTrue(180 < frames/flights < 366)
        self.assertEqual(len(cpu), 2)

if __name__ == '__main__':
    unittest.main()
