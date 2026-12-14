"""旧设置兼容、发射轨迹只读验证和整局对照。"""
from copy import deepcopy
import json
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from danzhu import config as C
from danzhu.audio.synth import shared_rng, SFX_SEED
from danzhu.fx.ball_motion import ball_draw_pose
from danzhu.game import Game


def launch(power=1., path=None):
    game = Game(wall_clock=lambda: 0., voice_duration=lambda _: .1,
                config_path=(lambda: str(path)) if path else None)
    game.start_charge()
    game.power = power
    game.launch()
    return game


class LaunchMotionTests(unittest.TestCase):
    def test_legacy_setting_is_ignored_and_removed_on_next_save(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'config.json'
            for legacy in (True, False, 'true', 1, None):
                data = dict(launch_extrapolation=legacy, balance=4321, bet=50,
                            fps_cap_setting=165, prefer_fast_cores=False)
                path.write_text(json.dumps(data), encoding='utf-8')
                g = Game(config_path=lambda: str(path))
                self.assertFalse(hasattr(g, 'launch_extrapolation'))
                self.assertFalse(hasattr(g, 'set_launch_extrapolation'))
                g._save_config()
                saved = json.loads(path.read_text(encoding='utf-8'))
                self.assertNotIn('launch_extrapolation', saved)
                for key in ('balance', 'bet', 'fps_cap_setting', 'prefer_fast_cores'):
                    self.assertEqual(saved[key], data[key])

    def test_old_enabled_save_draws_the_same_as_clean_install(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'config.json'
            for rate in (60, 120, 144, 165, 240, 400):
                path.write_text('{"launch_extrapolation": true}', encoding='utf-8')
                random.seed(42)
                current = launch()
                random.seed(42)
                legacy = launch(path=path)
                for _ in range(int(rate * .4)):
                    current.step(1/rate)
                    legacy.step(1/rate)
                    self.assertEqual(ball_draw_pose(legacy), ball_draw_pose(current))
                    self.assertGreaterEqual(ball_draw_pose(legacy)[1], legacy.ball.y)

    def test_drawing_does_not_mutate_ball_events_clock_or_random_state(self):
        game = launch()
        game.step(1/120)
        before = deepcopy({k:getattr(game.ball,k,None) for k in game.ball.__slots__})
        clocks = game.now, game.frame, game._accumulator
        rng = random.getstate(), shared_rng().getstate()
        events = list(game._ev)
        first = ball_draw_pose(game)
        for _ in range(10):
            self.assertEqual(ball_draw_pose(game), first)
        self.assertEqual(before, {k:getattr(game.ball,k,None) for k in game.ball.__slots__})
        self.assertEqual(clocks, (game.now,game.frame,game._accumulator))
        self.assertEqual(rng, (random.getstate(),shared_rng().getstate()))
        self.assertEqual(events, game._ev)

    def test_sampling_does_not_change_flight_events_or_settlement(self):
        def trace(draw, seed, power, intervals):
            random.seed(seed)
            shared_rng().seed(SFX_SEED)
            C._ARC_FRAME = 0
            game = launch(power)
            rows = []
            for i in range(4000):
                events = game.step(intervals[i % len(intervals)])
                if draw:
                    ball_draw_pose(game)
                ball = {k:getattr(game.ball,k,None) for k in game.ball.__slots__ if k not in ('born','item','_rng')}
                rows.append(deepcopy((game.state,ball,game.balance,game.plays,game.hits,game.round_plays,
                                     [tuple(getattr(e,k) for k in e.__slots__) for e in events])))
                if game.state == 'ready' and i > 25:
                    break
            return rows, random.getstate(), shared_rng().getstate()
        count = frames = 0
        with patch('time.time', return_value=0.0):
            for intervals in [(1/hz,) for hz in (30,60,90,120,144,165,240)] + [(1/120,1/90,1/165,1/60,.1,1/144)]:
                for seed in range(3):
                    for power in (.05,.2,.5,1.0):
                        original = trace(False,seed,power,intervals)
                        rendered = trace(True,seed,power,intervals)
                        self.assertEqual(original, rendered, (intervals,seed,power))
                        count += 1
                        frames += len(rendered[0])
        print('MATCH sampled vs headless scenarios=%d frames=%d' % (count,frames))


if __name__ == '__main__':
    unittest.main()
