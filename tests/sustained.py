"""高压测试按实际采样时间分组，覆盖边界、空段及异常值。"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from danzhu.bench.sustained import score_windows


def score(values, times=None, probes=()):
    if times is None:
        times = [(i, i + 1) for i in range(len(values))]
    return score_windows(values, times, duration=360, trim=5, group_sec=10, probes=probes)


class SustainedTests(unittest.TestCase):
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
