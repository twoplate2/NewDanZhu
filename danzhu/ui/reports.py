"""性能测试结果和详情共用的排版。数值与单位作为一个整体排入栏内。"""
import re

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from ..config import COL_BALL, COL_TEXT, hex_rgb
from .text import fit_font_size, text_px

GOLD = COL_BALL
MINT = '#74dfc7'
BLUE = '#94c5ff'
CORAL = '#ffab91'
MUTED = '#acbdd5'
BACK = '#111c2e'
BAND = '#1b2b43'
ALT = '#16253a'
LINE = '#30435d'


def _pin_rect(widget, *_):
    widget._report_rect.pos = widget.pos
    widget._report_rect.size = widget.size


def shade(widget, color):
    with widget.canvas.before:
        Color(*hex_rgb(color))
        widget._report_rect = Rectangle(pos=widget.pos, size=widget.size)
    widget.bind(pos=_pin_rect, size=_pin_rect)


def _fit_cell(label, *_):
    if label.width <= dp(4):
        return
    width = label.width - dp(3)
    label.font_size = min(fit_font_size(part, label._report_size, width, label.bold)
                          for part in label.text.split('\n'))


def _cell(text, size, color=COL_TEXT, bold=False, align='center', weight=1.):
    label = Label(text=str(text), color=hex_rgb(color)+(1,), bold=bold,
                  font_size=size, size_hint_x=weight, halign=align, valign='middle')
    label._report_size = size
    # 仅限定水平对齐，不让 SDL 在单位或数字内部自动折行。
    def layout(w, *_):
        _fit_cell(w)
        w.text_size = (w.width, None)
    label.bind(width=layout)
    return label


def _height(value):
    return max(dp(value), sp(value))


def fit_phrases(label):
    """静态说明只在标点、分隔符和括号前换行。长短语适配可用宽度。"""
    original, base = label.text, label.font_size

    def arrange(w, *_):
        width = w.width - dp(4)
        if width < dp(30):
            return
        lines = []
        for part in original.split('\n'):
            line = ''
            for chunk in re.split(r'(?<=[，,。；;])|(?=[(（])|(?<=　)|(?<= / )', part):
                if line and text_px(line + chunk, base) > width:
                    lines.append(line.strip())
                    line = ''
                line += chunk
            lines.append(line.strip())
        w.text = '\n'.join(lines)
        w.font_size = min(fit_font_size(line, base, width) for line in lines)
        w.text_size = (w.width, None)
    label.bind(width=arrange)
    arrange(label)
    return label


class Results(ScrollView):
    """标题和操作按钮固定，正文在小屏上可滚动。"""
    def __init__(self):
        super().__init__(do_scroll_x=False, bar_width=dp(3), always_overscroll=False,
                         bar_color=hex_rgb(BLUE)+(.85,), bar_inactive_color=hex_rgb(LINE)+(.8,))
        self.rows = BoxLayout(orientation='vertical', padding=(0, 0, dp(6), dp(3)),
                              size_hint_y=None, spacing=dp(2))
        self.rows.bind(minimum_height=self.rows.setter('height'))
        self.add_widget(self.rows)

    def _line(self, height, color=None, pad=4):
        row = BoxLayout(size_hint_y=None, height=_height(height),
                        padding=(dp(pad), 0), spacing=dp(6))
        if color:
            shade(row, color)
        self.rows.add_widget(row)
        return row

    def meta(self, record, history):
        device = str(record.get('device') or '').strip()
        if history and device and record.get('time') and len(device) <= 23:
            row = self._line(24)
            row.add_widget(_cell(device, sp(12), MUTED, align='left', weight=.55))
            row.add_widget(_cell(record['time'], sp(12), MUTED, align='right', weight=.45))
            return
        if device:
            self.note(device)
        if history and record.get('time'):
            self.note(record['time'])

    def note(self, text, color=MUTED, size=13):
        """设备信息按分隔符分行，数值和单位、括号内说明各自保持完整。"""
        if not text:
            return
        label = Label(text=str(text), font_size=sp(size), color=hex_rgb(color)+(1,),
                      halign='left', valign='middle', size_hint_y=None, height=_height(22))
        label.bind(texture_size=lambda w, ts: setattr(w, 'height', max(_height(22), ts[1]+dp(3))))
        self.rows.add_widget(fit_phrases(label))

    def highlights(self, left, right):
        row = self._line(62, BAND)
        for (caption, value), tint in zip((left, right), (GOLD, MINT)):
            col = BoxLayout(orientation='vertical', padding=dp(2))
            col.add_widget(_cell(caption, sp(13), MUTED))
            val = _cell(value, sp(21), tint, bold=True)
            val.size_hint_y = 1.35
            col.add_widget(val)
            row.add_widget(col)

    def section(self, caption, detail=''):
        self.rows.add_widget(BoxLayout(size_hint_y=None, height=dp(4)))
        rule = BoxLayout(size_hint_y=None, height=max(1, dp(.7)))
        shade(rule, LINE)
        self.rows.add_widget(rule)
        row = self._line(29)
        row.add_widget(_cell(caption, sp(14), BLUE, True, 'left', 1.12))
        if detail:
            row.add_widget(_cell(detail, sp(12), MUTED, align='right'))

    def pair(self, label, value, tint=COL_TEXT, ratio=.56):
        row = self._line(25)
        row.add_widget(_cell(label, sp(14), MUTED, align='left', weight=ratio))
        row.add_widget(_cell(value, sp(14), tint, align='right', weight=1-ratio))

    def grid(self, rows):
        for i, cells in enumerate(rows):
            line = self._line(24, BAND if i % 2 else ALT, pad=5)
            for text in cells:
                line.add_widget(_cell(text, sp(14)))

    def numbers(self, values):
        """按行读取；35 组排成七行五列，旧版 36 个样本用四列。"""
        if not values:
            self.note('未采到')
            return
        cols = 4 if len(values) == 36 else 5
        rows = [list(values[i:i+cols]) for i in range(0, len(values), cols)]
        rows[-1] += [''] * (cols - len(rows[-1]))
        self.grid(rows)


def style_popup(popup):
    popup.background = ''
    popup.background_color = hex_rgb(BACK) + (1,)
    popup.separator_color = hex_rgb(LINE) + (1,)
    popup.title_color = hex_rgb(GOLD) + (1,)


def open_result(popup, body, buttons):
    """按真实内容高度缩短弹窗；超出视口时只滚动正文。"""
    style_popup(popup)
    content = popup.content
    popup.title_align = 'center'
    content.padding = (dp(9), 0, dp(9), dp(7))
    content.spacing = dp(7)
    def fit(*_):
        layer = getattr(App.get_running_app(), 'layer', None)
        vw, vh = Window.size
        if getattr(layer, 'angle', 0):
            vw, vh = vh, vw
        popup.width = min(vw * .96, dp(680))
        popup.title_size = fit_font_size(popup.title, sp(19), popup.width - dp(48))
        chrome = max(dp(20), min(dp(90), popup.height - content.height))
        popup.height = min(vh * .94, content.minimum_height + chrome + body.rows.height + dp(2))
        for btn in buttons.children:
            btn.font_size = fit_font_size(btn.text, sp(15), max(1, btn.width - dp(5)), btn.bold)
    trigger = Clock.create_trigger(fit, 0)
    def close(*_):
        Window.unbind(size=trigger)
        content.unbind(size=trigger, minimum_height=trigger)
        body.rows.unbind(height=trigger)
        trigger.cancel()
    Window.bind(size=trigger)
    content.bind(size=trigger, minimum_height=trigger)
    body.rows.bind(height=trigger)
    popup.bind(on_dismiss=close)
    fit()
    popup.open()
    trigger()
    return popup
