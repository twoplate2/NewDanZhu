"""测试结果、曲线、历史和导出使用一致的数据。电池和 CPU 读数来自可控输入。"""
from contextlib import ExitStack
from copy import deepcopy
from unittest.mock import patch

from bench_smoke import _boot


def main():
    root, clock, Clock = _boot()
    from kivy.core.window import Window
    from kivy.uix.button import Button
    from danzhu.ui import bench as B
    from danzhu.ui.widgets import RotPopup, SpeedCurve

    for key in ('engine', 'phys_engine'):
        for tag in ('V1', 'V2'):
            record = {key: 'plinko-f64-' + tag.lower()}
            assert B._history_score(record, 1147177) == tag + ' 1147 分'
            assert B._score_text(record, 1147177) == '1147'
    assert B._history_score({}, 12345) == '12345 步/秒'
    assert B._android_context(['arm64-v8a'], '', 'qcom') == ''
    assert '模拟器' in B._android_context(['arm64-v8a'], '', 'ranchu')
    assert 'ARM on x86' in B._android_context(['x86_64', 'arm64-v8a'], '', 'Xiaomi')

    def pump():
        for _ in range(22):
            clock.t += 1/60
            Clock.tick()

    def popup():
        return next(p for p in Window.children if isinstance(p, RotPopup) and p._is_open)

    def click(text):
        button, = [w for w in popup().content.walk() if isinstance(w, Button) and w.text == text]
        button.dispatch('on_release')
        pump()

    def shown():
        return '\n'.join(getattr(w, 'text', '') for w in popup().content.walk())

    def sample(*, total_wall_sec, window_times, started_at, workers):
        window_times.extend((i, i+1) for i in range(360))
        return [12000.] * 360, [360.] * workers

    def run(grain, flags):
        root.game.power_grain = grain
        power = dict(raw=[1000000]*len(watts), t=[i/5 for i in range(len(watts))],
                     w=watts, mv=[4000]*len(watts), plugged=flags, bat_t=[], dt=.2,
                     stats=None, src='simulated', unit='ua')
        with ExitStack() as stack:
            for method in ('_bench_fps_lock_on', '_bench_fps_lock_off', '_bench_pin_fast_cpus',
                           '_bench_restore_cpu_affinity', '_bench_raise_thread_priority',
                           '_bench_restore_thread_priority'):
                stack.enter_context(patch.object(B, method, return_value=None))
            stack.enter_context(patch.object(B, '_freq_sampler_start', return_value=([], [False])))
            stack.enter_context(patch.object(B, '_battery_sampler_start', return_value=([], [False], power)))
            stack.enter_context(patch.object(B, 'benchmark_sustained', side_effect=sample))
            root._run_hp_test()
            pump()
        return root.hp_history[-1]

    watts = [99.] * 25 + ([3.] * 20 + [8.] * 5) * 70
    battery = [0] * len(watts)
    for grain in ('每帧', '每5秒'):
        record = run(grain, battery)
        assert record['power_mean'] == 4. and record['ppw'] == 3000
        assert record['power_n'] == 1750 and record['power_max'] == 8.
        assert '每W跑分：3 分' in shown()
        click('关闭')
    root._load_hp_history()
    record = root.hp_history[-1]
    original = deepcopy(record)
    root._show_hp_detail(record)
    pump()
    parent = popup()
    click('功耗曲线')
    for grain, count in [('每帧', 1750), ('每5秒', 70)]:
        click(grain)
        curve, = [w for w in popup().content.walk() if isinstance(w, SpeedCurve)]
        assert len(curve._v) == count
        with patch.object(root, '_on_save_power_click') as save:
            click('保存记录')
            _, raw, extra = save.call_args.args
        assert raw == watts[25:]
        assert extra['pt'][0] == 6. and len(extra['pt']) == len(raw)
        assert len(extra['raw']) == 0 and len(extra['mv']) == 0
        log = root._power_log_text(raw, extra)
        assert '共 1750 格' in log and '平均 4.0W' in log
        assert root._hp_battery['ppw'] == 3000 and root._hp_battery['power_mean'] == 4.
        assert record == original
    click('返回')
    assert popup() is parent and '每W跑分：3 分' in shown()
    click('关闭')
    for flag in (1, None):
        flags = list(battery)
        flags[100] = flag
        record = run('每帧', flags)
        assert record['ppw'] is None and '每W跑分：' not in shown()
        assert '不计算每W跑分' in shown()
        click('关闭')
        root._show_hp_detail(dict(record, ppw=9999))
        pump()
        assert '每W跑分：' not in shown() and '不计算每W跑分' in shown()
        click('关闭')
    print('PASS: raw power, curve switching, back navigation, history, export and charging')

    root._bench_diag = dict(p50=10, win_ms=10000, n=1000, jank_n=3, slow_n=5,
                            groups={}, worst=[[40., '飞行']])
    assert '采样窗口' in root._bench_low_summary_text()
    for old in ({}, {'diag': None}, {'diag': {}}):
        root._show_bench_detail(old)
        pump()
        assert '采样窗口' not in shown() and '最慢一帧' not in shown()
        click('关闭')
    root._render_gaps_ms = [10.] * 100
    root._phys_fps_runs = [12123, 12325, 13182, 14014, 13886]
    root._bench_phys_now = 13106
    root.bench_history = [dict(phys_fps=13106)]
    log = root._bench_frame_log()
    assert '物理跑分(平均 13106 步/秒)' in log
    assert '共 5 轮, 平均 13106' in log
    assert '物理平均步每秒' in root._bench_history_text()
    print('PASS: no diagnostic carryover to empty history and correct score labels')


if __name__ == '__main__':
    main()
