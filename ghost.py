"""고스트 녹화/재생

물리 60Hz 중 4번에 1번만 저장 (GHOST_HZ=15). 물리 간격이 고정이라 k번째 = 정확히 k/15초 시점임.
재생은 t*15 앞뒤 두 점을 선형 보간함.
"""
import math

import config
from car import angle_difference, get_ghost_sprites, sprite_index

# 60 // 15 = 4
RECORD_EVERY = config.PHYSICS_HZ // config.GHOST_HZ


class GhostRecorder:
    def __init__(self):
        self.frames = []        # (x, y, heading) 리스트
        self.step_count = 0

    def step(self, car):
        if self.step_count % RECORD_EVERY == 0:
            # 파일 크기 줄이려고 반올림
            x = round(car.x, 1)
            y = round(car.y, 1)
            heading = round(car.heading, 3)
            self.frames.append((x, y, heading))
        self.step_count += 1

    def finish_lap(self):
        """이번 랩 기록 돌려주고 리셋함"""
        lap_frames = self.frames
        self.frames = []
        self.step_count = 0
        return lap_frames


class GhostPlayer:
    def __init__(self, frames):
        self.frames = frames

    def pose(self, t):
        """랩 t초 시점 고스트 위치. 기록 끝났으면 None"""
        position = t * config.GHOST_HZ
        i = int(position)
        if i < 0 or i + 1 >= len(self.frames):
            return None

        x0, y0, h0 = self.frames[i]
        x1, y1, h1 = self.frames[i + 1]

        # 리스폰으로 순간이동한 구간은 보간하면 이상해서 그냥 앞 점을 씀
        if math.hypot(x1 - x0, y1 - y0) > config.GHOST_SNAP_DIST:
            return x0, y0, h0

        ratio = position - i
        x = x0 + (x1 - x0) * ratio
        y = y0 + (y1 - y0) * ratio
        # 각도는 그냥 빼면 350->10도에서 한 바퀴 돌아버림
        h = h0 + angle_difference(h0, h1) * ratio
        return x, y, h

    def draw(self, frame, t, cam_x, cam_y):
        p = self.pose(t)
        if p is None:
            return
        x, y, h = p
        sprite = get_ghost_sprites()[sprite_index(h)]

        sx = int(x - cam_x - sprite.width / 2)
        sy = int(y - cam_y - sprite.height / 2)

        # 화면 밖이면 skip
        if -sprite.width < sx < frame.width and -sprite.height < sy < frame.height:
            frame.paste(sprite, (sx, sy), sprite)
