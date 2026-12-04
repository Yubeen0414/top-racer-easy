"""레이스 HUD

왼쪽 위 랩/랩타임, 가운데 위 구간 차이, 오른쪽 위 전체 시간/베스트,
아래는 속도, 부스트 게이지, 미니맵
"""
from PIL import ImageDraw

import config
import ui
from progress import MEDAL_COLORS

WHITE = (255, 255, 255)
GREEN = (120, 255, 140)
YELLOW = (255, 220, 0)
RED = (255, 60, 50)
CYAN = (60, 210, 255)
ORANGE = (255, 140, 0)

CX = config.SCREEN_W // 2
CY = config.SCREEN_H // 2


def draw_race(frame, session, fps, split=None):
    """split: 구간 차이(초), 없으면 None"""
    d = ImageDraw.Draw(frame)
    lap = session.lap_tracker
    car = session.car
    total_laps = session.track.laps
    right = config.SCREEN_W - 6

    # 랩, 랩타임
    lap_number = min(lap.current_lap, total_laps)
    ui.text(d, (6, 4), f"LAP {lap_number}/{total_laps}", 16)
    if lap.finished:
        shown = lap.lap_times[-1]       # 결승 후엔 마지막 랩을 보여줌
    else:
        shown = lap.current_lap_time()
    ui.text(d, (6, 24), ui.format_time(shown), 13)

    # 구간 차이
    if split is not None:
        if split <= 0:
            color = GREEN
        else:
            color = RED
        ui.text(d, (CX, 6), f"{split:+.2f}", 15, color, anchor="mt")

    # 전체 시간, 베스트 랩
    ui.text(d, (right, 4), ui.format_time(lap.time), 13, anchor="ra")
    best = session.best_lap()
    if best is not None:
        ui.text(d, (right, 22), "BEST " + ui.format_time(best), 10, GREEN, anchor="ra", stroke=1)

    # 미니맵
    draw_minimap(frame, session)

    # 속도
    speed = abs(car.forward_speed())
    kmh = int(speed * config.SPEED_TO_KMH)
    ui.text(d, (6, 214), f"{kmh:3d} km/h", 16)     # 자리수 고정 안 하면 글자가 흔들림

    # 부스트 게이지
    if car.is_boosting():
        full_color = ORANGE
    else:
        full_color = CYAN
    for i in range(config.BOOST_SEGMENTS):
        x0 = 110 + i * 22
        d.rectangle((x0, 221, x0 + 19, 231), fill=(0, 0, 0))

        # 칸별 채움 0~1
        fill = car.gauge - i
        fill = max(0.0, fill)
        fill = min(1.0, fill)
        if fill > 0:
            if fill >= 1:
                color = full_color
            else:
                color = (40, 110, 140)      # 차는 중
            d.rectangle((x0 + 1, 222, x0 + 1 + int(17 * fill), 230), fill=color)

    # FPS
    if config.SHOW_FPS and fps > 0:
        ui.text(d, (right, 222), f"{fps:4.1f}", 10, YELLOW, anchor="ra", stroke=1)


def draw_minimap(frame, session):
    """트랙은 미리 그려둔 거 쓰고 점만 찍음"""
    track = session.track
    minimap = track.minimap
    ox = config.SCREEN_W - minimap.width - 6
    oy = 210 - minimap.height
    frame.paste(minimap, (ox, oy), minimap)
    d = ImageDraw.Draw(frame)

    # 고스트
    lap = session.lap_tracker
    if session.ghost and not lap.finished:
        p = session.ghost.pose(lap.current_lap_time())
        if p:
            gx, gy = track.world_to_minimap(p[0], p[1])
            d.ellipse((ox + gx - 2, oy + gy - 2, ox + gx + 2, oy + gy + 2), fill=(90, 170, 255))

    # 나
    cx, cy = track.world_to_minimap(session.car.x, session.car.y)
    d.ellipse((ox + cx - 3, oy + cy - 3, ox + cx + 3, oy + cy + 3), fill=(240, 50, 40), outline=WHITE)


def draw_medal(d, cx, cy, r, kind):
    """메달 아이콘. kind가 None이면 빈 동그라미를 그림"""
    if kind is None:
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(110, 110, 110), width=1)
        return

    color = MEDAL_COLORS[kind]
    # 리본
    d.polygon([(cx - r * 0.8, cy - r * 1.9), (cx - r * 0.1, cy - r * 0.6), (cx - r * 0.6, cy - r * 0.6)],
              fill=(60, 90, 200))
    d.polygon([(cx + r * 0.8, cy - r * 1.9), (cx + r * 0.1, cy - r * 0.6), (cx + r * 0.6, cy - r * 0.6)],
              fill=(200, 50, 50))

    # 테두리는 절반 밝기로 함
    edge = (color[0] // 2, color[1] // 2, color[2] // 2)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color, outline=edge, width=max(1, r // 5))

    # 하이라이트
    h = max(1, r // 3)
    d.ellipse((cx - r * 0.5 - h / 2, cy - r * 0.5 - h / 2, cx - r * 0.5 + h / 2, cy - r * 0.5 + h / 2),
              fill=(255, 255, 255))


def big_center(frame, s, color):
    """가운데 큰 글자"""
    d = ImageDraw.Draw(frame)
    ui.text(d, (CX, CY - 20), s, 40, color, anchor="mm", stroke=4)


def banner(frame, title, sub, color=YELLOW):
    """랩 알림 (제목 + 부제)"""
    d = ImageDraw.Draw(frame)
    ui.text(d, (CX, 72), title, 20, color, anchor="mm", stroke=3)
    ui.text(d, (CX, 96), sub, 14, anchor="mm")


def wrong_way(frame):
    d = ImageDraw.Draw(frame)
    ui.text(d, (CX, CY + 24), "WRONG WAY", 22, RED, anchor="mm", stroke=3)
