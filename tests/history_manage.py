"""实际点击两种历史的控件，检查备注、顺序和单条删除。"""
from unittest.mock import patch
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

    assert clip_note('abcdefghijk') == 'abcdefghij'
    assert clip_note('冷机测试中啊') == '冷机测试中'
    assert clip_note('AB冷机12345') == 'AB冷机1234'
    Window.size = (320, 568)
    for kind in ('bench', 'hp'):
        show = getattr(root, f'_show_{kind}_history')
        load = getattr(root, f'_load_{kind}_history')
        save = getattr(root, f'_save_{kind}_history')
        items = [dict(time='2026-12-19 01:43', mode='single', phys_fps=1000, mean=1000)
                 for _ in range(3)]
        setattr(root, kind+'_history', items)
        assert save()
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
        assert find('删除').y > find('下移').top
        assert find('删除').center_x > find('记录管理').center_x
        assert find('详情').y == find('完成').y
        assert find('完成').top < find('下移').y
        from kivy.uix.label import Label
        summary = next(w.text for w in Window.children[0].walk()
                       if isinstance(w, Label) and '12-19' in w.text)
        assert '%' not in summary and 'V2' not in summary
        field = next(w for w in Window.children[0].walk() if isinstance(w, TextInput))
        field.focus = True
        pump()
        # 两种提交顺序都必须正确。长拼音不占用最终的 10 个字符额度。
        Window.dispatch('on_textedit', 'lengji')
        Window.dispatch('on_textedit', 'lengjiceshizhong')
        assert not root._on_key_down(Window, 32)
        assert not root._on_key_up(Window, 32)
        Window.dispatch('on_textinput', '冷机测试中')
        Window.dispatch('on_textedit', '')
        pump()
        assert field.text == '冷机测试中', field.text
        field.select_all()
        Window.dispatch('on_textedit', 'lengji')
        Window.dispatch('on_textedit', '')
        Window.dispatch('on_textinput', '冷机')
        Window.dispatch('on_textinput', 'AB12345')
        pump()
        assert field.text == '冷机AB1234', field.text
        press('下移')
        press('下移')
        assert find('下移').disabled and popup._history_rows[-1][2] is first
        press('上移')
        press('完成')
        assert not root._editing_note
        assert first.text == '冷机AB1234' and first.texture_size[0] <= first.width
        assert items[-1]['note'] == first.text
        popup.dismiss(animation=False)
        load()
        items = getattr(root, kind+'_history')
        items.append(dict(items[0], note='WWWWWWWWWW'))
        items[-1].pop('display_order')
        popup = show()
        pump()
        assert [r[2].text for r in popup._history_rows] == ['WWWWWWWWWW','更多','冷机AB1234','更多']
        wide = popup._history_rows[0][2]
        assert wide.texture_size[0] <= wide.width, (wide.texture_size, wide.size)
        press('冷机AB1234')
        press('删除')
        press('取消')
        assert len(items) == 4
        press('删除')
        press('确认删除')
        assert len(items) == 3
        assert all(r.get('note') != '冷机AB1234' for r in getattr(root, kind+'_history'))
        press('WWWWWWWWWW')
        field = next(w for w in Window.children[0].walk() if isinstance(w, TextInput))
        field.text = '自动保存'
        panel = Window.children[0]
        with patch('danzhu.ui.history.save_records', return_value=False):
            panel._handle_keyboard(Window, 27)
            pump()
            assert panel._is_open and items[-1]['note'] == 'WWWWWWWWWW'
        panel._handle_keyboard(Window, 27)
        pump()
        assert items[-1]['note'] == '自动保存'
        press('自动保存')
        field = next(w for w in Window.children[0].walk() if isinstance(w, TextInput))
        field.text = ''
        from kivy.tests.common import UnitTestTouch
        outside = UnitTestTouch(1, 1)
        panel = Window.children[0]
        panel.on_touch_down(outside)
        panel.on_touch_up(outside)
        pump()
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
