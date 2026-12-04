"""카메라. 차를 정가운데 두면 앞이 잘 안 보여서 달리는 방향으로 조금 앞을 비춤.
rotate 모드면 angle도 차 방향을 따라감 (실제 회전은 states.py render_rotated)
"""
import math

import config
from car import angle_difference


class Camera:
    def __init__(self, x, y, world_w, world_h):
        # 화면 가운데에 올 월드 좌표
        self.x = float(x)
        self.y = float(y)
        self.world_w = world_w
        self.world_h = world_h
        # rotate용. None이면 첫 update에서 차 방향으로 맞춤
        self.angle = None

    def update(self, dt, car):
        # 목표 = 차 위치 + 속도 방향으로 조금 앞 (LOOKAHEAD_MAX까지)
        look_x = car.vx * config.LOOKAHEAD_TIME
        look_y = car.vy * config.LOOKAHEAD_TIME
        length = math.hypot(look_x, look_y)
        if length > config.LOOKAHEAD_MAX:
            look_x = look_x / length * config.LOOKAHEAD_MAX
            look_y = look_y / length * config.LOOKAHEAD_MAX
        target_x = car.x + look_x
        target_y = car.y + look_y

        # 조금씩 따라감
        # 0.2 같은 고정 비율로 하면 FPS 따라 속도가 달라져서 1 - exp(-k*dt)로 함
        k = 1.0 - math.exp(-config.CAMERA_SMOOTH * dt)
        self.x += (target_x - self.x) * k
        self.y += (target_y - self.y) * k

        # 화면 각도도 같은 식으로 따라감
        if config.CONTROL_MODE == "rotate":
            if self.angle is None:
                self.angle = car.heading
            diff = angle_difference(self.angle, car.heading)
            self.angle += diff * (1.0 - math.exp(-config.CAMERA_TURN_SMOOTH * dt))

    def top_left(self):
        """화면 왼쪽 위의 월드 좌표. 맵 밖은 안 보이게 clamp"""
        sw = config.SCREEN_W
        sh = config.SCREEN_H

        x0 = self.x - sw / 2
        x0 = max(x0, 0)
        x0 = min(x0, self.world_w - sw)

        y0 = self.y - sh / 2
        y0 = max(y0, 0)
        y0 = min(y0, self.world_h - sh)

        return int(x0), int(y0)
