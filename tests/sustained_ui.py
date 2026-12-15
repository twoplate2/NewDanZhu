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
        for expected in ('连续 360 秒', '取第 5 至 355 秒计分（共 350 秒）', '第5至15秒平均',
                         '12000 步/秒', '第345至355秒平均', '10800 步/秒', '下降 10.0%',
                         '每秒采样最低', '11966 步/秒', '每10秒平均成绩（35组，步/秒）',
                         '末段比首段', '逐行向右读 →'):
            assert expected in plain, (expected, body)
        for start in range(5, 355, 50):
            assert '%d至%d秒' % (start, start+50) in body
        assert body.count('12000') == 34 and body.count('10800') == 1
        assert '14217' not in body and '12685' not in body
        click('成绩曲线')
        curve, = [w for w in popup().content.walk() if isinstance(w, SpeedCurve)]
        assert curve._score_range == (5., 355.)
        assert curve._v == [12000.] * 34 + [10800.]
        assert len([e for e in curve.canvas.children if isinstance(e, Ellipse)]) == 35
        assert not any('原始数据' in getattr(w, 'text', '') for w in popup().content.walk())
        assert popup().top <= Window.height + 1
        click('返回')
        click('关闭')

    values = [14217] * 5 + [12000] * 340 + [10800] * 10 + [12685] * 5
    def sample(*, total_wall_sec, window_times, started_at):
        assert total_wall_sec == 360 and started_at == clock.t
        window_times.extend((i, i+1) for i in range(360))
        return 0, 0, values, [1.] * 360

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
    assert len(rec['group_means']) == 35 and _hp_score(rec) == 11966
    assert rec['freq_series'] == [3200]*359
    root._show_hp_detail(rec)
    pump()
    check_result()
    legacy = dict(windows=[14217, 12685], first=14217, last=12685, min=12685, decay=10.8, sec=360)
    root._show_hp_detail(legacy)
    pump()
    legacy_text = [getattr(w, 'text', '') for w in popup().content.walk()]
    assert '旧版统计' in legacy_text and '首' in legacy_text and '14217 步/秒' in legacy_text
    assert '成绩曲线' not in legacy_text
    click('关闭')
    print('PASS: score, 35 plotted points, full raw history, no raw controls, historical detail')


if __name__ == '__main__':
    main()
