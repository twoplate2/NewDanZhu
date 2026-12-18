"""模拟高帧率提交，从快速测试按钮跑到成绩弹窗。CPU 计时用固定样本代替。"""
import json
import sys
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch

from bench_smoke import _boot


def main(rates):
    root, clock, Clock = _boot(keep_frame=True)
    from kivy.core.window import Window
    from kivy.uix.button import Button
    from danzhu.bench.low_runtime import ACTIVE
    from danzhu.ui import bench as B
    from danzhu.ui.widgets import RotPopup

    clock.time_ns = lambda: int(clock.t * 1e9)
    root._load_veil = None
    Clock._max_fps = 0

    def pump():
        for _ in range(22):
            clock.t += 1/60
            Clock.tick()

    def popup():
        opened = [p for p in Window.children if isinstance(p, RotPopup) and p._is_open]
        assert len(opened) == 1, [p.title for p in opened]
        return opened[0]

    def click(text):
        button, = [w for w in popup().content.walk() if isinstance(w, Button) and w.text == text]
        button.dispatch('on_release')

    def sample(hz, *, frame_limit=None, event_limit=None):
        assert popup() is root._bench_menu_popup
        click('开始快速测试')
        Clock._max_fps = hz
        capture = None
        for _ in range(hz * 121):
            clock.t += 1/hz
            Clock.tick()
            if capture is None:
                capture = ACTIVE[0]
                if capture is None:
                    continue
                if frame_limit is not None:
                    capture.max_records = frame_limit
                if event_limit is not None:
                    capture.max_events = event_limit
            if not capture.active:
                break
            # 真实的游戏帧、装杯与计时逻辑；只模拟 GPU 绘制和提交返回。
            capture.draw()
            root._on_flip(Window)
            if capture.active:
                capture.submit(clock.t, clock.t + .0001)
        assert capture is not None and not capture.active and ACTIVE[0] is None
        Clock._max_fps = 0
        pump()
        assert not root.game._bench_running and not root.game._low_no_save
        assert not root._bench_menu_popup._is_open
        return capture

    pump()
    root.game_area.win_fx._prepare_batch()
    root._show_bench_menu()
    pump()
    with ExitStack() as stack:
        for name in ('_cpufreq_start', '_cpufreq_stop', '_bench_pin_fast_cpus',
                     '_bench_restore_cpu_affinity', '_bench_raise_thread_priority',
                     '_bench_restore_thread_priority', '_bench_fps_lock_on', '_bench_fps_lock_off'):
            stack.enter_context(patch.object(B, name, return_value=None))
        stack.enter_context(patch.object(B, '_PREBAKE_DONE', [True]))
        stack.enter_context(patch.object(B, '_freq_sampler_start', side_effect=lambda: ([], [False])))
        stack.enter_context(patch.object(B, 'BackgroundThread',
                                         side_effect=lambda target, daemon: SimpleNamespace(start=target)))
        cpu = stack.enter_context(patch.object(B, 'benchmark_trajectories',
                                               return_value=(1, 60, [6000], [.01])))
        for limits, reason, message in ((dict(frame_limit=4), 'buffer_overflow', '帧间隔记录已满'),
                                        (dict(event_limit=1), 'event_buffer_overflow', '事件记录已满')):
            previous = list(root.bench_history)
            capture = sample(400, **limits)
            assert not capture.summary['valid'] and reason in capture.reasons
            if 'frame_limit' in limits:
                assert len(root._flip_times) == 5 and len(capture.frames) == 4
                assert capture.lost_frames == 1 and not capture.lost_events
            else:
                assert len(capture.events) == 1 and capture.lost_events and not capture.lost_frames
            assert not cpu.called and root.bench_history == previous
            assert popup().title == '快速测试未完成'
            assert any(message in getattr(w, 'text', '') for w in popup().content.walk())
            click('关闭')
            pump()
            print('PASS:', reason, 'failure popup, no score, return to menu', flush=True)
        for hz in rates:
            cpu.reset_mock()
            before = len(root.bench_history)
            capture = sample(hz)
            assert capture.summary['valid'] and capture.summary['complete'], capture.reasons
            assert 'launch_extrapolation' not in capture.meta['settings']
            assert [s['multiplier'] for s in capture.shots] == [5, 10, 20, 50, 100]
            assert not capture.lost and len(capture.frames) > 20_000
            assert len(root._flip_times) == len(capture.frames) + 1
            assert len(root._bench_frames) == len(capture.frames)
            assert abs(root._render_fps - hz) < .01
            cpu.assert_called_once()
            assert len(root.bench_history) == before + 1
            record = root.bench_history[-1]
            assert record['flight_count'] == 5 and record['flight_steps'] > 0
            assert record['flight_physics_ms'] > 0 and 'margin' not in record
            assert abs(record['flight_simulations'] -
                       record['flight_ms']/record['flight_physics_ms']) < 1e-6
            assert record['flight_simulations'] == capture.flight_stats()['flight_simulations']
            exported = root._bench_history_text().splitlines()
            csv_row = next(line for line in exported if line.startswith('1,'))
            json_row = json.loads(next(line for line in exported if line.startswith('{')))
            for key, value in zip(('flight_physics_ms', 'flight_simulations'), csv_row.split(',')[-2:]):
                assert float(value) == json_row[key] == record[key]
            assert popup().title == '快速测试结果'
            click('关闭')
            pump()
            assert popup() is root._bench_menu_popup
            print('PASS:', hz, 'FPS', len(capture.frames), 'intervals', len(capture.events),
                  'events, five shots -> CPU -> result -> history -> menu', flush=True)


if __name__ == '__main__':
    main([int(arg) for arg in sys.argv[1:]] or [360, 400, 480])
