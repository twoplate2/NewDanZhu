"""弹簧动画和弹珠显示回归；不改弹珠碰撞尺寸。"""

import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from danzhu import config as C
from danzhu.ui.game_area import GameArea
from danzhu.ui import text as T
from danzhu.game import Game
from danzhu.fx.launch_motion import launch_draw_position
from danzhu.fx.ball_motion import ball_draw_pose
from kivy.graphics import Rectangle, RoundedRectangle


class Counted:
    def __init__(self):
        self.writes = 0

    def __setattr__(self, name, value):
        if name in ("points", "rgb"):
            self.writes += 1
        object.__setattr__(self, name, value)


class MotionTests(unittest.TestCase):
    def test_peg_flash_squash_and_spin_follow_drawn_contact(self):
        game = Game()
        area = GameArea(SimpleNamespace(game=game))
        area.size = (C.CW * 2, C.CH * 2)
        area._redraw()
        game.start_charge()
        game.power = .85
        game.launch()
        peg = game.geo["pegs"][0]
        b, motion = game.ball, game.ball_motion
        b.x, b.y = peg[0], peg[1] - 18
        motion.begin(b)
        for n in range(6):
            b.y += 1 if n < 3 else -1
            if n == 2:
                b.spin, b.squash = .8, .95
            motion.record(b, peg if n == 2 else None)
        for phase in (2., 3., 4., 4., 5.):
            game._accumulator = phase * C.FIXED_DT / 6
            area.tick_draw(1 / 165)
            self.assertEqual(peg in area._peg_flash, phase >= 3.)
            x, y, angle = ball_draw_pose(game)
            self.assertAlmostEqual(area._ball_rot.angle, math.degrees(angle), places=4)
            for i, expected in enumerate((area._px(x), area._py(y))):
                self.assertAlmostEqual(area._ball_rot.origin[i], expected, places=3)
                self.assertAlmostEqual(area._ball_e.pos[i]+area._ball_e.size[i]/2, expected, places=3)
            if phase == 3.:
                self.assertGreater(area._ball_e.size[0], area._ball_e.size[1])
        self.assertEqual(len(motion.contacts), 0)
        self.assertEqual((b.spin,b.squash), (.8,.95))

    def test_launch_extrapolation_moves_only_position_and_rotation_center(self):
        game = Game()
        area = GameArea(SimpleNamespace(game=game))
        game.start_charge()
        game.power = 1.0
        game.launch()
        game.step(1/120)
        physical = (game.ball.x, game.ball.y, game.ball.spin)
        for enabled in (False, True, False):
            game.launch_extrapolation = enabled
            x, y = launch_draw_position(game)
            self.assertEqual(y != game.ball.y, enabled)
            for scale in (.7, 1., 2.):
                area.size = (C.CW*scale, C.CH*scale)
                area.pos = (17, 29)
                area._redraw()
                area.tick_draw(1/120)
                cx = area._ball_e.pos[0] + area._ball_e.size[0]/2
                cy = area._ball_e.pos[1] + area._ball_e.size[1]/2
                self.assertAlmostEqual(cx, area._ox + x*area._s, places=3)
                self.assertAlmostEqual(cy, area._oyt - y*area._s, places=3)
                self.assertAlmostEqual(area._ball_rot.origin[0], cx, places=3)
                self.assertAlmostEqual(area._ball_rot.origin[1], cy, places=3)
                self.assertEqual(area._ball_rot.angle, 0)
                self.assertEqual((game.ball.x,game.ball.y,game.ball.spin), physical)

    def test_spring_30hz_rebounds_stable_color_and_no_idle_writes(self):
        for hz in (60, 120, 185):
            area = SimpleNamespace(model=SimpleNamespace(state="charging", power=1.0),
                _spring_power=0., _spring_vel=0., _spring_accum=0.,
                _spring_draw_key=None, _spring_color_key=None,
                _s=1., _ox=0., _oyt=660., _px=lambda x: x, _py=lambda y: 660-y,
                _spring_bars=[Counted() for _ in range(3)], _spring_bar_col=Counted())
            GameArea._tick_spring(area, 1/hz)
            area.model.state = "flying"
            colors = set()
            minimum = 0.
            previous = area._spring_power
            crossings = 0
            for frame in range(hz*3):
                GameArea._tick_spring(area, 1/hz)
                if previous * area._spring_power < 0:
                    crossings += 1
                previous = area._spring_power
                minimum = min(minimum, area._spring_power)
                colors.add(area._spring_bar_col.rgb)
                if not area._spring_power and not area._spring_vel:
                    break
            duration = (frame+1)/hz
            self.assertGreater(duration, 1.5)
            self.assertLess(duration, 2.2)
            self.assertGreaterEqual(crossings, 5)
            self.assertLessEqual(crossings, 6)
            self.assertLess(minimum, 0.0)
            self.assertEqual(len(colors), 1)
            self.assertLessEqual(area._spring_bars[0].writes, int(duration * 30) + 2)
            writes = [x.writes for x in area._spring_bars]+[area._spring_bar_col.writes]
            for _ in range(hz):
                GameArea._tick_spring(area, 1/hz)
            self.assertEqual(writes, [x.writes for x in area._spring_bars]+[area._spring_bar_col.writes])

    def test_size_is_visual_only_and_texture_is_cached_128(self):
        self.assertEqual(C.BALL_R, 9)
        self.assertEqual(C.ARC_VISUAL, 1.4)
        self.assertEqual(C.BALL_VIEW, 1.65)
        texture = T.ball_texture()
        self.assertEqual(texture.size, (128, 128))
        self.assertIs(T.ball_texture(), texture)

    def test_slot_text_larger_and_fits_all_multipliers(self):
        game=Game();game.multipliers=[2,3,5,10,20,50,100,0,5]
        area=GameArea(SimpleNamespace(game=game))
        for scale in (.5,.7,1.,2.):
            area.size=(C.CW*scale,C.CH*scale);area._redraw()
            first=[(tuple(r.pos),tuple(r.size)) for r in area._slot_txt_rects]
            for m,rect in zip(game.multipliers,area._slot_txt_rects):
                self.assertLessEqual(rect.size[0],(C.SLOT_W-6)*scale+.01)
                self.assertLessEqual(rect.size[1],(C.FLOOR_VIEW_Y-C.SLOT_TOP-5)*scale+.01)
                if m==5 and scale>=.7:
                    old=T.slot_text_tex(m,max(12,int(20*scale)))
                    self.assertGreater(rect.size[1],old.height)
            area._update_slots()
            self.assertEqual(first,[(tuple(r.pos),tuple(r.size)) for r in area._slot_txt_rects])

    def test_settled_ball_slots_and_dividers_share_visible_floor(self):
        game = Game()
        game.ball.y = C.FLOOR - C.BALL_R
        game.ball.squash = 1.0
        game.state = "landed"
        area = GameArea(SimpleNamespace(game=game))
        for scale in (0.7, 1.0, 2.0):
            area.size = (C.CW * scale, C.CH * scale)
            area._redraw()
            floor = area._ball_e.pos[1]
            slots = [i for i in area.canvas.children if isinstance(i, RoundedRectangle)]
            self.assertEqual(len(slots), C.NUM_SLOTS)
            for slot in slots:
                self.assertAlmostEqual(slot.pos[1], floor, places=4)
            dividers = [i for i in area.canvas.children if isinstance(i, Rectangle)
                        and abs(i.size[0] - C.DIV_W * scale) < 1e-4
                        and abs(i.size[1] - (C.FLOOR_VIEW_Y - C.DIV_TOP) * scale) < 1e-4]
            self.assertEqual(len(dividers), C.NUM_SLOTS - 1)
            for divider in dividers:
                self.assertAlmostEqual(divider.pos[1], floor, places=4)
        self.assertEqual(game.ball.y, C.FLOOR - C.BALL_R)

if __name__ == "__main__":
    unittest.main()
