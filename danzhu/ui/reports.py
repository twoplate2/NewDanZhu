"""性能测试结果和详情共用的排版。数值与单位作为一个整体排入栏内。"""
import re

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from ..config import COL_BALL, COL_TEXT, hex_rgb
from .text import fit_font_size, text_px

GOLD = COL_BALL
MINT = '#83dfcd'
BLUE = '#94c5ff'
CORAL = '#ffab91'
MUTED = '#b4c2d8'
BACK = '#111c2e'
RENDER_BAND = '#203e58'
CPU_BAND = '#523b28'
AMBER = '#ffd39d'
ALT = '#30343c'
LINE = '#66758a'


def _pin_rect(widget, *_):
    widget._report_rect.pos = widget.pos
    widget._report_rect.size = widget.size


def shade(widget, color):
    with widget.canvas.before:
        Color(*hex_rgb(color))
        widget._report_rect = Rectangle(pos=widget.pos, size=widget.size)
    widget.bind(pos=_pin_rect, size=_pin_rect)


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


def style_popup(popup):
    popup.background = ''
    popup.background_color = hex_rgb(BACK) + (1,)
    popup.separator_color = hex_rgb(LINE) + (1,)
    popup.title_color = hex_rgb(GOLD) + (1,)


# 优先保留日期、数字和单位、指标名称。过长的设备名最后才逐字拆开。
_WORDS = re.compile(
    r'\d{4}-\d{2}-\d{2}|\d{1,2}:\d{2}(?::\d{2})?|(?:\d+h)?(?:\d+m)?\d+s|'
    r'[+-]?\d+(?:[.,]\d+)*(?: ?(?:% Low|%|帧/秒|步/秒|MHz|MB|ms|W|秒|帧|次|度|轮|步|个))?|'
    r'（[^（）]+）|飞行模拟|平均|散热|休息|计算|运行|高压测试|快速测试|飞行|[a-zA-Z][a-zA-Z0-9_.-]*|单核|浮点|功耗|帧率|频率|温度|测试|性能|信息|模拟|游戏|采样|记录|.'
)


def wrap_text(text, width, size):
    """按实际字宽换行，明确换行的位置在窗口变宽后可以还原。"""
    lines = []
    for para in text.split('\n'):
        if text_px(para, size) <= width:
            lines.append(para)
            continue
        # 两句都能完整放下时在语义边界换行，避免最后只余一个单位或半个括号。
        breaks = [m.end() for m in re.finditer(r'[，：。]|　', para)]
        choices = [(para[:i].strip(), para[i:].strip()) for i in breaks]
        pairs = [(a, b) for a, b in choices if a and b and
                 max(text_px(a, size), text_px(b, size)) <= width]
        if pairs:
            lines.extend(min(pairs, key=lambda parts: abs(len(parts[0])-len(parts[1]))))
            continue
        words = []
        for word in _WORDS.findall(para):
            if words and word in '，。、：；！？）)':
                words[-1] += word
            else:
                words.append(word)
        current = ''
        for word in words:
            pieces = [word] if text_px(word, size) <= width else word
            for piece in pieces:
                if current and text_px(current + piece, size) > width:
                    lines.append(current.rstrip())
                    current = ''
                current += piece if current else piece.lstrip()
        lines.append(current.rstrip())
    return '\n'.join(lines)


def wrap_live_text(text, width, size):
    """实时读数的颜色标签没有宽度。需要换行时保留完整的核号、频率和百分比。"""
    lines = []
    for line in text.splitlines():
        def fits(value):
            plain = re.sub(r'\[/?color[^\]]*\]', '', value)
            return text_px(plain, size) <= width
        if fits(line):
            lines.append(line)
            continue
        current = ''
        for part in re.split(r'(?<=，)|(?<!　)(?=　)', line):
            if current and not fits(current + part):
                lines.append(current.strip())
                current = ''
            current += part if current else part.lstrip()
        lines.append(current.strip())
    return '\n'.join(lines)


def _widths(room, weights, minimum):
    """先满足列宽比例。个别列不够时借用同行的余量。"""
    widths = [room * w / sum(weights) for w in weights]
    extra = room - sum(minimum)
    if extra >= 0 and any(w < m for w, m in zip(widths, minimum)):
        return [m + extra * w / sum(weights) for w, m in zip(weights, minimum)]
    return widths


def _label(cell, size, align):
    text, color = cell if isinstance(cell, tuple) else (cell, COL_TEXT)
    return Label(text=str(text), font_size=size, color=hex_rgb(color)+(1,),
                 size_hint_x=None, halign=align, valign='middle')


def divider(widget, *, above=False):
    """历史表头和注释之间的分隔线，画在原有的间距内。"""
    with widget.canvas.after:
        Color(*hex_rgb(LINE))
        bar = Rectangle()
    def update(*_):
        bar.size = (widget.width, max(1, dp(1)))
        bar.pos = (widget.x, widget.top + dp(2) if above else widget.y - dp(2))
    widget.bind(pos=update, size=update)
    update()


class Results(ScrollView):
    """原字号排版。正文超高时滚动，标题与底部操作始终可见。"""
    def __init__(self, size=14):
        super().__init__(do_scroll_x=False, bar_width=dp(3), always_overscroll=False,
                         bar_color=hex_rgb(BLUE)+(.85,), bar_inactive_color=hex_rgb(LINE)+(.8,))
        self.font = sp(size)
        self.preferred_width = 0
        self.rows = BoxLayout(orientation='vertical', size_hint_y=None)
        self.rows.bind(minimum_height=self.rows.setter('height'))
        self.add_widget(self.rows)

    def line(self, *cells, weights=None, align='left', bg=None, height=20, bold_first=False):
        row = BoxLayout(size_hint_y=None, height=dp(height), spacing=dp(3))
        if bg:
            shade(row, bg)
        weights = weights or [1] * len(cells)
        labels = []
        for i, cell in enumerate(cells):
            label = _label(cell, self.font, align if isinstance(align, str) else align[i])
            label.bold = bold_first and i == 0
            labels.append(label)
            row.add_widget(label)
        original = [label.text for label in labels]
        minimum = [text_px(label.text, self.font, label.bold) + 2 for label in labels]
        self.preferred_width = max(self.preferred_width, sum(minimum) + row.spacing * (len(cells)-1))

        def layout(*_):
            room = row.width - row.spacing * (len(cells) - 1)
            if room < dp(80):
                return
            widths = _widths(room, weights, minimum)
            # 长设备名、时刻等放不进同一行时，让每一项独占一行。
            stack = len(cells) == 2 and sum(minimum) > room
            row.orientation = 'vertical' if stack else 'horizontal'
            for i, (label, text, width) in enumerate(zip(labels, original, widths)):
                # 两项放不下时，第二行也从左侧开始，避免一左一右的阶梯。
                if stack:
                    label.halign = 'left'
                else:
                    label.halign = align if isinstance(align, str) else align[i]
                label.width = room + row.spacing if stack else width
                label.text = wrap_text(text, label.width - 2, self.font)
                label.text_size = (label.width, None)
                label.texture_update()
                label.size_hint_y = None if stack else 1
                label.height = max(dp(height), label.texture_size[1])
            heights = [w.height for w in labels]
            row.height = sum(heights) + row.spacing if stack else max(heights)
        row.bind(width=layout)
        self.rows.add_widget(row)
        return row

    def note(self, text, color=MUTED):
        if text:
            self.line((text, color))

    def meta(self, record, history):
        device = str(record.get('device') or '').strip()
        stamp = record.get('time') if history else ''
        if device and stamp:
            self.line((device, MUTED), (stamp, MUTED), align=('left', 'right'), weights=(1.7, 1))
        elif device or stamp:
            self.line((device or stamp, MUTED), height=23)

    def rule(self, height=10):
        row = BoxLayout(size_hint_y=None, height=dp(height))
        with row.canvas:
            Color(*hex_rgb(LINE))
            bar = Rectangle()
        def update(*_):
            bar.pos = (row.x, round(row.center_y))
            bar.size = (row.width, max(1, dp(1)))
        row.bind(pos=update, size=update)
        self.rows.add_widget(row)

    def table(self, rows, weights, *, striped=False, row_headers=False):
        """短表统一量列宽。成绩数字必须完整显示，不能靠横向拖动找最后一列。"""
        gap = dp(3)
        grid = BoxLayout(orientation='vertical', size_hint_y=None)
        grid.bind(minimum_height=grid.setter('height'))
        columns = len(weights)
        minimum = [0] * columns
        data = []
        for i, cells in enumerate(rows):
            row = FloatLayout(size_hint_y=None)
            if striped and i % 2 == 0:
                shade(row, ALT)
            entries = []
            for j, cell in enumerate(cells):
                label = _label(cell, self.font, 'center')
                label.size_hint_y = None
                label.texture_update()
                minimum[j] = max(minimum[j], label.texture_size[0] + 2)
                entries.append((label, label.text))
                row.add_widget(label)
            data.append((row, entries))
            grid.add_widget(row)
        natural = sum(minimum) + (columns-1)*gap
        self.preferred_width = max(self.preferred_width, natural)

        def layout(*_):
            width = grid.width
            if width < dp(80):
                return
            separate = row_headers and natural > width
            first = 1 if separate else 0
            # 正常为时间段和 5 个成绩同行；大字号先将时间段移到数字上方。
            # 连 5 个数字也排不下时按整格换行，保持从左到右的顺序。
            count = columns - first
            if separate:
                cell_width = max(minimum[1:])
                count = max(1, min(count, int((width+gap)/(cell_width+gap))))
                widths = [(width - (count-1)*gap)/count] * count
            else:
                widths = _widths(width - (columns-1)*gap, weights, minimum)
            for row, entries in data:
                bands = []
                if separate:
                    bands.append((entries[:1], [width]))
                for start in range(first, len(entries), count):
                    bands.append((entries[start:start+count], widths))
                placed = []
                y = 0
                for cells, sizes in bands:
                    x, height = 0, dp(20)
                    for (label, original), size in zip(cells, sizes):
                        label.width = size
                        label.text = wrap_text(original, size-2, self.font)
                        label.texture_update()
                        height = max(height, label.texture_size[1])
                        placed.append((label, x, y))
                        x += size + gap
                    for label, _ in cells:
                        label.height = height
                    y += height
                row.height = y
                for label, x, top in placed:
                    label.pos_hint = {'x': x/width, 'top': 1-top/y}
        grid.bind(width=layout)
        self.rows.add_widget(grid)
        layout()


def open_result(popup, body, buttons, *, width=.90, pad=10, title_size=19, title_color=COL_TEXT):
    """按真实内容高度缩短弹窗。旋转和保存报告后重新量取正文与固定区域。"""
    content = popup.content
    popup.title_align = 'center'
    popup.title_color = hex_rgb(title_color)+(1,)
    content.padding = (dp(pad), dp(1), dp(pad), dp(7))
    content.spacing = dp(5)
    fonts = [(btn, btn.font_size) for btn in buttons.children]

    def fit(*_):
        layer = getattr(App.get_running_app(), 'layer', None)
        vw, vh = Window.size
        if getattr(layer, 'angle', 0):
            vw, vh = vh, vw
        # Popup 自带一层内边距，之外才是 content.padding。按实际字体和数值
        # 测得的行宽留出正文空间，给滚动条和取整留余量，再决定两侧边距。
        grid = content.parent.parent
        inset = grid.padding[0] + grid.padding[2]
        target = body.preferred_width + dp(6)
        popup.width = min(vw * .96, max(vw * width, target + inset + dp(2*pad)))
        side = max(dp(2), min(dp(pad), (popup.width - inset - target)/2))
        content.padding = (side, dp(1), side, dp(7))
        popup.title_size = fit_font_size(popup.title, sp(title_size), popup.width - dp(48))
        # 不用上次布局的 content.height 反推本次所需高度。
        container = content.parent
        chrome = grid.padding[1] + grid.padding[3] + sum(
            c.height for c in grid.children if c is not container)
        popup.height = min(vh * .95, content.minimum_height + chrome + body.rows.height + dp(1))
        for btn, size in fonts:
            if btn.width > dp(20):
                btn.font_size = fit_font_size(btn.text, size, btn.width - dp(4), btn.bold)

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
