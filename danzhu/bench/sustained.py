"""高压测试成绩。新版单核、多核每秒统计实际完成的物理步数，分组和截取按实际经过时间计。"""

import math


# 测试分钟数 -> 全程表格和曲线每组的秒数。顺序与滑条刻度一致。
HP_INTERVALS = {1: 2, 3: 5, 6: 10, 10: 15, 18: 30, 30: 45}
HP_DEFAULT_MINUTES = 6


def score_seconds(rates, spans, *, minutes, trim):
    """原生测试每秒一格。分组覆盖全程，计分和首末段对比排除首尾过渡期。"""
    duration = minutes * 60
    step = HP_INTERVALS[minutes]
    if len(rates) != duration or len(spans) != duration or any(
            a != i or b != i+1 for i, (a, b) in enumerate(spans)):
        return None
    if not all(math.isfinite(v) and v > 0 for v in rates):
        return None
    begin, end = int(trim), duration - int(trim)
    if not 0 <= begin < end or end - begin < step:
        raise ValueError('invalid score range')
    valid = rates[begin:end]
    mean = math.fsum(valid) / len(valid)
    first = math.fsum(valid[:step]) / step
    last = math.fsum(valid[-step:]) / step
    groups = [math.fsum(rates[i:i+step]) / step for i in range(0, duration, step)]
    median = sorted(valid)[len(valid)//2]
    return dict(score_method='seconds_v2', score_start_s=begin, score_end_s=end,
                group_start_s=0, group_end_s=duration, group_sec=step, group_means=groups,
                group_measured_s=[step]*len(groups), first=first, last=last,
                min=min(valid), mean=mean, median=median, norm=0,
                mad=100 * math.fsum(abs(v-mean) for v in valid) / len(valid) / mean,
                decay=100 * (first-last) / first, spread=100 * (max(valid)-min(valid)) / median)


def power_stats(watts, plugged, mean_speed, *, duration_s=None):
    """对预热后的原始功率格统计。曲线平滑不参与计分，接入电源时不能据此评估耗电。"""
    values = [v for v in watts if v is not None and math.isfinite(v) and v >= 0]
    mean = math.fsum(values) / len(values) if values else None
    connected = any(plugged)
    known = bool(plugged) and all(v is not None for v in plugged)
    score = None
    if known and not connected and mean and mean_speed and math.isfinite(mean_speed) and mean_speed > 0:
        score = round(mean_speed / mean)
    return dict(power_mean=round(mean, 2) if mean is not None else None,
                wh=round(mean * duration_s / 3600., 3) if mean is not None and duration_s else None,
                power_min=min(values, default=None), power_max=max(values, default=None),
                power_n=len(values), power_plugged=connected, power_status_known=known, ppw=score)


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
