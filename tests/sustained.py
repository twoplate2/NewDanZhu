"""高压测试按实际采样时间分组，覆盖边界、空段及异常值。"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from danzhu.bench.sustained import HP_TIMINGS, power_stats, score_seconds, score_windows


def score(values, times=None, probes=()):
    if times is None:
        times = [(i, i + 1) for i in range(len(values))]
    return score_windows(values, times, duration=360, trim=5, group_sec=10, probes=probes)


class SustainedTests(unittest.TestCase):
    def test_duration_groups_and_trim(self):
        cases = [(1,2,2,28), (3,5,5,34), (6,5,10,35),
                 (10,10,20,29), (18,15,30,35), (30,25,50,35)]
        self.assertEqual(list(HP_TIMINGS), [c[0] for c in cases])
        for minutes, trim, step, count in cases:
            n = minutes * 60
            valid = list(range(100, 100+n-2*trim))
            rates = [1]*trim + valid + [999999]*trim
            spans = [(i, i+1) for i in range(n)]
            data = score_seconds(rates, spans, minutes=minutes)
            for key in ('score', 'group'):
                self.assertEqual((data[key+'_start_s'], data[key+'_end_s']), (trim, n-trim))
            self.assertEqual(data['group_measured_s'], [step]*count)
            groups = [sum(valid[i:i+step])/step for i in range(0,len(valid),step)]
            self.assertEqual(data['group_means'], groups)
            self.assertEqual((data['first'], data['last']), (groups[0], groups[-1]))
            mean = sum(valid)/len(valid)
            self.assertEqual(data['mean'], mean)
            self.assertEqual(data['min'], min(valid))
            self.assertAlmostEqual(data['mad'], 100*sum(abs(v-mean) for v in valid)/sum(valid))
            self.assertIsNone(score_seconds(rates[:-1], spans[:-1], minutes=minutes))

    def test_raw_power_and_charge_guard(self):
        watts = [3.] * 20 + [8.] * 5 + [None, float('nan')]
        battery = [0] * len(watts)
        data = power_stats(watts, battery, 12000.)
        self.assertEqual((data['power_n'], data['power_mean'], data['power_min'],
                          data['power_max'], data['ppw']), (25, 4., 3., 8., 3000))
        for flags in ([1] * len(watts), [0, 1, 0], [0, None, 0], []):
            rec = power_stats(watts, flags, 12000.)
            self.assertIsNone(rec['ppw'])
            self.assertEqual(rec['power_mean'], 4.)
        for measurements in ([], [None], [0., 0.]):
            self.assertIsNone(power_stats(measurements, battery, 12000.)['ppw'])
        self.assertEqual(power_stats([3.004], [0], 12000.)['ppw'], round(12000./3.004))

    def test_exact_boundaries_and_35_means(self):
        rates = [14217] * 5 + [12000] * 340 + [10800] * 10 + [1] * 5
        result = score(rates)
        self.assertEqual(result['group_means'], [12000] * 34 + [10800])
        self.assertEqual(result['group_measured_s'], [10] * 35)
        self.assertEqual((result['first'], result['last'], result['min']), (12000, 10800, 10800))
        self.assertEqual(result['decay'], 10.)
        self.assertAlmostEqual(result['mean'], sum(rates[5:355]) / 350)
        self.assertAlmostEqual(result['mad'], 100 * sum(abs(x - result['mean']) for x in rates[5:355])
                               / sum(rates[5:355]))

    def test_327_windows_with_probe_gaps(self):
        times = [(i * 360/327, i * 360/327 + 1.) for i in range(327)]
        rates = [14217] + [12386] * 325 + [12685]
        result = score(rates, times)
        self.assertEqual(len(result['group_means']), 35)
        self.assertAlmostEqual(result['decay'], 0.)
        self.assertAlmostEqual(result['mean'], 12386)
        self.assertAlmostEqual(result['mad'], 0.)
        self.assertLess(sum(result['group_measured_s']), 350)

    def test_split_weighted_intervals_and_same_probe_indices(self):
        result = score([10, 20, 40, 30, 99], [(0, 4), (4, 14), (14, 18), (18, 356), (356, 360)],
                       probes=[9, 2, 0, 7, 5])
        self.assertEqual(result['first'], 22)
        self.assertEqual(result['group_means'][1], 33)
        self.assertEqual(result['last'], 30)
        self.assertAlmostEqual(result['decay'], -100 * 8/22)
        self.assertAlmostEqual(result['mean'], (9*20 + 4*40 + 337*30)/350)
        self.assertEqual(result['norm'], 10_000_000)

    def test_no_synthetic_samples_and_no_mean_of_means_for_minimum(self):
        self.assertIsNone(score([10], [(15, 355)]))
        self.assertIsNone(score([1, 2], [(0, 355), (350, 360)]))
        self.assertIsNone(score([1], []))
        rates = [12000] * 360
        rates[150] = 7000
        result = score(rates)
        self.assertEqual(result['min'], 7000)
        self.assertEqual(min(result['group_means']), 11500)
        self.assertGreater(result['mad'], 0.)


if __name__ == '__main__':
    unittest.main()
