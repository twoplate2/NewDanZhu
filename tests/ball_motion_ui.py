"""用可控时钟驱动真实 Kivy 帧回调与画布，不手工调用游戏帧函数。"""
import random

from bench_smoke import _boot


def main():
    root, clock, Clock = _boot(keep_frame=True)
    from danzhu.game import Game
    from danzhu.fx.ball_motion import ball_draw_pose

    root._load_veil = None
    clock.time_ns = lambda: int(clock.t * 1e9)
    Clock._max_fps = 0.
    for _ in range(20):
        clock.t += 1/60
        Clock.tick()
    area = root.game_area
    for rates in ((60,), (120,), (144,), (165,), (240,), (165, 137, 158, 60, 90, 120, 144, 240)):
        random.seed(135)
        game = Game(wall_clock=lambda: 0., voice_duration=lambda _: .1)
        root.game = area.model = game
        game.start_charge()
        game.power = .85
        game.launch()
        previous = None
        intervals = changes = 0
        for i in range(4000):
            last = game.frame
            clock.t += 1/rates[i % len(rates)]
            Clock.tick()
            assert game.frame == last + 1, (rates, i, last, game.frame)
            if game.state != 'flying':
                break
            if not game._crossed:
                continue
            cx, cy = area._ball_rot.origin[:2]
            x, y, _ = ball_draw_pose(game)
            assert abs(cx - area._px(x)) < .001 and abs(cy - area._py(y)) < .001
            if previous is not None:
                intervals += 1
                changes += int(previous != (cx, cy))
            previous = cx, cy
        assert game.state == 'landing' and intervals > 90 and changes == intervals
        print('PASS: Kivy', rates, 'position changes', changes, '/', intervals)


if __name__ == '__main__':
    main()
