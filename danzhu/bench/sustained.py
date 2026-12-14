"""高压测试成绩。每个窗口的速率按 CPU 时间计，分组和截取按实际经过时间计。"""

import math


def score_windows(rates, spans, *, duration, trim, group_sec, probes=()):
    """窗口内视为匀速，跨界只计重叠秒数。探针、调度间隙不补值。"""
    begin, end = trim, duration - trim
    if trim < 0 or group_sec <= 0 or end <= begin:
        raise ValueError('invalid score range')
    groups = round((end - begin) / group_sec)
    if not groups or not math.isclose(groups * group_sec, end - begin):
        raise ValueError('partial score group')
    if not rates or len(spans) != len(rates):
        return None

    weights = [0.] * groups
    sums = [0.] * groups
    valid = []
    probe_sum = paired_sum = 0.
    previous = 0.
    for i, (value, (start, stop)) in enumerate(zip(rates, spans)):
        if not (math.isfinite(start) and math.isfinite(stop) and previous <= start < stop):
            return None
        previous = stop
        left, right = max(start, begin), min(stop, end)
        if left >= right or not math.isfinite(value) or value <= 0:
            continue
        valid.append((value, right - left))
        # 一般只落入一组；跨组窗口按实际交集分摊，不在边界重复计入。
        k = int((left - begin) // group_sec)
        while k < groups and begin + k * group_sec < right:
            a = begin + k * group_sec
            overlap = min(right, a + group_sec) - max(left, a)
            weights[k] += overlap
            sums[k] += value * overlap
            if k == 0 and i < len(probes) and math.isfinite(probes[i]) and probes[i] > 0:
                paired_sum += value * overlap
                probe_sum += probes[i] * overlap
            k += 1

    # 缺少完整一组时不能拿另一个时段替代首末段，也不产生可比较的成绩。
    if not all(weights):
        return None
    averages = [v / w for v, w in zip(sums, weights)]
    first, last = averages[0], averages[-1]
    measured = math.fsum(weights)
    mean = math.fsum(sums) / measured
    deviation = math.fsum(abs(v - mean) * w for v, w in valid) / measured
    values = sorted(v for v, _ in valid)
    median = values[len(values) // 2]
    return dict(score_method='elapsed_weighted_v1', score_start_s=begin, score_end_s=end,
                group_sec=group_sec, group_means=averages, group_measured_s=weights,
                first=first, last=last, min=values[0], mean=mean,
                mad=100. * deviation / mean, decay=100. * (first - last) / first,
                median=median, spread=100. * (values[-1] - values[0]) / median,
                norm=round(1_000_000 * paired_sum / probe_sum) if probe_sum else 0)
