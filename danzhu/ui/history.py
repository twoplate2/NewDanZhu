"""快速测试和高压测试的单条历史管理。"""
import json
import os
import tempfile

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.uix.textinput import TextInput

from ..config import COL_BALL, COL_BTN_OFF, COL_DARKRED, hex_rgb
from .widgets import RotPopup


# 游戏字体是裁剪过的子集，用户输入需要完整中文字库。
NOTE_FONT = next((path for path in (
    '/system/fonts/NotoSansCJK-Regular.ttc', '/system/fonts/NotoSansSC-Regular.otf',
    '/system/fonts/DroidSansFallback.ttf', 'C:/Windows/Fonts/msyh.ttc',
) if os.path.isfile(path)), 'Roboto')
BLUE = '#335985'


def note_units(char):
    return 1 if char.isascii() else 2


def clip_note(text, used=0):
    result = []
    for char in text:
        if not char.isprintable():
            continue
        used += note_units(char)
        if used > 10:
            break
        result.append(char)
    return ''.join(result)


def save_records(path, records):
    """写入完成再替换旧文件，避免删除或移动时留下半份历史。"""
    temp = None
    try:
        with tempfile.NamedTemporaryFile('w', dir=os.path.dirname(path), delete=False) as f:
            temp = f.name
            json.dump(records[-100:], f)
        os.replace(temp, path)
        return True
    except (OSError, ValueError, TypeError):
        if temp:
            try:
                os.remove(temp)
            except OSError:
                pass
        return False


class NoteInput(TextInput):
    """拼音预编辑不占备注长度，按选字后的内容计数。"""

    def clear_preedit(self):
        if self._ime_composition:
            self.window_on_textedit(None, '')

    def keyboard_on_textinput(self, window, text):
        # SDL 有时会先提交汉字，随后才发空的 textedit。先移除临时拼音。
        self.clear_preedit()
        super().keyboard_on_textinput(window, text)


class DetailCell(ButtonBehavior, Label):
    pass


class NoteButton(Button):
    def __init__(self, record):
        super().__init__(background_normal='', size_hint_x=None,
                         background_color=hex_rgb(BLUE)+(1,))
        with self.canvas.after:
            Color(1, 1, 1, .88)
            self.dots = [Ellipse(size=(dp(2.5), dp(2.5))) for _ in range(3)]
        self.bind(pos=self.place_dots, size=self.place_dots)
        self.note = clip_note(str(record.get('note') or ''))
        self.caption(sp(15))

    def place_dots(self, *_):
        for i, dot in enumerate(self.dots):
            dot.pos = self.right-dp(7), self.center_y+dp(5)*(i-1)-dot.size[1]/2

    def caption(self, font):
        self.text = self.note or '更多'
        self.bold = not self.note
        self.font_name = NOTE_FONT if self.note else 'Roboto'
        self.font_size = font
        self.padding = (0, 0, dp(9), 0)
        if self.note:
            self.texture_update()
            available = max(1, self.width-dp(14))
            if self.texture_size[0] > available:
                self.font_size *= available/self.texture_size[0]


def action(text, callback, color=BLUE):
    button = Button(text=text, font_size=sp(16), background_normal='',
                    background_color=hex_rgb(color)+(1,))
    button.bind(on_release=callback)
    return button


class RecordPanel(RotPopup):
    """所有退出方式在弹窗计数减少前尝试保存，失败时保留输入。"""
    save_note = None

    def dismiss(self, *args, **kwargs):
        if self.save_note and not self.save_note():
            return False
        super().dismiss(*args, **kwargs)
        return True


def manage(host, table, records, source, save, reopen, detail, button):
    rows = table._history_rows
    index = next(i for i, row in enumerate(rows) if row[2] is button)
    row, labels, _ = rows[index]
    record = records[index]
    stamp = ' '.join(labels[0]._history_text.split())
    score, _, extra = labels[table.primary]._history_text.partition('\n')
    mode = '  ' + extra if table.primary == 1 and extra else ''
    summary = f'{stamp}  {score}{mode}'
    vw, vh = host._veq()
    box = BoxLayout(orientation='vertical', spacing=dp(7), padding=(dp(10), 0, dp(10), dp(10)))
    panel = RecordPanel(title='', title_size=0, content=box, size_hint=(None, None),
                        width=min(vw*.94, dp(400)), height=min(vh*.94, dp(330)),
                        separator_height=0)
    toolbar = BoxLayout(size_hint_y=None, height=dp(42))
    toolbar.add_widget(Widget(size_hint_x=None, width=dp(68)))
    toolbar.add_widget(Label(text='记录管理', bold=True, font_size=sp(18),
                             color=hex_rgb(COL_BALL)+(1,)))
    box.add_widget(toolbar)
    header = Label(font_size=sp(14))
    box.add_widget(header)
    box.add_widget(Label(text='备注（最多5个汉字或10个字母）', font_size=sp(14)))
    field = NoteInput(text=button.note, multiline=False, font_name=NOTE_FONT,
                      font_size=sp(17), padding=(dp(10), dp(7)), size_hint_y=1.3)
    field.input_filter = lambda text, undo: clip_note(text, sum(map(note_units, field.text)))
    def editing(_, focused):
        host._editing_note = focused
        if not focused:
            field.clear_preedit()

    field.bind(focus=editing)
    box.add_widget(field)
    moves = BoxLayout(spacing=dp(7), size_hint_y=1.3)
    options = BoxLayout(spacing=dp(7), size_hint_y=1.3)
    box.add_widget(moves)
    box.add_widget(options)

    def refresh():
        up.disabled = index == 0
        down.disabled = index == len(records)-1
        header.text = f'{summary}   ({index+1}/{len(records)})'
        header.texture_update()
        if header.texture_size[0] > panel.width-dp(54):
            header.font_size *= (panel.width-dp(54))/header.texture_size[0]

    def move(delta):
        nonlocal index
        target = index+delta
        if not 0 <= target < len(records):
            return
        # 文件仍按测试时间追加、淘汰。未手动排过的新记录默认在最上面。
        old = [r.get('display_order') for r in records]
        records.insert(target, records.pop(index))
        for rank, item in enumerate(records):
            item['display_order'] = rank
        if not save():
            records.insert(index, records.pop(target))
            for item, rank in zip(records, old):
                if rank is None:
                    item.pop('display_order', None)
                else:
                    item['display_order'] = rank
            header.text = '保存失败，请重试'
            return
        rows.insert(target, rows.pop(index))
        inner = row.parent
        inner.remove_widget(row)
        inner.add_widget(row, index=len(rows)-1-target)
        index = target
        refresh()
        Clock.schedule_once(lambda dt: table._history_scroll.scroll_to(row, animate=False), 0)

    def save_note():
        field.clear_preedit()
        note = clip_note(field.text).strip()
        if note != button.note:
            old = record.get('note')
            if note:
                record['note'] = note
            else:
                record.pop('note', None)
            if not save():
                if old is None:
                    record.pop('note', None)
                else:
                    record['note'] = old
                header.text = '保存失败，请重试'
                return False
            button.note = note
            button.caption(labels[0].font_size)
        return True

    panel.save_note = save_note

    def show_detail(*_):
        if panel.dismiss():
            detail(record)

    def confirm(*_):
        field.focus = False
        body = BoxLayout(orientation='vertical', padding=dp(10), spacing=dp(8))
        dialog = RotPopup(title='删除记录', title_align='center', content=body,
                          size_hint=(None, None), width=panel.width, height=min(vh*.92, dp(260)),
                          separator_height=0)
        message = Label(text=summary+'\n'+clip_note(field.text).strip()+'\n删除后无法恢复',
                        font_name=NOTE_FONT, font_size=header.font_size, halign='center')
        body.add_widget(message)
        buttons = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        body.add_widget(buttons)

        def delete(btn):
            btn.disabled = True
            pos = next(i for i, item in enumerate(source) if item is record)
            source.pop(pos)
            if not save():
                source.insert(pos, record)
                message.text = '保存失败，请重试'
                btn.disabled = False
                return
            panel.save_note = None  # 已删除的记录不再保存备注
            dialog.dismiss()
            panel.dismiss()
            table.dismiss(animation=False)
            updated = reopen()
            if updated._history_rows:
                adjacent = updated._history_rows[min(index, len(updated._history_rows)-1)][0]
                Clock.schedule_once(lambda dt: updated._history_scroll.scroll_to(adjacent, animate=False), .15)

        buttons.add_widget(action('取消', dialog.dismiss, COL_BTN_OFF))
        buttons.add_widget(action('确认删除', delete, COL_DARKRED))
        dialog.open()

    up = action('上移', lambda *_: move(-1))
    down = action('下移', lambda *_: move(1))
    moves.add_widget(up)
    moves.add_widget(down)
    options.add_widget(action('详情', show_detail, COL_BTN_OFF))
    options.add_widget(action('完成', panel.dismiss, '#3563d1'))
    delete_button = action('删除', confirm, COL_DARKRED)
    delete_button.size_hint_x = None
    delete_button.width = dp(68)
    delete_button.font_size = sp(14)
    toolbar.add_widget(delete_button)
    button.background_color = hex_rgb('#987024')+(1,)
    def closed(*_):
        field.focus = False
        button.background_color = hex_rgb(BLUE)+(1,)

    panel.bind(on_dismiss=closed)
    refresh()
    panel.open()
