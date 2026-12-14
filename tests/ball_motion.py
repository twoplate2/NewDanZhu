"""弹珠子步轨迹、绘制时刻和物理一致性。无须安卓设备。"""
import math
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from danzhu import config as C
from danzhu.fx.ball_motion import BallMotion, ball_draw_pose
from danzhu.game import Game
from danzhu.geo import build_geo
from danzhu.physics import advance_flight, launch_ball


def launch(seed=24, power=1.):
    random.seed(seed)
    g = Game(wall_clock=lambda: 0., voice_duration=lambda _: .1)
    g.start_charge()
    g.power = power
    g.launch()
    g.take_events()
    return g


class BallMotionTests(unittest.TestCase):
    def test_capture_is_observational_even_at_low_or_high_power(self):
        geo = build_geo()
        for seed in range(12):
            power = (.15, .5, .85, 1.)[seed % 4]
            a, b = [launch_ball(power, random.Random(seed)) for _ in range(2)]
            motion = BallMotion(b)
            for frame in range(1600):
                C._ARC_FRAME = frame
                slot = advance_flight(a, geo)
                C._ARC_FRAME = frame
                self.assertEqual(slot, advance_flight(b, geo, motion))
                self.assertEqual(motion.points[motion.count][:2], [a.x, a.y])
                for field in a.__slots__:
                    if field not in ('born', '_rng'):
                        self.assertEqual(getattr(a, field, None), getattr(b, field, None), field)
                if slot is not None:
                    break
                self.assertEqual(motion.count, C.SUBSTEPS)
                a.events = b.events = 0
                a.amp.clear()
                b.amp.clear()
            self.assertIsNotNone(slot)
            self.assertEqual(a._rng.getstate(), b._rng.getstate())

    def test_each_actual_frame_uses_a_new_pose_including_after_contact(self):
        for rates in ((60,), (90,), (120,), (144,), (165,), (240,), (165, 137, 158, 90, 120, 144)):
            g = launch()
            previous = None
            comparisons = hits = 0
            for i in range(2400):
                dt = 1 / rates[i % len(rates)]
                events = g.step(dt)
                if g.state != 'flying':
                    break
                if not g._crossed:
                    continue
                pose = ball_draw_pose(g)
                self.assertEqual(pose, ball_draw_pose(g))
                if previous is not None:
                    comparisons += 1
                    move = math.dist(previous[:2], pose[:2])
                    self.assertGreater(move, 1.e-8, (rates, i))
                    self.assertLess(move, C.VMAX * dt + 1., (rates, i))
                hits += any(e.kind == 'collision' and e.data['ev'] & C.EV_PEG for e in events)
                previous = pose
            self.assertGreater(comparisons, 80)
            self.assertGreater(hits, 0)

    def test_rebound_follows_the_contact_point_and_angle_wrap(self):
        g = launch()
        b, motion = g.ball, g.ball_motion
        b.x, b.y = 100., 200.
        motion.begin(b)
        # 同一个主步先向右移动再反弹，两个端点重合。跨整个主步连线会把反弹抹掉。
        for i, x in enumerate((101, 102, 103, 102, 101, 100)):
            b.x = x
            if i == 2:
                b.spin = math.tau - .6
            motion.record(b, (118., 200.) if i == 2 else None)
        for phase, expected in ((0, 100), (2.5, 102.5), (3, 103), (3.5, 102.5), (6, 100)):
            g._accumulator = phase * C.FIXED_DT / C.SUBSTEPS
            x, y, spin = ball_draw_pose(g)
            self.assertAlmostEqual(x, expected)
            self.assertEqual(y, 200.)
            self.assertAlmostEqual(spin, -.1 * max(0., phase - 3))
        self.assertEqual(motion.contacts[0][:2], (3, (118., 200.)))

    def test_catch_up_landing_and_reset_do_not_reuse_stale_points(self):
        g = launch()
        g.step(.20)
        self.assertEqual(g.ball_motion.start, (C.MAX_STEPS_PER_FRAME-1)*C.SUBSTEPS)
        for _ in range(3000):
            g.step(1/165)
            if g.state == 'landing':
                break
        self.assertEqual(g.state, 'landing')
        self.assertEqual(g.ball_motion.points[g.ball_motion.count][1], C.FLOOR - C.BALL_R)
        for _ in range(100):
            x, y, spin = ball_draw_pose(g)
            self.assertLessEqual(y, C.FLOOR - C.BALL_R + 1.e-8)
            self.assertTrue(math.isfinite(x + y + spin))
            g.step(1/165)
        g = launch()
        g.step(.025)
        g.reset_balance(False)
        self.assertIsNone(g.ball_motion)
        self.assertEqual(ball_draw_pose(g)[:2], (g.ball.x, g.ball.y))
        g.park_ball(False)
        self.assertEqual(ball_draw_pose(g), (C.PLUNGER_X, C.PLUNGER_Y, 0.))
        g = launch(power=.05)
        for _ in range(600):
            g.step(1/165)
            self.assertEqual(ball_draw_pose(g)[0], C.PLUNGER_X)
            if g.state == 'ready':
                break
        self.assertEqual(g.state, 'ready')
        self.assertIsNone(g.ball_motion)

    def test_original_launch_has_no_prediction_then_moves_monotonically(self):
        for hz in (60, 120, 144, 165, 240):
            for power in (.15, .5, 1.):
                g = launch(power=power)
                y = g.ball.y
                for _ in range(hz):
                    g.step(1/hz)
                    if g.ball.arc_ease is not None:
                        break
                    _, new_y, _ = ball_draw_pose(g)
                    if g.now <= C.FIXED_DT + 1.e-10:
                        self.assertEqual(new_y, C.PLUNGER_Y)
                    else:
                        self.assertLess(new_y, y, (hz, power))
                    self.assertLess(y - new_y, C.LAUNCH_MAX/hz*1.05)
                    y = new_y
                self.assertIsNotNone(g.ball.arc_ease)


if __name__ == '__main__':
    unittest.main()
