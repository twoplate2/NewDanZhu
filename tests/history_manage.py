"""实际点击两种历史的控件，检查备注、顺序和单条删除。"""
from bench_smoke import _boot


def main():
    root, clock, Clock = _boot()
    from kivy.core.window import Window
    from kivy.uix.textinput import TextInput
    from danzhu.ui.history import clip_note

    def pump():
        for _ in range(18):
            clock.t += 1/60
            Clock.tick()
            Clock.tick_draw()

    def find(text):
        return next(w for w in Window.children[0].walk() if getattr(w, 'text', None) == text)

    def press(widget):
        if isinstance(widget, str):
            widget = find(widget)
        widget.dispatch('on_release')
        pump()

    assert clip_note('abcdefgh9') == 'abcdefgh'
    assert clip_note('冷机测试中') == '冷机测试'
    assert clip_note('AB冷机123') == 'AB冷机12'
    Window.size = (320, 568)
    for kind in ('bench', 'hp'):
        show = getattr(root, f'_show_{kind}_history')
        load = getattr(root, f'_load_{kind}_history')
        save = getattr(root, f'_save_{kind}_history')
        items = [dict(time='2026-12-19 01:43', mode='single', phys_fps=1000, mean=1000)
                 for _ in range(3)]
        setattr(root, kind+'_history', items)
        assert save()
        from unittest.mock import patch
        with patch.object(root, f'_show_{kind}_detail') as detail:
            popup = show()
            pump()
            first = popup._history_rows[0][2]
            press(popup._history_rows[0][1][0])
            assert detail.call_args.args[0] is items[-1]
            press(first)
            press('详情')
            assert detail.call_count == 2 and detail.call_args.args[0] is items[-1]
        press(first)
        assert find('上移').disabled
        field = next(w for w in Window.children[0].walk() if isinstance(w, TextInput))
        field.insert_text('冷机AB123')
        assert field.text == '冷机AB12', field.text
        press('下移')
        press('下移')
        assert find('下移').disabled and popup._history_rows[-1][2] is first
        press('上移')
        press('完成')
        assert first.text == '冷机AB12' and first.texture_size[0] <= first.width
        assert items[-1]['note'] == first.text
        popup.dismiss(animation=False)
        load()
        items = getattr(root, kind+'_history')
        items.append(dict(items[0], note='WWWWWWWW'))
        items[-1].pop('display_order')
        popup = show()
        pump()
        assert [r[2].text for r in popup._history_rows] == ['WWWWWWWW','更多','冷机AB12','更多']
        wide = popup._history_rows[0][2]
        assert wide.texture_size[0] <= wide.width, (wide.texture_size, wide.size)
        press('冷机AB12')
        press('删除')
        press('取消')
        assert len(items) == 4
        press('删除')
        press('确认删除')
        assert len(items) == 3
        assert all(r.get('note') != '冷机AB12' for r in getattr(root, kind+'_history'))
        press('WWWWWWWW')
        field = next(w for w in Window.children[0].walk() if isinstance(w, TextInput))
        field.text = ''
        press('完成')
        assert not items[-1].get('note')
        for _ in range(3):
            press('更多')
            press('删除')
            press('确认删除')
        load()
        assert not getattr(root, kind+'_history')
        press('关闭')
        print('PASS', kind)


if __name__ == '__main__':
    main()
