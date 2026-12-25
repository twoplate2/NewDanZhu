"""使用模拟成绩检查窄屏、大字号、长数字和横屏旋转下的实际 Kivy 排版。"""
from types import SimpleNamespace
from unittest.mock import patch

from bench_smoke import _boot


def main():
    root, clock, Clock = _boot()
    from kivy.app import App
    from kivy.core.window import Window
    from kivy.metrics import dp, sp
    from kivy.uix.label import Label
    from kivy.uix.scrollview import ScrollView
    from danzhu.ui.reports import Results, GOLD, MINT, CORAL, MUTED, CPU_BAND, RENDER_BAND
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
                 avg_frames=261.2, flight_ms=4990, margin=250.5, render_launches=5,
                 phys_estimate_s=45, phys_gap_s=5., phys_sample_cpu_s=4.,
                 render_fps=368., render_1low=192.9, render_median=347.6,
                 render_10low=239.7, render_p99=213.1, render_p90=266.9,
                 diag=dict(n=20713, win_ms=56164, p50=1000/348, jank_n=19, slow_n=1802,
                           worst=[[1000/81.6,'飞行']],
                           groups={'装杯':(9492,), '飞行':(8677,), '待机':(2086,),
                                   '蓄力':(180,), '落袋':(278,)},
                           jank_groups=[('装杯',17),('飞行',2)],
                           slow_groups=[('装杯',868),('飞行',698),('待机',196),('蓄力',16),('落袋',24)]),
                 battery_start_c=36., battery_end_c=36.)
    fps = dict(meta, duration_s=325, reason='user', shots=45,
               settings=dict(current_fps_window_s=10, bet=100, rtp=3.6),
               metrics=dict(average_fps=162.97, low_1pct_fps=141.56, frame_count=63585,
                            worst_frame_fps=48.75, max_ms=20.51),
               live=dict(current_fps=165., minimum_fps=93., average_low_0_1pct=118.23),
               memory_rss_first_bytes=160000000, memory_rss_last_bytes=180000000,
               memory_rss_max_bytes=200000000, memory_rss_delta_bytes=20000000)
    from danzhu.bench.native_hp import ENGINE
    root.hp_history = [hp, dict(hp, engine='plinko-f64-v1', mode='single', mean=1135796),
                       dict(hp, engine=ENGINE, mode='dual', mean=2200000),
                       dict(hp, engine=ENGINE, mode='multi', mean=13895500, sec=1800,
                            time='2026-12-19 00:16')]
    root.bench_history = [quick, dict(quick, time='2026-12-19 00:56', phys_engine=ENGINE,
                                     phys_fps=1491000, phys_mad=.2, render_fps=343.7,
                                     render_1low=238.4)]

    def check(kind, show, host, w, h, sequence=()):
        show()
        pump()
        popup, = [p for p in host.children if isinstance(p, RotPopup) and p._is_open]
        assert popup.width <= w+1 and popup.height <= h+1, (kind, popup.size)
        for scroll in (w for w in popup.content.walk() if isinstance(w, ScrollView)):
            pos = scroll.g_translate.xy
            if isinstance(host, LandLayer):
                pos = host._to_win(*pos)
            assert all(v == round(v) for v in pos), (kind, pos)
        labels = [l for l in popup.content.walk() if isinstance(l, Label) and l.text]
        for label in labels:
            label.texture_update()
            tw, th = label.texture_size
            assert tw <= label.width+1 and th <= label.height+1, (kind, label.text, label.size, (tw, th))
            lines = getattr(label._label, '_cached_lines', ()) or ()
            assert len(lines) <= len(label.text.split('\n')), (kind, label.text, len(lines))
        normal_portrait = w >= dp(360) and h >= dp(780) and sp(1) <= dp(1)*1.01
        if sequence:
            # 旧检查只量了 Label，最后一个数虽然没超出自己的格子，却在滚动区域外。
            body = next(c for c in popup.content.children if isinstance(c, Results))
            assert all(not getattr(c, 'do_scroll_x', False) for c in body.walk())
            if kind == '多核分数':
                assert all(row.right <= body.rows.right-body.bar_width for row in body.rows.children)
            nums = [l for l in labels if l.text in set(map(str, sequence)) and len(l.parent.children) == 6]
            nums.sort(key=lambda l: (-l.y, l.x))
            assert [int(l.text) for l in nums] == list(sequence)
            for i, cell in enumerate(nums):
                assert cell.x >= body.rows.x-1 and cell.right <= body.rows.right+1, (kind, cell.text)
                assert abs(cell.y - nums[i//5*5].y) < 1
                assert abs(cell.x - nums[i%5].x) < 1
        text = ''.join(l.text for l in labels).replace('\n', '')
        words = ''.join(text.split())
        assert '计1分' not in words and '与高压测试使用相同的弹珠算法' not in words
        if kind in ('快速测试历史', '高压测试历史', '快速测试详情', '高压测试详情'):
            assert '旧版' not in words and '新版' not in words
        if kind == '高压测试历史':
            expected = [('12-19 00:16', '13896 分', '多核'),
                        ('12-15 01:33', '2200 分', '双核'),
                        ('12-15 01:33', '1136 分', '单核'),
                        ('12-15 01:33', '12017 步/秒', '单核')]
            assert len(popup._history_rows) == len(expected)
            for (_, cells, _), (stamp, score, mode) in zip(popup._history_rows, expected):
                assert ' '.join(cells[0].text.split()) == stamp
                mode += '30分钟' if mode == '多核' else '6分钟'
                assert cells[1]._history_text.splitlines() == [score, mode]
                assert cells[1].markup and cells[1].text == (
                    f'[color={GOLD}]{score}[/color]\n[color=#aaaeb5]{mode}[/color]')
                assert all(len(c._label._cached_lines) <= 2 for c in cells)
        if kind == '30分钟有效计分':
            assert '1525→1775秒' in words and '第1725至1775秒平均' in words
            assert '计分不含首尾各25秒' in words
        if kind == '30分钟详情':
            assert '计分不含首尾各5秒' in words
            assert '1575→1800秒' in words and '第1750至1795秒平均' in words
        if kind == '时长选择':
            assert '多核高压测试' in words and '测试时长：6分钟' in words
        if kind == '快速测试历史':
            assert '轮间休息' not in words and '帧率单位' not in words
            assert '13106步/秒' in words
            _, cells, detail = popup._history_rows[0]
            assert [cell._history_text for cell in cells] == ['12-19\n00:56', '343.7\n238.4', '1491 分\n0.2%']
            assert all(abs(c.font_size-detail.font_size) < .01 for c in [*cells,*popup._history_headers])
            assert '帧/秒' not in words and popup._history_headers[1].text == '平均帧率\n1% Low'
            assert detail.font_size >= sp(13)
        if kind in ('快速分数', '快速测试详情'):
            assert '平均帧率368.0帧/秒' in words and '1%Low192.9帧/秒' in words
            assert all(t not in words for t in ('中位帧率', '10%Low', 'p99帧率', 'p90帧率'))
            if normal_portrait:
                avg = next(l for l in labels if l.text.startswith('平均帧率'))
                low = next(l for l in labels if l.text.startswith('1% Low'))
                assert avg.parent is low.parent and avg.parent.orientation == 'horizontal'
        if kind in ('快速分数', '多核分数', '快速测试历史', '高压测试历史', '快速测试详情', '高压测试详情'):
            assert 'V1' not in words and 'V2' not in words
        if kind == '快速分数':
            assert '1136分' in words and '1135796' not in words
            assert '平均物理计算耗时15.2毫秒' in words
            assert '单次飞行期间，约可模拟328次弹珠飞行' in words
            assert '250.5次' not in words and '每次飞行模拟' not in words
            sections = [next(l for l in labels if t in l.text) for t in
                        ('最慢一帧', '平均物理计算耗时', '单次飞行期间', '第二阶段')]
            assert all(a.y > b.y for a,b in zip(sections, sections[1:]))
        if kind == '多核分数':
            assert '13896分' in words and '13076分' in words
            thread = next(l for l in labels if '多核测试 · 16 线程' in l.text)
            usage = next(l for l in labels if '平均占用率' in l.text)
            assert abs(thread.y-usage.y)<1 and '\n' not in thread.text+usage.text
            assert '平均3200MHz（3200到3200）' in words and '平均36.0度（36.0到36.0）' in words
            assert '未采到' in words and '不计算每W跑分' not in words
            assert '加速倍数' not in words and '再完成一次' not in words
            score = next(l for l in labels if l.text == '13896 分')
            assert score.bold and tuple(score.color)[:3] == tuple(hex_rgb(GOLD))
            period = next(l for l in labels if l.text == '5→55秒')
            assert tuple(period.color)[:3] == tuple(hex_rgb('#aaaeb5'))
        if kind == '快速测试详情':
            assert all(t in words for t in ('蓄力','落袋','1802帧（8.70%）','电池温度：36.0度→36.0度'))
            if normal_portrait:
                for term in ('自动发射', '平均飞行', '慢帧（低于'):
                    label = next(l for l in labels if term in l.text)
                    assert label.parent.orientation == 'horizontal' and '\n' not in label.text, label.text
            assert '实测56.2秒' in words and '约45秒' in words and '预计' not in text
            assert '轮间休息5秒' in words
            assert '飞行模拟' not in words and '单次飞行期间' not in words
            first, second = [next(l for l in labels if name in l.text) for name in ('第一阶段', '第二阶段')]
            assert first.y > second.y and CPU_BAND != RENDER_BAND
            assert first.parent._report_rect and second.parent._report_rect
            head = next(l for l in labels if l.text=='场景')
            assert not hasattr(head.parent, '_report_rect') and tuple(head.color)[:3] == tuple(hex_rgb(MUTED))
        if kind == '帧率测试总结':
            assert '5m25s' in words and '1%Low（全程）' in words and '末次比首次+20.0MB' in words
            assert not any(x in text for x in ('游戏信息面板', 'RSS', '字节', '应用提交间隔'))
        if kind == '帧率测试历史':
            assert '5m25s' in text
            assert '每次投入弹珠数' not in text and '按全程最慢' not in text
            assert len(popup.content.children) == 3
            assert abs(popup._history_scroll.y-popup._history_actions.top-dp(8)) < 1
            assert all(labels[0].text.split() == ['12-15', '01:33'] for _, labels, _ in popup._history_rows)
        if kind == '性能测试':
            if w >= dp(320) and sp(1) <= dp(1)*1.01:
                assert any(l.text == '单核弹珠物理测试 5 轮，间隔 5 秒。' for l in labels), text
            buttons = sorted((l for l in labels if l.text in ('单核','双核','多核','历史')), key=lambda l:l.x)
            assert [b.text for b in buttons] == ['单核','双核','多核','历史']
            assert len({b.y for b in buttons}) == 1
            assert '约需100秒' in words and '100秒内' not in words and '1～30分钟可选' in words
        for body in (c for c in popup.content.children if isinstance(c, Results)):
            assert body.height > dp(100)
            assert any(tuple(l.color)[:3] == tuple(hex_rgb(GOLD)) for l in labels)
            if normal_portrait and kind in ('快速测试详情','高压测试详情','性能测试','游戏信息'):
                assert body.rows.height <= body.height+1, (kind, body.rows.height, body.height)
            if kind == '游戏信息':
                assert '音频准备耗时1190ms' in words and '启动后2420ms' in words
                assert '音频就绪检测2ms' in words and '冷启动总耗时2422ms' in words
                assert '无音频加载' not in words and '音效就绪：101/101' in words
            if kind not in ('性能测试', '游戏信息'):
                assert any(tuple(l.color)[:3] == tuple(hex_rgb(MINT)) for l in labels)
            if kind in ('快速测试详情', '高压测试详情'):
                assert body.font == sp(14)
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
        raw = [29085,29122,29076,29114,28688,28548,28583,28564,28249,28209,
               28159,28412,28266,28324,28087,28124,27973,28088,28220,27992,
               27495,27316,27115,26806,26784,27080,27139,27020,26916,26793,
               26857,26545,26735,26793,26506]
        points = [round(x/2) for x in raw]
        multi = dict(hp, engine=ENGINE, mode='multi', workers=16, worker_usage=99.7,
                     mean=27791*500, min=26153*500, group_means=[x*500 for x in raw],
                     freq_min=3200, battery_mean=36., battery_min=36., battery_max=36.,
                     power_mean=None, power_plugged=True, power_series=[], ppw=None,
                     device='2201123C / Android 15', time='2026-12-19 00:16')
        check('多核分数', lambda:root._show_hp_detail(multi), host, w, h, points)
        long_run = dict(multi, sec=1800, score_method='seconds_v2', group_start_s=0,
                        group_end_s=1800, score_end_s=1795, group_sec=45,
                        group_means=[x*500 for x in raw+raw[:5]])
        check('30分钟详情', lambda:root._show_hp_detail(long_run), host, w, h, points+points[:5])
        check('时长选择', lambda:root._show_hp_duration('multi'), host, w, h)
        trimmed = dict(multi, sec=1800, score_method='seconds_v3', group_start_s=25,
                       group_end_s=1775, score_start_s=25, score_end_s=1775, group_sec=50)
        check('30分钟有效计分', lambda:root._show_hp_detail(trimmed), host, w, h, points)
        new_quick = dict(quick, phys_engine=ENGINE, phys_fps=1135796, phys_sample_wall_s=4,
                         flight_physics_ms=15.2, flight_simulations=4990/15.2,
                         phys_fps_runs=[1138184,1133407,1130000,1139900,1137500])
        check('快速分数', lambda:root._show_bench_detail(new_quick), host, w, h,
              [1138,1133,1130,1140,1138])
        check('帧率上限设定', root._show_fps_cap_settings, host, w, h)
        check('性能测试', root._show_bench_menu, host, w, h)
        from danzhu.audio.bus import Sfx
        audio = Sfx(enabled=False)
        audio.out = SimpleNamespace(mode='named', name='SoundPool')
        audio.backend_count = lambda: 101
        audio._expected, audio._n_bank = 101, 40
        audio.named = {str(i) for i in range(40)} | {'voice_'+str(i) for i in range(61)}
        audio._total_ms, audio._no_audio_ms = 2422, 2420
        audio.bake_ms, audio.ready_ms = 1190, 2
        with patch.object(root, 'sfx', audio), \
                patch('danzhu.ui.bench._live_power_temp_line', return_value='温度：36.0 度'), \
                patch('danzhu.ui.bench._live_cpu_freq_line',
                      return_value='CPU：[color=ffcc22]6[/color] 核　　可跑核 0-5\n'
                                   '核 0-5　[color=ffcc22]3200[/color]M，频率利用[color=ffcc22]100.0[/color]%') as cpu:
            check('游戏信息', root._show_startup_info, host, w, h)
            count = cpu.call_count
            pump()
            pump()
            assert count > 1 and cpu.call_count == count

        check('轮次设置', root._show_round_settings, host, w, h)
        print('PASS:', w, h, '14 windows')

    for width, height in ((320,568),(360,640),(360,780),(540,960)):
        Window.size = (int(dp(width)),int(dp(height)))
        pump()
        cases(Window, *Window.size)
    layer = LandLayer()
    layer.angle = 90
    Window.size = (int(dp(640)), int(dp(360)))
    pump()
    with patch.object(App,'get_running_app',return_value=SimpleNamespace(layer=layer)):
        cases(layer, Window.height, Window.width)
    from danzhu.ui.playtest import _duration
    for seconds, expected in [(0, '0s'), (47, '47s'), (60, '1m0s'), (182.9, '3m2s'),
                              (3599, '59m59s'), (3600, '1h0m0s'), (3723, '1h2m3s'),
                              (5999, '1h39m59s'), (6000, '1h40m0s')]:
        assert _duration(seconds) == expected
    negative = root._hp_body(dict(hp, decay=2.1), history=True)
    assert any(getattr(w, 'text', '')=='下降 2.1%' and tuple(w.color)[:3]==tuple(hex_rgb(CORAL))
               for w in negative.walk())


if __name__ == '__main__':
    main()
