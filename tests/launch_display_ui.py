"""真实帧率设置控件：移除模式选择后，滑条、性能核、确认和取消仍正常。"""
import json
from pathlib import Path
import tempfile

from bench_smoke import _boot


def main():
    root, clock, Clock = _boot()
    from kivy.core.window import Window
    from kivy.uix.button import Button
    from kivy.uix.label import Label
    from kivy.uix.slider import Slider
    from kivy.uix.switch import Switch
    from kivy.uix.togglebutton import ToggleButton
    from danzhu.config import FPS_CAP_OPTIONS
    from danzhu.game import Game

    def pump():
        for _ in range(20):
            clock.t += 1/60
            Clock.tick()

    with tempfile.TemporaryDirectory(prefix='danzhu_launch_ui_') as directory:
        path = Path(directory)/'config.json'
        root.game._config_path = lambda: str(path)
        root.game._save_cfg = None
        assert not hasattr(root.game, 'launch_extrapolation')
        for width, height in ((320,568),(360,640),(540,960)):
            Window.size = (width,height)
            before = root.game.fps_cap_setting
            requested = 165 if before != 165 else 120
            for confirm in (False, True):
                root._show_fps_cap_settings()
                popup = Window.children[0]
                pump()
                widgets = list(popup.content.walk())
                assert not any(isinstance(w, ToggleButton) for w in widgets)
                assert not any(word in getattr(w, 'text', '') for w in widgets
                               for word in ('原始显示', '发射段外推', '仅调整发射通道', '用于对比'))
                slider, = [w for w in widgets if isinstance(w, Slider)]
                switch, = [w for w in widgets if isinstance(w, Switch)]
                assert switch.active == root.game.prefer_fast_cores
                slider.value = FPS_CAP_OPTIONS.index(requested)
                pump()
                assert root.game.fps_cap_setting == before
                assert popup.y >= -1 and popup.top <= Window.height + 1
                for widget in popup.content.walk():
                    if isinstance(widget, Button):
                        assert widget.y >= popup.y-1 and widget.top <= popup.top+1,(widget.text,widget.pos)
                        widget.texture_update()
                        assert widget.texture_size[0] <= widget.width+1,(widget.text,widget.width)
                    if isinstance(widget, Label) and widget.text.startswith('关闭：系统调度'):
                        widget.texture_update()
                        assert widget.texture_size[1] <= widget.height+1
                next(w for w in popup.walk() if isinstance(w,Button) and w.text == ('确定' if confirm else '取消')).dispatch('on_release')
                pump()
                assert root.game.fps_cap_setting == (requested if confirm else before)
                if confirm:
                    assert Game(config_path=lambda: str(path)).fps_cap_setting == requested
                    assert 'launch_extrapolation' not in json.loads(path.read_text(encoding='utf8'))
                popup.dismiss(animation=False)
        print('PASS: no launch options, FPS confirm/cancel, persistence and 320/360/540 layouts')


if __name__ == '__main__':
    main()
