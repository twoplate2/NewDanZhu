"""Windows 先在项目根目录编译计算库
zig cc -x c++ -std=c++17 -O3 -ffp-contract=off -shared -fno-exceptions -fno-rtti p4a/hp.cpp -o temp/danzhu_hp.dll
Linux 可编译 libdanzhu_hp.so 并通过 LD_LIBRARY_PATH 提供。
"""
import ctypes
from pathlib import Path
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.hp_board import header, powers
from danzhu.geo import build_geo
from danzhu.physics import advance_flight, launch_ball
from danzhu.bench.native_hp import benchmark_sustained, comparison, ENGINE, library, quick_retention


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

    def test_workers(self):
        for workers in (1, 2):
            spans = []
            rates, cpu = benchmark_sustained(total_wall_sec=2, window_times=spans,
                                            started_at=time.perf_counter(), workers=workers)
            self.assertEqual(spans, [(0, 1), (1, 2)])
            self.assertTrue(all(x > 0 for x in rates))
            self.assertEqual(len(cpu), workers)
            self.assertTrue(all(x > 0 for x in cpu))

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

    def test_match(self):
        single = dict(engine=ENGINE, mode='single', device='a', time='a', workers=1,
                      sec=360, mean=100, group_means=[100]*35, group_sec=10)
        multi = dict(single, mode='multi', workers=8, mean=600, group_means=[600]*32+[400]*3)
        quick = dict(phys_engine=ENGINE, device='a', time='b', phys_fps=125, phys_runs=5)
        self.assertEqual(quick_retention(single, [quick])['percent'], 80)
        self.assertIsNone(quick_retention(single, [dict(quick, phys_engine=None)]))
        self.assertIsNone(quick_retention(multi, [quick]))
        invalid = [dict(single, engine=None), dict(single, device='b'), dict(single, sec=300)]
        self.assertIsNone(comparison(multi, invalid))
        forward = comparison(multi, [single, *invalid])
        self.assertEqual(forward, comparison(single, [multi]))
        self.assertEqual((forward['speedup'], forward['efficiency'], forward['tail_speedup']),
                         (6., 75., 4.))


if __name__ == '__main__':
    unittest.main()
