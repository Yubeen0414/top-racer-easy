"""트랙 그림(image) + 판정 마스크(mask)

데이터는 tracks.py. 그림이랑 마스크는 항상 같은 도형으로 같이 그려서 보이는 대로 판정되게 함.
mask: 0 벽, 1 잔디, 2 도로, 3 모래
맵이 960x960 정도라 픽셀 단위 작업은 numpy로 함.
"""
import math

import numpy as np
from PIL import Image, ImageDraw

import config
import save

# 마스크 값
WALL = 0
GRASS = 1
ROAD = 2
SAND = 3

# 기본 색 (tracks.py theme으로 덮어씀)
DEFAULT_THEME = {
    "grass": (62, 140, 62),
    "grass_dot": (40, 105, 40),
    "road": (70, 70, 78),
    "line": (190, 190, 190),         # 가운데 점선
    "curb_a": (235, 235, 235),
    "curb_b": (210, 40, 40),
    "sand": (222, 196, 130),
    "wall": (125, 125, 135),
    "map_bg": (20, 40, 20),
}

SEA_COLOR = (40, 110, 170)
WAVE_COLOR = (120, 180, 220)


# --- Catmull-Rom 스플라인 ---
def catmull_value(p0, p1, p2, p3, t, t2, t3):
    """p1~p2 사이 t 위치 값. 공식은 위키 Catmull-Rom 참고"""
    return 0.5 * (2 * p1
                  + (-p0 + p2) * t
                  + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                  + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)


def catmull_rom(points, samples=12):
    """기준점을 다 지나는 닫힌 곡선. 구간마다 samples개씩 만듦"""
    result = []
    n = len(points)
    for i in range(n):
        # 닫힌 곡선이라 % n
        p0 = points[(i - 1) % n]
        p1 = points[i]
        p2 = points[(i + 1) % n]
        p3 = points[(i + 2) % n]
        for s in range(samples):
            t = s / samples
            t2 = t * t
            t3 = t * t * t
            x = catmull_value(p0[0], p1[0], p2[0], p3[0], t, t2, t3)
            y = catmull_value(p0[1], p1[1], p2[1], p3[1], t, t2, t3)
            result.append((x, y))
    return result


def make_ground(width, height, theme, rng):
    """땅 무늬. 단색이면 움직이는 느낌이 안 남"""
    # 3x3 덩어리마다 색을 살짝씩 다르게 함
    noise = rng.integers(-14, 15, (height // 3 + 1, width // 3 + 1, 1))
    colors = np.clip(np.array(theme["grass"]) + noise, 0, 255).astype(np.uint8)
    # 3배로 늘리고 남는 건 자름
    colors = colors.repeat(3, axis=0).repeat(3, axis=1)
    colors = colors[:height, :width]
    img = Image.fromarray(colors, "RGB")

    # 얼룩
    d = ImageDraw.Draw(img)
    for _ in range(width * height // 2300):
        x = rng.integers(0, width)
        y = rng.integers(0, height)
        d.rectangle((x, y, x + 2, y + 2), fill=theme["grass_dot"])
    return img


def draw_waves(d, box, rng):
    """물결 무늬"""
    x0, y0, x1, y1 = box
    for _ in range((x1 - x0) * (y1 - y0) // 900):
        x = rng.integers(x0, x1)
        y = rng.integers(y0, y1)
        d.line((x, y, x + 8, y), fill=WAVE_COLOR)


# --- 트랙 ---
class Track:
    # rotate용 바깥 여백 = 화면 대각선 절반(170) + 룩어헤드(70) + 여유
    VIEW_PAD = 260

    def __init__(self, data):
        self.data = data
        self.name = data["name"]
        self.laps = data["laps"]
        self.medals = data.get("medals")
        self.w, self.h = data.get("size", (config.WORLD_W, config.WORLD_H))
        self.road_w = data.get("road_width", config.ROAD_WIDTH)

        self.theme = dict(DEFAULT_THEME)
        custom = data.get("theme", {})
        for name in custom:
            self.theme[name] = custom[name]

        # seed 고정 -> 매번 같은 배치가 나옴
        self.rng = np.random.default_rng(data.get("seed", 1))

        # 중심선
        self.centerline = catmull_rom(data["points"])
        self.loop = self.centerline + [self.centerline[0]]   # 닫힌 선 그리기용
        n = len(self.centerline)

        self.cl = np.array(self.centerline, dtype=np.float64)

        # tangent = 다음 점 - 지금 점, 길이는 1로 맞춤
        next_points = np.roll(self.cl, -1, axis=0)
        diffs = next_points - self.cl
        lengths = np.linalg.norm(diffs, axis=1, keepdims=True)
        self.tangent = diffs / lengths

        # 체크포인트는 등간격, 0 = 출발선
        count = data["checkpoints"]
        self.checkpoints = []
        for i in range(count):
            self.checkpoints.append(round(i * n / count) % n)

        self.image, self.mask = self.build()
        self.view = None        # rotate용, 처음 쓸 때 만듦

        # 출발 위치
        px, py = self.cl[0]
        tx, ty = self.tangent[0]
        self.start_heading = math.atan2(ty, tx)
        self.start_pos = (px - tx * config.START_BACK, py - ty * config.START_BACK)

        # save.py 참고
        self.key = save.fingerprint(data)

    # --- 판정 ---
    def surface_at(self, x, y):
        """(x, y)의 마스크 값. 맵 밖은 벽으로 침"""
        ix = int(x)
        iy = int(y)
        if ix < 0 or iy < 0 or ix >= self.w or iy >= self.h:
            return WALL
        return self.mask[iy, ix]        # [y, x] 순서 주의

    def nearest_index(self, x, y):
        """가장 가까운 중심선 점 인덱스 (거리 제곱 argmin)"""
        dist2 = (self.cl[:, 0] - x) ** 2 + (self.cl[:, 1] - y) ** 2
        return int(np.argmin(dist2))

    def dist_to_center(self, x, y):
        """(x, y)에서 중심선까지 거리"""
        dist2 = (self.cl[:, 0] - x) ** 2 + (self.cl[:, 1] - y) ** 2
        return float(np.sqrt(dist2.min()))

    def pose_at(self, idx):
        """idx 점의 (x, y, heading). 리스폰용"""
        x, y = self.cl[idx]
        tx, ty = self.tangent[idx]
        return float(x), float(y), math.atan2(ty, tx)

    def cross_line(self, idx, half):
        """idx 점에서 도로를 가로지르는 선분 양 끝 (출발선 등)"""
        x, y = self.cl[idx]
        tx, ty = self.tangent[idx]
        nx = -ty        # 법선
        ny = tx
        return (x - nx * half, y - ny * half), (x + nx * half, y + ny * half)

    # --- 그림 ---
    def build(self):
        """image, mask 생성. 그리는 순서 중요 (뒤에 그린 게 덮음)"""
        theme = self.theme
        road_w = self.road_w
        outer = road_w + 2 * config.CURB_WIDTH

        # 바탕은 전부 잔디로 깜
        img = make_ground(self.w, self.h, theme, self.rng)
        mask = Image.new("L", (self.w, self.h), GRASS)
        d = ImageDraw.Draw(img)
        m = ImageDraw.Draw(mask)

        # 장식은 도로보다 먼저 그림
        if "sea" in self.data:
            self.draw_sea(d, m, self.data["sea"])
        if self.data.get("sand"):
            self.draw_corner_sand(d, m)
        if self.data.get("buildings"):
            self.draw_buildings(d, m, self.data["buildings"])

        # 연석: 흰 선 깔고 빨강 띄엄띄엄. 판정은 도로임
        loop = self.loop
        d.line(loop, fill=theme["curb_a"], width=outer, joint="curve")
        for i in range(0, len(loop) - 1, 2):
            d.line([loop[i], loop[i + 1]], fill=theme["curb_b"], width=outer)
        m.line(loop, fill=ROAD, width=outer, joint="curve")
        for i in range(0, len(loop) - 1, 2):
            m.line([loop[i], loop[i + 1]], fill=ROAD, width=outer)

        # 도로 + 점선
        d.line(loop, fill=theme["road"], width=road_w, joint="curve")
        for i in range(0, len(loop) - 1, 2):
            d.line([loop[i], loop[i + 1]], fill=theme["line"], width=2)

        # 출발선 체크무늬
        a, b = self.cross_line(0, road_w / 2)
        pieces = 8
        for k in range(pieces):
            t0 = k / pieces
            t1 = (k + 1) / pieces
            p = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
            q = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
            if k % 2 == 0:
                color = (255, 255, 255)
            else:
                color = (20, 20, 20)
            d.line([p, q], fill=color, width=6)

        # 가로등
        if self.data.get("lamps"):
            self.draw_lamps(d)

        # 디버그: 체크포인트
        if config.DEBUG_CHECKPOINTS:
            for i in range(1, len(self.checkpoints)):
                idx = self.checkpoints[i]
                d.line(self.cross_line(idx, road_w / 2), fill=(255, 230, 0), width=2)
                d.text(self.centerline[idx], str(i), fill=(255, 230, 0))

        # 가장자리 벽
        t = config.WALL_THICKNESS
        right = self.w - 1
        bottom = self.h - 1
        walls = [
            (0, 0, right, t),
            (0, bottom - t, right, bottom),
            (0, 0, t, bottom),
            (right - t, 0, right, bottom),
        ]
        for box in walls:
            d.rectangle(box, fill=theme["wall"])
            m.rectangle(box, fill=WALL)

        # 위쪽 벽 그림자
        dark = (theme["grass"][0] // 2, theme["grass"][1] // 2, theme["grass"][2] // 2)
        d.rectangle((t, t + 1, self.w - 1 - t, t + 4), fill=dark)

        return img, np.array(mask)

    def draw_corner_sand(self, d, m):
        """급한 코너 바깥에 모래"""
        n = len(self.centerline)
        half = self.road_w / 2 + config.CURB_WIDTH

        for i in range(n):
            # 앞뒤 2칸 tangent 사이 각도
            t0 = self.tangent[(i - 2) % n]
            t1 = self.tangent[(i + 2) % n]
            cross = t0[0] * t1[1] - t0[1] * t1[0]     # +면 오른쪽으로 꺾임
            dot = float(t0 @ t1)
            turn = math.atan2(cross, dot)
            if abs(turn) < config.SAND_CORNER_TURN:
                continue

            tx, ty = self.tangent[i]
            rx = -ty
            ry = tx
            if turn > 0:
                side = -1       # 오른쪽으로 돌면 바깥은 왼쪽임
            else:
                side = 1

            # 모래
            r = 22 + int(self.rng.integers(0, 10))
            cx = self.cl[i][0] + rx * side * (half + r * 0.7)
            cy = self.cl[i][1] + ry * side * (half + r * 0.7)
            box = (cx - r, cy - r, cx + r, cy + r)
            d.ellipse(box, fill=self.theme["sand"])
            m.ellipse(box, fill=SAND)

            # 알갱이
            sand = self.theme["sand"]
            grain = (max(0, sand[0] - 40), max(0, sand[1] - 40), max(0, sand[2] - 40))
            for _ in range(6):
                px = cx + self.rng.uniform(-r, r) * 0.7
                py = cy + self.rng.uniform(-r, r) * 0.7
                d.point((px, py), fill=grain)

    def draw_sea(self, d, m, sea):
        """맵 한쪽 바다(벽) + 모래사장
        예: {"side": "bottom", "depth": 120, "beach": 36}
        """
        depth = sea["depth"]
        beach = sea.get("beach", 36)
        w = self.w
        h = self.h

        if sea["side"] == "bottom":
            water = (0, h - depth, w, h)
            sand = (0, h - depth - beach, w, h - depth)
        elif sea["side"] == "right":
            water = (w - depth, 0, w, h)
            sand = (w - depth - beach, 0, w - depth, h)
        else:
            raise ValueError("sea side: bottom/right")

        d.rectangle(sand, fill=self.theme["sand"])
        m.rectangle(sand, fill=SAND)
        d.rectangle(water, fill=sea.get("color", SEA_COLOR))
        m.rectangle(water, fill=WALL)
        draw_waves(d, water, self.rng)

    def draw_buildings(self, d, m, count):
        """도로에서 떨어진 곳에 건물(벽) count개. 랜덤으로 뽑고 안 맞으면 다시 뽑음"""
        min_dist = self.road_w / 2 + config.CURB_WIDTH + 18
        gap = 10
        boxes = []
        tries = 0
        while len(boxes) < count and tries < count * 40:
            tries += 1
            bw = int(self.rng.integers(50, 120))
            bh = int(self.rng.integers(50, 120))
            x0 = int(self.rng.integers(config.WALL_THICKNESS, self.w - bw - config.WALL_THICKNESS))
            y0 = int(self.rng.integers(config.WALL_THICKNESS, self.h - bh - config.WALL_THICKNESS))
            x1 = x0 + bw
            y1 = y0 + bh

            # 5x5 샘플 중 하나라도 도로에 가까우면 탈락
            too_close = False
            for a in range(5):
                for b in range(5):
                    px = x0 + bw * a / 4
                    py = y0 + bh * b / 4
                    if self.dist_to_center(px, py) < min_dist:
                        too_close = True
            if too_close:
                continue

            # 다른 건물이랑 겹치면 탈락
            overlap = False
            for bx0, by0, bx1, by1 in boxes:
                if x0 < bx1 + gap and bx0 < x1 + gap and y0 < by1 + gap and by0 < y1 + gap:
                    overlap = True
            if overlap:
                continue

            box = (x0, y0, x1, y1)
            boxes.append(box)
            m.rectangle(box, fill=WALL)
            d.rectangle((x0 + 4, y0 + 5, x1 + 4, y1 + 5), fill=(8, 10, 16))     # 그림자
            d.rectangle(box, fill=self.theme["building"], outline=self.theme["building_edge"], width=2)

            # 창문
            for _ in range(bw * bh // 300):
                wx = x0 + 6 + int(self.rng.integers(0, max(1, bw - 12)))
                wy = y0 + 6 + int(self.rng.integers(0, max(1, bh - 12)))
                d.rectangle((wx, wy, wx + 2, wy + 2), fill=(250, 220, 120))

    def draw_lamps(self, d):
        """가로등. 좌우 번갈아, 판정 없음"""
        n = len(self.centerline)
        offset = self.road_w / 2 + config.CURB_WIDTH + 7
        for i in range(0, n, 5):
            x, y = self.cl[i]
            tx, ty = self.tangent[i]
            if (i // 5) % 2 == 0:
                side = 1
            else:
                side = -1
            lx = x - ty * offset * side
            ly = y + tx * offset * side
            d.ellipse((lx - 9, ly - 9, lx + 9, ly + 9), fill=(70, 66, 40))      # 바닥 불빛
            d.ellipse((lx - 3, ly - 3, lx + 3, ly + 3), fill=(255, 235, 150))

    # --- rotate용 큰 그림 ---
    def view_image(self):
        """맵 바깥까지 땅으로 채운 큰 그림 (처음 부를 때 만듦)

        rotate 모드에서 맵 밖이 검은색이면 파이에서 깜빡거림이 심해서 채워둠.
        맵 (0, 0) = 이 그림의 (VIEW_PAD, VIEW_PAD). 판정은 그대로임.
        """
        if self.view is not None:
            return self.view

        pad = self.VIEW_PAD
        big_w = self.w + 2 * pad
        big_h = self.h + 2 * pad

        # 트랙 rng랑 따로 (같이 쓰면 모양 바뀜)
        rng = np.random.default_rng(12345)
        img = make_ground(big_w, big_h, self.theme, rng)

        # 바다 쪽은 바다로 이어짐
        sea = self.data.get("sea")
        if sea:
            d = ImageDraw.Draw(img)
            if sea["side"] == "bottom":
                box = (0, pad + self.h, big_w, big_h)
            else:
                box = (pad + self.w, 0, big_w, big_h)
            d.rectangle(box, fill=sea.get("color", SEA_COLOR))
            draw_waves(d, box, rng)

        img.paste(self.image, (pad, pad))
        self.view = img
        return img

    # --- 미니맵 ---
    def make_minimap(self, size):
        """미니맵 (시작할 때 한 번). 좌표 변환은 world_to_minimap()"""
        pad = 4
        # 축소 비율
        self.map_scale = (size - 2 * pad) / max(self.w, self.h)
        self.map_ox = pad + (size - 2 * pad - self.w * self.map_scale) / 2
        self.map_oy = pad + (size - 2 * pad - self.h * self.map_scale) / 2

        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, size - 1, size - 1), radius=6, fill=self.theme["map_bg"] + (170,))

        points = []
        for x, y in self.loop:
            points.append(self.world_to_minimap(x, y))
        d.line(points, fill=(235, 235, 235, 255), width=3, joint="curve")

        # 출발선
        a, b = self.cross_line(0, self.road_w)
        d.line([self.world_to_minimap(a[0], a[1]), self.world_to_minimap(b[0], b[1])],
               fill=(255, 220, 0, 255), width=2)

        self.minimap = img
        return img

    def world_to_minimap(self, x, y):
        """월드 좌표 -> 미니맵 그림 안의 좌표"""
        return self.map_ox + x * self.map_scale, self.map_oy + y * self.map_scale
