"""用实际 Kivy 排版验证菜单换行，不运行游戏或改写存档。"""
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kivy.core.text import Label
from danzhu.ui.bench import _bench_menu_desc
from danzhu.ui.reports import wrap_text
from danzhu.platform.benchcpu import quick_benchmark_seconds


class MenuLayoutTests(unittest.TestCase):
    def test_native_lines_fit_and_preserve_all_text(self):
        for width in (220, 275, 440, 700):
            for size in (15, 19.5, 30):
                for title, duration, descriptions in _bench_menu_desc():
                    for original in (title, duration, *descriptions):
                        if not original:
                            continue
                        with self.subTest(width=width, size=size, original=original):
                            text = wrap_text(original, width-2, size)
                            label = Label(text=text, font_size=size, text_size=(width, None), halign='left')
                            label.refresh()
                            lines = label._cached_lines
                            self.assertEqual(len(lines), len(text.splitlines()))
                            rendered = [''.join(w.text for w in line.words) for line in lines]
                            self.assertEqual(re.sub(r'\s+', '', ''.join(rendered)), re.sub(r'\s+', '', original))
                            for line, row in zip(lines, rendered):
                                self.assertLessEqual(line.w, width)
                                self.assertNotRegex(row.lstrip(), r'^[，。、：；！？]')
                            for term in ('CPU', '功耗', '测试', '信息', '单核', '浮点', '帧率', '散热', '5 秒'):
                                if term in original:
                                    self.assertIn(term, text)

    def test_schedule(self):
        quick, sustained, frames = _bench_menu_desc()
        self.assertEqual(quick[:2], ('快速测试', '约需 100 秒'))
        self.assertEqual(quick[2][1], '单核弹珠物理测试 5 轮，间隔 5 秒。')
        self.assertEqual(quick_benchmark_seconds(), 44.5)
        self.assertEqual(quick_benchmark_seconds(runs=1), 6.5)
        self.assertEqual(sustained[:2], ('高压测试', '1～30 分钟可选'))
        self.assertEqual(frames[0], '帧率测试')


if __name__ == '__main__':
    unittest.main()
