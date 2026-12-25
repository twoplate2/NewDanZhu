"""检查实际滚动与横屏旋转后的绘制位置，保留未取整的布局和滚动进度。"""
from types import SimpleNamespace
from unittest.mock import patch

from bench_smoke import _boot


def main():
    _, clock, Clock = _boot()
    from kivy.app import App
    from kivy.core.window import Window
    from kivy.uix.widget import Widget
    from danzhu.ui.widgets import LandLayer, PixelScrollView

    layer = LandLayer()
    with patch.object(App, 'get_running_app', return_value=SimpleNamespace(layer=layer)):
        for angle, size in [(0, (540, 878)), (90, (879, 540)), (-90, (878, 541))]:
            Window.size = size
            layer.angle = angle
            view = PixelScrollView(size_hint=(None, None), size=(284.5, 318.25),
                                   pos=(50.4, 245.5), always_overscroll=False)
            child = Widget(size_hint=(None, None), size=(284.5, 318.25))
            view.add_widget(child)
            for content in ((284.5, 318.25), (284.5, 902.75), (1111.3, 318.25)):
                child.size = content
                for fraction in (0, .12345, .5, .8888, 1):
                    view.scroll_x = view.scroll_y = fraction
                    for _ in range(3):
                        clock.t += 1 / 60
                        Clock.tick()
                        Clock.tick_draw()
                    assert (view.scroll_x, view.scroll_y) == (fraction, fraction)
                    expected = (view.x - fraction*(child.width-view.width),
                                view.y - fraction*(child.height-view.height))
                    actual = view.g_translate.xy
                    assert all(abs(a-b) <= .50001 for a,b in zip(actual, expected)), (actual, expected)
                    physical = layer._to_win(*actual)
                    assert all(v == round(v) for v in physical), (angle, physical)
                    assert view.to_local(*view.to_parent(37, 82)) == (37, 82)
            print('PASS', angle, size)


if __name__ == '__main__':
    main()
