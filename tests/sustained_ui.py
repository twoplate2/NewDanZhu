"""验证高压测试从采样、结果、历史到两处曲线的同一组数据。"""
from contextlib import ExitStack
from unittest.mock import patch

from bench_smoke import _boot


def main():
    root, clock, Clock = _boot()
    from kivy.core.window import Window
    from kivy.graphics import Ellipse
    from kivy.uix.button import Button
    from danzhu.ui import bench as B
    from danzhu.ui.widgets import SpeedCurve, RotPopup
    from danzhu.ui.text import _hp_score

    def pump():
        for _ in range(20):
            clock.t += 1/60
            Clock.tick()

    def popup():
        return next(p for p in Window.children if isinstance(p, RotPopup) and p._is_open)

    def click(text):
        button, = [w for w in popup().content.walk() if isinstance(w, Button) and w.text == text]
        button.dispatch('on_release')
        pump()

    def check_result():
        widgets = list(popup().content.walk())
        body = [w.text for w in widgets if getattr(w, 'text', '')]
        plain = ''.join(body).replace('\n', '')
        assert '取第 5 至 355 秒计分' not in plain and '连续 360 秒' not in plain
        for expected in ('第5至15秒平均',
                         '1200 分', '第345至355秒平均', '1080 分', '下降 10.0%',
                         '单秒最低分', '1197 分', '每10秒平均成绩（分）',
                         '末段比首段'):
            assert expected in plain, (expected, body)
        assert '单核测试' in plain and '线程平均占用率' in plain
        assert '提权' not in plain and '跑分没有固定' not in plain
        assert '逐行向右读' not in plain
        for start in range(5, 355, 50):
            assert '%d→%d秒' % (start, start+50) in body
        assert body.count('1200') == 34 and body.count('1080') == 1
        assert '14217' not in body and '12685' not in body
        click('成绩曲线')
        curve, = [w for w in popup().content.walk() if isinstance(w, SpeedCurve)]
        assert curve._score_range == (5., 355.)
        assert curve._v == [1200.] * 34 + [1080.]
        assert len([e for e in curve.canvas.children if isinstance(e, Ellipse)]) == 35
        assert not any('原始数据' in getattr(w, 'text', '') for w in popup().content.walk())
        assert popup().top <= Window.height + 1
        click('返回')
        click('关闭')

    values = [1421700] * 5 + [1200000] * 340 + [1080000] * 10 + [1268500] * 5
    def sample(*, total_wall_sec, window_times, started_at, workers):
        assert total_wall_sec == 360 and started_at == clock.t
        window_times.extend((i, i+1) for i in range(360))
        return [v * (6 if workers > 1 else 1) for v in values], [360.] * workers

    Window.size = (360, 640)
    pump()
    power = dict(raw=[], t=[], w=[], mv=[], plugged=[], bat_t=[], dt=.2,
                 stats=None, src=None, unit='ua')
    with ExitStack() as stack:
        for method in ('_bench_fps_lock_on', '_bench_fps_lock_off', '_bench_pin_fast_cpus',
                       '_bench_restore_cpu_affinity', '_bench_raise_thread_priority',
                       '_bench_restore_thread_priority'):
            stack.enter_context(patch.object(B, method, return_value=None))
        stack.enter_context(patch.object(B, '_freq_sampler_start', return_value=([3200]*359, [False])))
        stack.enter_context(patch.object(B, '_battery_sampler_start', return_value=([36.]*359, [False], power)))
        stack.enter_context(patch.object(B, 'benchmark_sustained', side_effect=sample))
        root._run_hp_test()
        pump()
    check_result()
    root.hp_history = []
    root._load_hp_history()
    rec = root.hp_history[-1]
    assert rec['windows'] == values and len(rec['window_times']) == 360
    assert len(rec['group_means']) == 35 and _hp_score(rec) == 1196571
    assert rec['freq_series'] == [3200]*359
    root._show_hp_detail(rec)
    pump()
    check_result()
    def check_summary(workers, label):
        text = ''.join(getattr(w, 'text', '') for w in popup().content.walk()).replace('\n', '')
        assert all(t not in text for t in ('加速倍数', '并行效率', '再完成一次', '保持率',
                                           '第 325 至 355 秒平均', '不计算每W跑分')), text
        assert '%s测试 · %d 线程' % (label, workers) in text and '线程平均占用率 100.0%' in text
        click('关闭')
    for mode, label, available, workers in (('dual', '双核', 8, 2), ('multi', '多核', 8, 8),
                                           ('multi', '多核', 2, 2)):
        root._hp_mode = mode
        with patch.object(B, 'available_workers', return_value=available), \
                patch.object(B, '_bench_pin_fast_cpus', side_effect=AssertionError('多核误绑核')), \
                patch.object(B, '_bench_raise_thread_priority', side_effect=AssertionError('多核误提权')), \
                patch.object(B, '_freq_sampler_start', return_value=([], [False])), \
                patch.object(B, '_battery_sampler_start', return_value=([], [False], power)), \
                patch.object(B, 'benchmark_sustained', side_effect=sample) as run:
            root._run_hp_test()
            pump()
        assert run.call_args.kwargs['workers'] == workers
        check_summary(workers, label)
        root._load_hp_history()
        item = root.hp_history[-1]
        assert item['mode'] == mode and item['workers'] == workers
        root._show_hp_detail(dict(item, comparison={'speedup': 6}, power_plugged=True,
                                  quick_retention={'percent': 80}))
        pump()
        check_summary(workers, label)
    # 用完整的逐秒模拟数据检查六档时长的采样边界、记录和曲线。
    for minutes, (trim, interval) in B.HP_TIMINGS.items():
        duration = minutes * 60
        root._hp_minutes = minutes
        root._hp_mode = 'multi'

        def sample_duration(*, total_wall_sec, window_times, started_at, workers):
            assert total_wall_sec == duration
            window_times.extend((i, i+1) for i in range(duration))
            return [12000000]*duration, [duration]*workers

        with ExitStack() as stack:
            stack.enter_context(patch.object(B, 'available_workers', return_value=8))
            freq = stack.enter_context(patch.object(B, '_freq_sampler_start', return_value=([], [False])))
            battery = stack.enter_context(patch.object(B, '_battery_sampler_start', return_value=([], [False], power)))
            stack.enter_context(patch.object(B, 'benchmark_sustained', side_effect=sample_duration))
            root._run_hp_test()
            pump()
        for sampler in (freq, battery):
            left, right = sampler.call_args.args[0]
            assert abs((right-left)-(duration-2)) < 1e-6, (left, right, duration)
        root._load_hp_history()
        saved = root.hp_history[-1]
        text = ''.join(getattr(w, 'text', '') for w in popup().content.walk()).replace('\n','')
        assert f'计分不含首尾各{trim}秒' in text
        assert f'{duration-trim}秒平均' in text
        assert saved['sec'] == duration and saved['worker_usage'] == 100
        assert saved['group_sec'] == interval and len(saved['group_means']) == (duration-2*trim)//interval
        click('成绩曲线')
        curve, = [w for w in popup().content.walk() if isinstance(w, SpeedCurve)]
        assert curve._score_range == (trim, duration-trim)
        click('返回')
        click('关闭')
        history = root._show_hp_history()
        pump()
        assert history._history_rows[0][1][1]._history_text.endswith('多核%d分钟' % minutes)
        click('关闭')

    before = list(root.hp_history)
    root._hp_mode = 'dual'
    with patch.object(B, 'available_workers', return_value=1), \
            patch.object(B, '_freq_sampler_start', return_value=([], [False])), \
            patch.object(B, '_battery_sampler_start', return_value=([], [False], power)), \
            patch.object(B, 'benchmark_sustained') as run:
        root._run_hp_test()
        pump()
    run.assert_not_called()
    assert root.hp_history == before
    assert '双核测试至少需要两个可用核心' in ''.join(getattr(w, 'text', '') for w in popup().content.walk())
    click('关闭')
    legacy = dict(windows=[14217, 12685], first=14217, last=12685, min=12685, decay=10.8, sec=360)
    root._show_hp_detail(legacy)
    pump()
    legacy_text = [getattr(w, 'text', '') for w in popup().content.walk()]
    assert '旧版统计' not in legacy_text and '首' in legacy_text and '14217 步/秒' in legacy_text
    assert '成绩曲线' not in legacy_text
    click('关闭')
    print('PASS: score, 35 plotted points, full raw history, no raw controls, historical detail')


if __name__ == '__main__':
    main()
