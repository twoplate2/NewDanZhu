"""使用模拟成绩检查窄屏、大字号、长数字和横屏旋转下的实际 Kivy 排版。"""
from types import SimpleNamespace
from unittest.mock import patch

from bench_smoke import _boot


def main():
    root, clock, Clock = _boot()
    from kivy.app import App
    from kivy.core.window import Window
    from kivy.metrics import dp
    from kivy.uix.label import Label
    from danzhu.ui.reports import Results, GOLD, MINT, CORAL
    from danzhu.ui.widgets import LandLayer, RotPopup
    from danzhu.config import hex_rgb

    def pump():
        for _ in range(20):
            clock.t += 1 / 60
            Clock.tick()
            Clock.tick_draw()

    meta = dict(device='2201123C / Android 15', time='2026-12-15 01:33')
    samples = [12000 + i for i in range(35)]
    hp = dict(meta, sec=360, score_method='elapsed_weighted_v1', score_start_s=5,
              score_end_s=355, group_sec=10, group_means=samples, decay=-.3,
              min=11000, mean=12017, mad=2.41, battery_mean=36.1, battery_n=359,
              battery_min=33.6, battery_max=39.3, freq_mean=3200, freq_min=2000,
              freq_max=3200, freq_series=[2000,3200], power_series=[3.,5.],
              power_mean=4., power_min=3., power_max=5., ppw=3004)
    runs = [12123, 12325, 13182, 14014, 13886]
    quick = dict(meta, phys_fps=13106, phys_mad=5.39, phys_fps_runs=runs,
                 avg_frames=261.2, flight_ms=4990, margin=250.5,
                 render_fps=368., render_1low=192.9, render_median=347.6,
                 render_10low=239.7, render_p99=213.1, render_p90=266.9,
                 diag=dict(n=20638, win_ms=56100, p50=2.88, jank_n=66, slow_n=1708,
                           worst=[[14.47,'飞行']], groups={'装杯':(9572,), '飞行':(8591,), '待机':(2028,)},
                           slow_groups=[('装杯',909),('飞行',567),('待机',190)]))
    fps = dict(meta, duration_s=325, reason='user', shots=45,
               settings=dict(current_fps_window_s=10, bet=100, rtp=3.6),
               metrics=dict(average_fps=162.97, low_1pct_fps=141.56, frame_count=63585,
                            worst_frame_fps=48.75, max_ms=20.51),
               live=dict(current_fps=165., minimum_fps=93., average_low_0_1pct=118.23),
               memory_rss_first_bytes=160000000, memory_rss_last_bytes=180000000,
               memory_rss_max_bytes=200000000, memory_rss_delta_bytes=20000000)
    root.hp_history = [hp]*5
    root.bench_history = [quick]*5

    def check(kind, show, host, w, h, sequence=()):
        show()
        pump()
        popup, = [p for p in host.children if isinstance(p, RotPopup) and p._is_open]
        assert popup.width <= w+1 and popup.height <= h+1, (kind, popup.size)
        labels = [l for l in popup.content.walk() if isinstance(l, Label) and l.text]
        for label in labels:
            label.texture_update()
            tw, th = label.texture_size
            assert tw <= label.width+1 and th <= label.height+1, (kind, label.text, label.size, (tw, th))
            lines = getattr(label._label, '_cached_lines', ()) or ()
            assert len(lines) <= len(label.text.split('\n')), (kind, label.text, len(lines))
        if sequence:
            nums = [l for l in labels if l.text in set(map(str, sequence)) and len(l.parent.children) == 5]
            nums.sort(key=lambda l: (-l.y, l.x))
            assert [int(l.text) for l in nums] == list(sequence)
            for i, cell in enumerate(nums):
                assert abs(cell.y - nums[i//5*5].y) < 1
                assert abs(cell.x - nums[i%5].x) < 1
        for body in (c for c in popup.content.children if isinstance(c, Results)):
            assert body.height > dp(100)
            assert any(tuple(l.color)[:3] == tuple(hex_rgb(GOLD)) for l in labels)
            assert any(tuple(l.color)[:3] == tuple(hex_rgb(MINT)) for l in labels)
            body.scroll_y = 0
            pump()
            assert body.scroll_y <= .01 or body.rows.height <= body.height
        popup.dismiss(animation=False)
        pump()

    def cases(host, w, h):
        check('高压测试历史', root._show_hp_history, host, w, h)
        check('快速测试历史', root._show_bench_history, host, w, h)
        with patch.object(root, '_load_playtest_history', return_value=[fps]*5):
            check('帧率测试历史', root._show_playtest_history, host, w, h)
        check('高压测试详情', lambda:root._show_hp_detail(hp), host, w, h, samples)
        check('快速测试详情', lambda:root._show_bench_detail(quick), host, w, h, runs)
        check('帧率测试总结', lambda:root._show_playtest_detail(fps), host, w, h)
        check('成绩曲线', lambda:root._show_score_curve(hp), host, w, h)
        check('帧率上限设定', root._show_fps_cap_settings, host, w, h)
        check('性能测试', root._show_bench_menu, host, w, h)
        check('游戏信息', root._show_startup_info, host, w, h)
        check('轮次设置', root._show_round_settings, host, w, h)
        print('PASS:', w, h, '11 windows')

    for width, height in ((320,568),(360,640),(540,960)):
        Window.size = (int(dp(width)),int(dp(height)))
        pump()
        cases(Window, *Window.size)
    layer = LandLayer()
    layer.angle = 90
    Window.size = (int(dp(640)), int(dp(360)))
    pump()
    with patch.object(App,'get_running_app',return_value=SimpleNamespace(layer=layer)):
        cases(layer, Window.height, Window.width)
    negative = root._hp_body(dict(hp, decay=2.1), history=True)
    assert any(getattr(w, 'text', '')=='下降 2.1%' and tuple(w.color)[:3]==tuple(hex_rgb(CORAL))
               for w in negative.walk())


if __name__ == '__main__':
    main()
