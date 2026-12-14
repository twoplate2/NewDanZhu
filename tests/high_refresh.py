"""不依赖安卓设备，模拟 SDL Surface 重建、系统降档和高刷请求回读。"""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from danzhu.platform import device as D


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.surface = Mock()
        self.sdl = Mock()
        self.sdl.getNativeSurface.return_value = self.surface
        self.win = Mock()
        self.win.getAttributes.return_value = SimpleNamespace()
        modes = ((1, 1600, 2560, 60.), (2, 1600, 2560, 165.))
        patched = patch.multiple(
            D, platform='android', _DISPLAY_CHECK=[None], _DISPLAY_PROBE_AT=[0.],
            _BENCH_FPS_LOCK=[0], _SDL_ACTIVITY=[self.sdl], _DISPLAY_STATUS=[{}],
            _FPS_INFO=[60., 165., 165.], _FPS_USER_CAP=[240],
            _DISPLAY_MODE_CACHE=[((0, 1600, 2560), 0., modes)])
        patched.start()
        self.addCleanup(patched.stop)

    def test_android_30_uses_surface_and_does_not_keep_lower_mode(self):
        D._submit_display_request(self.win, 0, 144., 30, 144.)
        self.surface.setFrameRate.assert_called_once_with(144., 0)
        attrs = self.win.getAttributes.return_value
        self.assertEqual((attrs.preferredDisplayModeId, attrs.preferredRefreshRate), (0, 0.))
        self.assertEqual(D.display_request_status()['surface'], 'submitted')

    def test_old_android_and_invalid_surface_keep_window_mode(self):
        D._submit_display_request(self.win, 2, 165., 29, 165.)
        self.sdl.getNativeSurface.assert_not_called()
        self.surface.isValid.return_value = False
        D._submit_display_request(self.win, 2, 165., 35, 165.)
        self.surface.setFrameRate.assert_not_called()
        self.assertEqual(D.display_request_status()['surface'], 'not_ready')
        self.assertEqual(self.win.setAttributes.call_count, 2)
        self.assertEqual(self.win.getAttributes.return_value.preferredDisplayModeId, 2)

    def test_surface_and_window_fail_independently(self):
        self.surface.setFrameRate.side_effect = RuntimeError()
        D._submit_display_request(self.win, 2, 165., 36, 165.)
        self.assertEqual(D.display_request_status()['surface_error'], 'RuntimeError')
        self.assertEqual(D.display_request_status()['window'], 'mode')
        self.surface.setFrameRate.side_effect = None
        self.win.setAttributes.side_effect = RuntimeError()
        D._submit_display_request(self.win, 2, 165., 36, 165.)
        self.assertEqual(D.display_request_status()['surface'], 'submitted')
        self.assertEqual(D.display_request_status()['window'], 'failed')

    def test_retry_once_then_only_read_back_and_cancel_on_pause(self):
        from kivy.clock import Clock
        previous = Clock._max_fps
        self.addCleanup(setattr, Clock, '_max_fps', previous)
        with patch.object(D, '_screen_hz', return_value=60.), \
                patch.object(D, '_request_android_high_hz', return_value=(165., 165.)) as request, \
                patch.object(Clock, 'schedule_once', side_effect=lambda fn, dt: SimpleNamespace(fn=fn, cancel=Mock())):
            D._apply_fps_cap()
            first = D._DISPLAY_CHECK[0]
            first.fn(.6)
            self.assertEqual(request.call_count, 2)
            second = D._DISPLAY_CHECK[0]
            second.fn(.6)
            self.assertEqual(request.call_count, 2)
            self.assertEqual(D._FPS_INFO, [60., 165., 165.])
            self.assertEqual(Clock._max_fps, 165.)
            D.cancel_display_check()
            second.cancel.assert_called_once()
            self.assertIsNone(D._DISPLAY_CHECK[0])

    def test_charge_recovers_from_low_peak_and_respects_user_and_benchmark(self):
        with patch.object(D, '_screen_hz', return_value=60.) as read, \
                patch.object(D, '_apply_fps_cap') as apply, \
                patch.object(D.time, 'monotonic', side_effect=[10., 11., 13., 16.]):
            D._FPS_INFO[:] = [60., 60., 60.]
            D.check_refresh_on_charge()
            D.check_refresh_on_charge()
            self.assertEqual(read.call_count, 1)
            apply.assert_called_once()
            D._FPS_USER_CAP[0] = 60
            D.check_refresh_on_charge()
            D._FPS_USER_CAP[0] = 240
            D._FPS_INFO[:] = [165., 165., 165.]
            read.return_value = 165.
            D.check_refresh_on_charge()
            D._BENCH_FPS_LOCK[0] = 1
            D.check_refresh_on_charge()
            self.assertEqual(read.call_count, 3)
            self.assertEqual(apply.call_count, 1)


if __name__ == '__main__':
    unittest.main()
