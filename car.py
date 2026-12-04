"""차 물리 + 그리기

heading은 라디안, 0이 오른쪽. 화면 y가 아래로 커져서 heading이 커지면 시계방향으로 돎.

속도는 매 스텝 앞(f)/옆(lat)으로 쪼개서 계산하고, lat 줄이는 게 타이어 접지력 역할임.
많이 줄이면 딱 붙어서 돌고 조금 줄이면 미끄러짐 -> 이게 드리프트임.

드리프트는 빠를 때 B + 조향. 접지력 낮추고 회전 늘리고, 옆으로 잃는 속도 대부분은 앞으로 돌려줌.
미끄러지는 동안 게이지가 참. 드리프트에 쓴 B는 한 번 뗄 때까지 브레이크로 안 먹음
(안 그러면 B 누른 채로 드리프트 끝나자마자 후진해버림).

absolute 모드는 조이스틱 방향으로 차를 돌리고 부스트는 가운데 버튼 (RaceState가 boost_request 켜줌)
"""
import math

from PIL import Image, ImageDraw

import config
from track import WALL, GRASS, SAND


def angle_difference(a, b):
    """a -> b 최단 회전각 (-pi ~ pi). 350도 -> 10도면 +20도가 나옴"""
    return (b - a + math.pi) % (2 * math.pi) - math.pi


# --- 스프라이트 ---
def make_sprites(color, alpha=255, with_shadow=True):
    """64방향 스프라이트 미리 만들기 (매 프레임 rotate하면 너무 느림)
    (차, 그림자) 리스트를 돌려줌
    """
    L = config.CAR_LENGTH
    W = config.CAR_WIDTH

    # 오른쪽이 앞
    body = Image.new("RGBA", (L, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(body)
    d.rounded_rectangle((0, 0, L - 1, W - 1), radius=3, fill=color + (255,), outline=(20, 20, 20, 255))
    d.rectangle((L - 9, 2, L - 6, W - 3), fill=(150, 200, 255, 255))   # 앞 유리
    d.rectangle((3, 3, 5, W - 4), fill=(110, 150, 200, 255))           # 뒷 유리
    d.line((7, W // 2, L - 11, W // 2), fill=(255, 255, 255, 255))     # 줄무늬

    # 고스트용 투명도
    if alpha < 255:
        table = []
        for a in range(256):
            table.append(a * alpha // 255)
        new_alpha = body.getchannel("A").point(table)
        body.putalpha(new_alpha)

    # 그림자
    shadow = Image.new("RGBA", (L, W), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((0, 0, L - 1, W - 1), radius=3, fill=(0, 0, 0, 90))

    sprites = []
    shadows = []
    for i in range(config.ROTATION_STEPS):
        # PIL은 반시계가 + 라서 부호를 반대로 함
        degree = -i * 360 / config.ROTATION_STEPS
        sprites.append(body.rotate(degree, resample=Image.BICUBIC, expand=True))
        if with_shadow:
            shadows.append(shadow.rotate(degree, resample=Image.BICUBIC, expand=True))
    return sprites, shadows


def sprite_index(heading):
    """heading -> 스프라이트 인덱스"""
    steps = config.ROTATION_STEPS
    return round(heading / (2 * math.pi) * steps) % steps


# 처음 쓸 때 한 번만 만듦
car_sprites = None
car_shadows = None
ghost_sprites = None


def get_car_sprites():
    global car_sprites, car_shadows
    if car_sprites is None:
        car_sprites, car_shadows = make_sprites((230, 50, 40))   # 빨간 차
    return car_sprites, car_shadows


def get_ghost_sprites():
    """고스트용 반투명 파란 차"""
    global ghost_sprites
    if ghost_sprites is None:
        ghost_sprites, _ = make_sprites((90, 170, 255), alpha=config.GHOST_ALPHA, with_shadow=False)
    return ghost_sprites


# --- 차 ---
class Car:
    def __init__(self, x, y, heading):
        get_car_sprites()
        self.gauge = 0.0          # 0 ~ BOOST_SEGMENTS
        self.reset(x, y, heading)

    def reset(self, x, y, heading):
        """위치/속도 리셋. 게이지는 일부러 안 건드림 (리스폰해도 유지됨)"""
        self.x = float(x)
        self.y = float(y)
        self.heading = heading
        self.vx = 0.0
        self.vy = 0.0
        self.on_grass = False       # 잔디 or 모래
        self.on_sand = False
        self.drifting = False
        self.no_steer_time = 0.0    # 드리프트 중 조향 놓은 시간
        self.b_lock = False         # 드리프트에 쓴 B 아직 안 뗌 -> 브레이크 막음
        self.boost_time = 0.0
        self.boost_request = False  # absolute 모드 부스트 (가운데 버튼)

    def speed(self):
        return math.hypot(self.vx, self.vy)

    def is_boosting(self):
        return self.boost_time > 0

    def forward_speed(self):
        """앞 방향 속도 (후진이면 음수)"""
        return self.vx * math.cos(self.heading) + self.vy * math.sin(self.heading)

    # --- 물리 (1/60초마다) ---
    def update(self, dt, inp, track):
        forward_before = self.forward_speed()
        absolute = (config.CONTROL_MODE == "absolute")

        # 조향 입력
        # steer: -1/0/1, stick: 조향 누르는 중, steer_pressed: 이번에 막 누름 (드리프트 시작용)
        # target, diff는 absolute에서만 씀
        steer = 0
        target = self.heading
        diff = 0.0

        if absolute:
            # 화면 기준 (오른쪽 +x, 아래 +y)
            sx = int(inp.held("right")) - int(inp.held("left"))
            sy = int(inp.held("down")) - int(inp.held("up"))
            stick = (sx != 0 or sy != 0)
            if stick:
                target = math.atan2(sy, sx)

                # 후진 중엔 차 뒤쪽이 조이스틱 방향을 향함
                backing = inp.held("b") and not inp.held("a") and forward_before < 5 and not self.drifting
                if forward_before < -5 or backing:
                    target += math.pi

                diff = angle_difference(self.heading, target)
                if abs(diff) > 1e-3:
                    if diff > 0:
                        steer = 1
                    else:
                        steer = -1
            steer_pressed = (inp.pressed("up") or inp.pressed("down")
                             or inp.pressed("left") or inp.pressed("right"))
        else:
            steer = int(inp.held("right")) - int(inp.held("left"))
            stick = (steer != 0)
            steer_pressed = inp.pressed("left") or inp.pressed("right")

        # 드리프트
        self.update_drift(dt, inp, steer, stick, steer_pressed, diff, forward_before, absolute)

        # 부스트
        if absolute:
            want_boost = self.boost_request
        else:
            want_boost = inp.pressed("up")
        self.boost_request = False
        if want_boost and not self.is_boosting() and self.gauge >= 1.0:
            self.gauge -= 1.0
            self.boost_time = config.BOOST_SEC

        # 회전
        if steer != 0:
            self.turn(dt, steer, target, diff, forward_before, absolute)

        # 속도를 앞/옆으로 분해 (회전한 뒤 기준)
        fx = math.cos(self.heading)
        fy = math.sin(self.heading)
        rx = -fy                        # 오른쪽
        ry = fx
        f = self.vx * fx + self.vy * fy
        lat = self.vx * rx + self.vy * ry

        # 가속/브레이크/후진
        if inp.held("a"):
            f += config.ACCEL * dt
        elif inp.held("b") and not self.b_lock:
            if f > 5:
                f -= config.BRAKE * dt
            else:
                f -= config.REVERSE_ACCEL * dt      # 거의 멈췄으면 후진

        if self.is_boosting():
            self.boost_time = max(0.0, self.boost_time - dt)
            f += config.BOOST_ACCEL * dt

        # 노면
        surface = track.surface_at(self.x, self.y)
        self.on_sand = (surface == SAND)
        self.on_grass = (surface == GRASS or self.on_sand)   # 모래도 도로 밖으로 침

        drag = config.DRAG
        if self.on_sand:
            drag += config.SAND_DRAG
            max_f = config.SAND_MAX_SPEED
        elif self.on_grass:
            drag += config.GRASS_DRAG
            max_f = config.GRASS_MAX_SPEED
        else:
            max_f = config.MAX_SPEED
            if self.is_boosting():
                max_f = config.MAX_SPEED * config.BOOST_SPEED_MULT

        # exp로 해야 dt 달라도 비슷하게 감속됨
        f *= math.exp(-drag * dt)

        # 최고속도 초과분은 서서히 깎음 (바로 자르면 어색함)
        if f > max_f:
            f -= (f - max_f) * min(1.0, 4.0 * dt)
        f = max(-config.MAX_REVERSE, f)

        # 접지력 = 옆 속도 줄이기
        if self.drifting:
            # 드리프트 땐 덜 줄이고, 줄어든 만큼 일부(DRIFT_KEEP)는 앞으로 돌려줌
            new_lat = lat * math.exp(-config.DRIFT_GRIP * dt)
            if f > 0:
                f += abs(lat - new_lat) * config.DRIFT_KEEP
            lat = new_lat
        else:
            lat *= math.exp(-config.GRIP * dt)

        # 게이지 충전 (드리프트 중만)
        if self.drifting:
            if self.on_grass:
                self.gauge -= config.BOOST_GRASS_LOSS * dt
            else:
                speed = math.hypot(f, lat)
                if speed > 1.0:
                    # slip = 옆 속도 비율
                    slip = abs(lat) / speed
                    charge = min(1.0, slip / config.DRIFT_SLIP_FULL)
                    self.gauge += config.BOOST_CHARGE * charge * dt

        # 다시 vx, vy로 합침
        self.vx = f * fx + lat * rx
        self.vy = f * fy + lat * ry

        # 이동 + 벽
        self.move(dt, track)

        self.gauge = min(max(self.gauge, 0.0), float(config.BOOST_SEGMENTS))

    def update_drift(self, dt, inp, steer, stick, steer_pressed, diff, forward_before, absolute):
        if not inp.held("b"):
            self.b_lock = False

        if not self.drifting:
            # B + 조향 같이 누르고, 둘 중 하나는 이번에 막 눌렀고, 속도 충분하면 시작함
            # (누르는 순서는 상관없음)
            just_pressed = inp.pressed("b") or steer_pressed
            if absolute:
                # absolute는 방향 차이가 좀 있어야 함
                angled = abs(diff) > config.ABS_DRIFT_MIN_ANGLE
            else:
                angled = True
            if (steer != 0 and angled and inp.held("b") and just_pressed
                    and forward_before > config.DRIFT_MIN_SPEED):
                self.drifting = True
                self.b_lock = True
                self.no_steer_time = 0.0
        else:
            if stick:
                self.no_steer_time = 0.0
            else:
                self.no_steer_time = self.no_steer_time + dt
            # 조향 오래 놓거나 느려지면 끝남
            if self.no_steer_time > config.DRIFT_RELEASE_GRACE or self.speed() < config.DRIFT_END_SPEED:
                self.drifting = False

    def turn(self, dt, steer, target, diff, forward_before, absolute):
        """멈춰 있으면 안 돌고, 후진할 땐 반대로 돎"""
        # 느리면 덜 돎
        factor = min(1.0, abs(forward_before) / config.TURN_FULL_SPEED)

        rate = config.TURN_RATE
        if self.drifting:
            rate = config.TURN_RATE * config.DRIFT_TURN_MULT

        if absolute:
            # 목표 지나치면 떨려서 딱 거기까지만 돎
            turn = rate * factor * dt
            if abs(diff) <= turn:
                new_heading = target
            else:
                new_heading = self.heading + steer * turn
        else:
            if forward_before >= 0:
                direction = 1
            else:
                direction = -1      # 후진은 반대로 돎
            new_heading = self.heading + steer * rate * factor * direction * dt

        self.heading = new_heading % (2 * math.pi)

    def move(self, dt, track):
        """x, y 따로 검사 -> 비스듬히 박으면 벽 타고 미끄러짐"""
        hit = False

        new_x = self.x + self.vx * dt
        if self.hits_wall(track, new_x, self.y):
            self.vx = -self.vx * config.WALL_BOUNCE
            hit = True
        else:
            self.x = new_x

        new_y = self.y + self.vy * dt
        if self.hits_wall(track, self.x, new_y):
            self.vy = -self.vy * config.WALL_BOUNCE
            hit = True
        else:
            self.y = new_y

        # 드리프트 중 벽에 박으면 게이지 깎이고 끝남
        if hit and self.drifting:
            self.gauge -= config.BOOST_WALL_LOSS
            self.drifting = False

    def hits_wall(self, track, x, y):
        """가운데 + 상하좌우 끝 5점만 봄. 대충이지만 이 정도면 됨"""
        r = config.CAR_WIDTH / 2
        check_points = [(0, 0), (r, 0), (-r, 0), (0, r), (0, -r)]
        for dx, dy in check_points:
            if track.surface_at(x + dx, y + dy) == WALL:
                return True
        return False

    # --- 그리기 ---
    def draw(self, frame, cam_x, cam_y, flicker=0):
        """cam_x, cam_y = 화면 왼쪽 위 월드 좌표"""
        self.draw_at(frame, self.x - cam_x, self.y - cam_y, self.heading, flicker)

    def draw_at(self, frame, cx, cy, heading, flicker=0):
        """화면 좌표 (cx, cy)에 그리기. rotate 모드는 이걸 직접 부름
        flicker는 불꽃 깜빡임용
        """
        sprites, shadows = get_car_sprites()
        idx = sprite_index(heading)
        sprite = sprites[idx]
        shadow = shadows[idx]

        # 부스트 불꽃
        if self.is_boosting():
            back = config.CAR_LENGTH / 2 + 4
            bx = cx - math.cos(heading) * back
            by = cy - math.sin(heading) * back
            if flicker % 2 == 0:
                r = 5
            else:
                r = 4
            d = ImageDraw.Draw(frame)
            d.ellipse((bx - r, by - r, bx + r, by + r), fill=(255, 120, 0))
            d.ellipse((bx - 2, by - 2, bx + 2, by + 2), fill=(255, 240, 120))

        sx = int(cx - sprite.width / 2)
        sy = int(cy - sprite.height / 2)
        frame.paste(shadow, (sx + 2, sy + 3), shadow)   # 그림자는 살짝 오른쪽 아래로 밂
        frame.paste(sprite, (sx, sy), sprite)
