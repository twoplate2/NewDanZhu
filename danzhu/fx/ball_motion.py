"""用最近一个完整物理步内的真实轨迹绘制弹珠。只读物理，不预测碰撞。"""

from collections import deque
import math

from ..config import FIXED_DT, SUBSTEPS
from .launch_motion import launch_draw_position


class BallMotion:
    """每发复用七个采样点。以子步为时间单位，接触前后使用同一条时间轴。"""

    def __init__(self, ball):
        self.ball = ball
        self.points = [[ball.x, ball.y, ball.spin] for _ in range(SUBSTEPS + 1)]
        self.start = -SUBSTEPS
        self.count = 0
        self.offset = 0.
        self.contacts = deque(maxlen=32)
        self.angle = self.target = ball.spin
        self.turn_left = 0

    def begin(self, ball):
        self.start += SUBSTEPS
        self.count = 0
        self.offset = 0.
        p = self.points[0]
        p[0], p[1], p[2] = ball.x, ball.y, self.angle

    def record(self, ball, peg=None):
        """在全部碰撞修正后调用。球面从接触时刻开始沿最短角度转动，持续一个主步。"""
        self.count += 1
        if self.turn_left:
            delta = math.remainder(self.target - self.angle, math.tau)
            self.angle += delta / self.turn_left
            self.turn_left -= 1
        if peg is not None:
            self.contacts.append((self.start + self.count, peg, ball.squash))
            self.target = ball.spin
            self.turn_left = SUBSTEPS
        p = self.points[self.count]
        p[0], p[1], p[2] = ball.x, ball.y, self.angle

    def linear_step(self, ball):
        """哑火和落袋回弹只有两个实测端点，不再做一遍物理。"""
        self.count = SUBSTEPS - 1
        self.record(ball)
        a, b = self.points[0], self.points[-1]
        for i in range(1, SUBSTEPS):
            p, u = self.points[i], i / SUBSTEPS
            p[0] = a[0] + (b[0] - a[0]) * u
            p[1] = a[1] + (b[1] - a[1]) * u
            p[2] = a[2] + (b[2] - a[2]) * u

    def phase(self, remainder):
        # 先落袋的物理步可能不到六个子步，之后留在地面，不能读上一步的旧数据。
        return min(self.count, max(0., (remainder + self.offset) * SUBSTEPS / FIXED_DT))

    def pose(self, game):
        if not self.count:
            x, y = launch_draw_position(game)
            return x, y, self.angle
        phase = self.phase(game._accumulator)
        i = min(int(phase), self.count - 1)
        f = phase - i
        a, b = self.points[i], self.points[i + 1]
        x = a[0] + (b[0] - a[0]) * f
        y = a[1] + (b[1] - a[1]) * f
        spin = a[2] + (b[2] - a[2]) * f
        # 可选的发射段外推在起飞时生效，提前在直线段内平滑交还给实测轨迹。
        # 按模拟时间过渡，避免导流弧处突然退回一个主步。
        if game.launch_extrapolation and game.state == 'flying' and self.start < 18 * SUBSTEPS:
            age = (self.start + phase) / SUBSTEPS
            u = min(1., max(0., (age - 6.) / 12.))
            _, predicted_y = launch_draw_position(game)
            y += (predicted_y - y) * (1. - u * u * (3. - 2. * u))
        return x, y, spin


def ball_draw_pose(game):
    b = game.ball
    motion = getattr(game, 'ball_motion', None)
    if motion is not None and motion.ball is b and game.state in ('flying', 'landing', 'misfire'):
        return motion.pose(game)
    return b.x, b.y, getattr(b, 'spin', 0.)
