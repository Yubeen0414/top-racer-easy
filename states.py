"""게임 화면(상태)들

Title -> TrackSelect -> Countdown -> Race <-> Pause -> Result -> 다시 or 트랙 선택
세 트랙 금메달 처음 따면 AllGold 엔딩이 나옴.

frame()은 매 프레임 (메뉴, 카메라), step()은 1/60초마다 (기록에 영향 주는 것만),
draw()는 그림 반환. 화면 바꾸려면 self.next에 넣으면 main이 바꿔줌.
"""
import math
import random

from PIL import Image, ImageDraw

import config
import hud
import progress
import ui
from camera import Camera
from car import Car, get_ghost_sprites, sprite_index
from ghost import GhostPlayer, GhostRecorder
from hardware import BUTTONS
from race import LapTracker

BLACK = (0, 0, 0)
GRAY = (170, 170, 170)
LIGHT_GRAY = (190, 190, 190)


class NoInput:
    """빈 입력. 결승 후 차 굴러가게 할 때 씀"""

    def held(self, name):
        return False

    def pressed(self, name):
        return False


NO_INPUT = NoInput()


def any_button_pressed(inp):
    """아무 버튼이나 눌렀는지"""
    for name in BUTTONS:
        if inp.pressed(name):
            return True
    return False


def darken(img, amount):
    """amount 0 = 그대로, 1 = 검정"""
    black = Image.new("RGB", img.size, BLACK)
    return Image.blend(img, black, amount)


class State:

    def __init__(self, game):
        self.game = game
        self.next = None        # 넣으면 화면 전환됨

    def frame(self, dt, inp):
        pass

    def step(self, dt, inp):
        pass

    def draw(self, fps):
        raise NotImplementedError


# --- 레이스 한 판 (카운트다운/레이스/일시정지/결과가 공유) ---
class RaceSession:
    def __init__(self, game):
        self.game = game
        self.track = game.current_track()
        track = self.track

        self.car = Car(track.start_pos[0], track.start_pos[1], track.start_heading)
        self.cam = Camera(self.car.x, self.car.y, track.w, track.h)
        if config.CONTROL_MODE == "rotate":
            track.view_image()      # 느려서 카운트다운 전에 미리 만듦

        self.lap_tracker = LapTracker(track)
        self.lap_tracker.start(self.car)

        # 고스트도 여기 있음
        self.record = game.save.record(track)
        self.ghost = None
        if self.record is not None:
            ghost_frames = self.record.get("ghost")
            if ghost_frames:
                self.ghost = GhostPlayer(ghost_frames)

        self.recorder = GhostRecorder()
        self.recorder.step(self.car)        # 0초 위치

        # 결과 화면용
        self.new_record = False
        self.medal = None
        self.unlocked = []
        self.newly_all_gold = False

    def best_lap(self):
        """저장된 최고 랩 기록 (없으면 None)"""
        if self.record is None:
            return None
        return self.record.get("best_lap")

    def split_delta(self, idx, t):
        """체크포인트 idx 구간 차이. 비교할 기록 없으면 None"""
        if self.record is None:
            return None
        best_splits = self.record.get("splits", [])
        if idx >= len(best_splits):
            return None
        return t - best_splits[idx]

    def lap_completed(self, finished):
        """랩 끝났을 때 부름. 베스트면 고스트랑 저장함
        베스트와의 차이 반환 (음수 = 빠름, 기록 없으면 None)
        """
        lap = self.lap_tracker
        save = self.game.save
        lap_time = lap.lap_times[-1]
        frames = self.recorder.finish_lap()
        best = self.best_lap()

        if best is None:
            delta = None
        else:
            delta = lap_time - best

        # 베스트 갱신 -> 다음 랩부터 새 고스트랑 달림
        if best is None or lap_time < best:
            self.record = save.update(self.track, best_lap=lap_time, splits=lap.last_lap_splits, ghost=frames)
            self.ghost = GhostPlayer(frames)

        if finished:
            total = lap.time
            was_all_gold = progress.all_gold(self.game)

            old_total = self.record.get("best_total")
            if old_total is None or total < old_total:
                self.record = save.update(self.track, best_total=total)
                self.new_record = True

            self.medal = progress.medal_for(self.track, total)
            self.unlocked = progress.sync_unlocks(self.game)
            self.newly_all_gold = progress.all_gold(self.game) and not was_all_gold

        return delta

    def render_world(self):
        """트랙 + 고스트 + 차를 그린 240x240 그림"""
        if config.CONTROL_MODE == "rotate":
            return self.render_rotated()

        # 고정 모드는 그냥 crop
        x0, y0 = self.cam.top_left()
        frame = self.track.image.crop((x0, y0, x0 + config.SCREEN_W, y0 + config.SCREEN_H))
        lap = self.lap_tracker
        if self.ghost and not lap.finished:
            self.ghost.draw(frame, lap.current_lap_time(), x0, y0)
        self.car.draw(frame, x0, y0, flicker=int(lap.time * 20))
        return frame

    def screen_angle(self):
        """rotate 모드에서 화면이 바라보는 방향"""
        if self.cam.angle is not None:
            return self.cam.angle
        return self.car.heading

    def world_to_screen(self, x, y, heading):
        """월드 (x, y, heading) -> 회전된 화면 좌표"""
        a = self.screen_angle()
        sa = math.sin(a)
        ca = math.cos(a)
        dx = x - self.cam.x
        dy = y - self.cam.y
        sx = config.SCREEN_W / 2 - dx * sa + dy * ca
        sy = config.SCREEN_H / 2 - dx * ca - dy * sa
        # 화면 위쪽이 -90도라 pi/2 더 뺌
        return sx, sy, heading - a - math.pi / 2

    def render_rotated(self):
        """rotate 모드 화면

        트랙을 통째로 rotate하면 너무 느려서 transform(AFFINE)으로 필요한 240x240만 뽑음.
        화면 (X, Y) = 트랙 그림의 (a*X + b*Y + c, d*X + e*Y + f)
        """
        sw = config.SCREEN_W
        sh = config.SCREEN_H
        a = self.screen_angle()
        sa = math.sin(a)
        ca = math.cos(a)
        cx = self.cam.x
        cy = self.cam.y
        pad = self.track.VIEW_PAD   # 큰 그림이라 원점이 pad만큼 밀림

        # world_to_screen 역변환
        data = (-sa, -ca, cx + pad + sa * sw / 2 + ca * sh / 2,
                ca, -sa, cy + pad - ca * sw / 2 + sa * sh / 2)

        if config.CAMERA_ROTATE_FAST:
            resample = Image.NEAREST
        else:
            resample = Image.BILINEAR
        frame = self.track.view_image().transform((sw, sh), Image.AFFINE, data, resample=resample)

        lap = self.lap_tracker

        # 고스트
        if self.ghost and not lap.finished:
            p = self.ghost.pose(lap.current_lap_time())
            if p is not None:
                X, Y, H = self.world_to_screen(p[0], p[1], p[2])
                sprite = get_ghost_sprites()[sprite_index(H)]
                sx = int(X - sprite.width / 2)
                sy = int(Y - sprite.height / 2)
                if -sprite.width < sx < sw and -sprite.height < sy < sh:
                    frame.paste(sprite, (sx, sy), sprite)

        # 내 차
        X, Y, H = self.world_to_screen(self.car.x, self.car.y, self.car.heading)
        self.car.draw_at(frame, X, Y, H, flicker=int(lap.time * 20))
        return frame


# --- 시작 화면 ---
class TitleState(State):
    def __init__(self, game):
        super().__init__(game)
        self.t = 0.0

        # 배경은 한 번 그리고 복사해서 씀
        track = game.current_track()
        bg = track.image.resize((config.SCREEN_W, config.SCREEN_H), Image.BILINEAR)
        self.bg = darken(bg, 0.55)
        d = ImageDraw.Draw(self.bg)
        ui.text(d, (hud.CX, 74), "TOP RACER", 30, anchor="mm", stroke=3)
        ui.text(d, (hud.CX, 104), "GHOST LAP", 18, (120, 200, 255), anchor="mm")

        # 트랙별 메달
        n = len(game.tracks)
        for i in range(n):
            x = hud.CX + (i - (n - 1) / 2) * 30
            hud.draw_medal(d, x, 146, 8, progress.best_medal(game, game.tracks[i]))

    def frame(self, dt, inp):
        self.t += dt
        if any_button_pressed(inp):
            self.next = TrackSelectState(self.game)

    def draw(self, fps):
        img = self.bg.copy()
        # 깜빡임
        if int(self.t * 2) % 2 == 0:
            ui.text(ImageDraw.Draw(img), (hud.CX, 190), "PRESS ANY BUTTON", 12, anchor="mm")
        return img


# --- 트랙 선택 ---
class TrackSelectState(State):
    """좌/우 넘기기, A 출발, B 뒤로. 잠긴 트랙은 출발 못 함"""

    def __init__(self, game):
        super().__init__(game)
        self.index = game.track_index
        # 트랙별 화면 미리 그려둠
        self.cards = []
        for i in range(len(game.tracks)):
            self.cards.append(self.make_card(i))

    def make_card(self, i):
        game = self.game
        track = game.tracks[i]
        locked = not progress.is_unlocked(game, i)
        cx = hud.CX

        img = Image.new("RGB", (config.SCREEN_W, config.SCREEN_H), (14, 16, 24))
        d = ImageDraw.Draw(img)
        ui.text(d, (cx, 10), f"TRACK {i + 1}/{len(game.tracks)}", 11, GRAY, anchor="mm", stroke=1)

        # 썸네일 (잠겼으면 어둡게)
        if locked:
            thumb = darken(track.thumb, 0.7)
        else:
            thumb = track.thumb
        x0 = cx - thumb.width // 2
        img.paste(thumb, (x0, 22))
        d.rectangle((x0 - 1, 21, x0 + thumb.width, 22 + thumb.height), outline=(90, 90, 110))

        if locked:
            # 자물쇠
            d.arc((cx - 12, 62, cx + 12, 90), 180, 360, fill=(220, 220, 220), width=4)
            d.rounded_rectangle((cx - 17, 76, cx + 17, 104), radius=4, fill=(220, 220, 220))
            d.ellipse((cx - 3, 85, cx + 3, 91), fill=(40, 40, 50))
        else:
            # 딴 메달
            hud.draw_medal(d, x0 + 14, 40, 8, progress.best_medal(game, track))

        # 화살표
        if i > 0:
            ui.text(d, (14, 82), "<", 22, anchor="mm", stroke=2)
        if i < len(game.tracks) - 1:
            ui.text(d, (config.SCREEN_W - 14, 82), ">", 22, anchor="mm", stroke=2)

        ui.text(d, (cx, 156), track.name.upper(), 15, anchor="mm", stroke=2)
        ui.text(d, (cx, 172), track.data.get("subtitle", ""), 9, GRAY, anchor="mm", stroke=1)

        if locked:
            prev_name = game.tracks[i - 1].name.upper()
            ui.text(d, (cx, 192), "LOCKED", 13, hud.RED, anchor="mm", stroke=2)
            ui.text(d, (cx, 208), f"GET BRONZE ON {prev_name}", 9, LIGHT_GRAY, anchor="mm", stroke=1)
            ui.text(d, (cx, 229), "B: BACK", 10, (200, 200, 200), anchor="mm", stroke=1)
            return img

        # 최고 기록
        record = game.save.record(track)
        best = None
        if record is not None:
            best = record.get("best_total")
        if best is not None:
            color = hud.GREEN
        else:
            color = (150, 150, 150)
        ui.text(d, (cx, 190), "RECORD " + ui.format_time(best), 12, color, anchor="mm", stroke=1)

        # 메달 기준
        if track.medals:
            for k in range(len(progress.MEDALS)):
                medal = progress.MEDALS[k]
                x = 22 + k * 74
                hud.draw_medal(d, x, 209, 5, medal)
                ui.text(d, (x + 8, 209), ui.format_time(track.medals[medal]), 9,
                        progress.MEDAL_COLORS[medal], anchor="lm", stroke=1)

        ui.text(d, (cx, 229), "A: START    B: BACK", 10, (200, 200, 200), anchor="mm", stroke=1)
        return img

    def frame(self, dt, inp):
        last = len(self.game.tracks) - 1
        if inp.pressed("left") and self.index > 0:
            self.index -= 1
        elif inp.pressed("right") and self.index < last:
            self.index += 1
        elif inp.pressed("a") and progress.is_unlocked(self.game, self.index):
            self.game.track_index = self.index
            self.next = CountdownState(self.game, RaceSession(self.game))
        elif inp.pressed("b"):
            self.next = TitleState(self.game)

    def draw(self, fps):
        return self.cards[self.index]


# --- 카운트다운 ---
class CountdownState(State):
    def __init__(self, game, session):
        super().__init__(game)
        self.session = session
        self.t = 0.0

    def frame(self, dt, inp):
        self.session.cam.update(dt, self.session.car)

    def step(self, dt, inp):
        # step에서 세야 정확히 3초가 됨
        self.t += dt
        if self.t >= config.COUNTDOWN_SEC:
            self.next = RaceState(self.game, self.session)

    def draw(self, fps):
        frame = self.session.render_world()
        hud.draw_race(frame, self.session, fps)
        number = config.COUNTDOWN_SEC - int(self.t)
        number = max(1, number)
        hud.big_center(frame, str(number), hud.YELLOW)
        return frame


# --- 레이스 ---
class RaceState(State):
    def __init__(self, game, session):
        super().__init__(game)
        self.session = session

        # 랩 알림
        self.banner_title = ""
        self.banner_sub = ""
        self.banner_time = 0.0

        # 구간 차이
        self.split_value = 0.0
        self.split_time = 0.0

        self.finish_t = 0.0

        # (absolute) 가운데 버튼 누른 시간
        # None이면 뗄 때까지 무시 (일시정지 풀자마자 부스트 나가는 거 방지)
        self.center_t = 0.0

    def frame(self, dt, inp):
        session = self.session
        session.cam.update(dt, session.car)
        if session.lap_tracker.finished:
            return

        # rotate/classic은 가운데 = 일시정지
        if config.CONTROL_MODE != "absolute":
            if inp.pressed("center"):
                self.next = PauseState(self.game, self)
            return

        # absolute는 짧게 = 부스트, 길게 = 일시정지
        if inp.held("center"):
            if self.center_t is not None:
                self.center_t += dt
                if self.center_t >= config.PAUSE_HOLD_SEC:
                    self.center_t = None
                    self.next = PauseState(self.game, self)
        else:
            # 길게 누르기 전에 뗐으면 부스트 씀
            if self.center_t is not None and self.center_t > 0:
                session.car.boost_request = True
            self.center_t = 0.0

    def respawn(self):
        """마지막 체크포인트로. 시간은 안 멈춤"""
        session = self.session
        x, y, heading = session.lap_tracker.respawn_pose()
        session.car.reset(x, y, heading)
        session.lap_tracker.respawned(session.car)

    def show_split(self, delta):
        """구간 기록 차이를 SPLIT_SHOW_SEC초 동안 보여줌"""
        self.split_value = delta
        self.split_time = config.SPLIT_SHOW_SEC

    def step(self, dt, inp):
        session = self.session
        lap = session.lap_tracker

        # 결승 후엔 입력 없이 굴러감
        if lap.finished:
            session.car.update(dt, NO_INPUT, session.track)
        else:
            session.car.update(dt, inp, session.track)

        # 랩/체크포인트
        event = lap.step(dt, session.car)

        if event == "cp":
            idx = len(lap.splits) - 1
            delta = session.split_delta(idx, lap.splits[-1])
            if delta is not None:
                self.show_split(delta)

        elif event == "lap" or event == "finish":
            delta = session.lap_completed(finished=(event == "finish"))
            if delta is not None:
                self.show_split(delta)
            if event == "lap":
                if lap.current_lap == session.track.laps:
                    title = "FINAL LAP"
                else:
                    title = f"LAP {lap.current_lap}"
                sub = ui.format_time(lap.lap_times[-1])
                if delta is not None and delta < 0:
                    sub += "  BEST!"
                self.banner_title = title
                self.banner_sub = sub
                self.banner_time = config.LAP_BANNER_SEC

        # 고스트 녹화
        if not lap.finished:
            session.recorder.step(session.car)

        # 알림 타이머
        if self.banner_time > 0:
            self.banner_time -= dt
        if self.split_time > 0:
            self.split_time -= dt

        # 결승 후 잠깐 있다가 결과로 넘어감
        if lap.finished:
            self.finish_t += dt
            if self.finish_t >= config.FINISH_SHOW_SEC:
                self.next = ResultState(self.game, session)

    def draw(self, fps):
        session = self.session
        lap = session.lap_tracker
        frame = session.render_world()

        if self.split_time > 0:
            hud.draw_race(frame, session, fps, split=self.split_value)
        else:
            hud.draw_race(frame, session, fps)

        # FINISH > GO > 랩 알림 순
        if lap.finished:
            hud.big_center(frame, "FINISH!", hud.YELLOW)
        elif lap.time < config.GO_SHOW_SEC:
            hud.big_center(frame, "GO!", hud.GREEN)
        elif self.banner_time > 0:
            hud.banner(frame, self.banner_title, self.banner_sub)

        # 역주행
        if lap.wrong_way and int(lap.time * 3) % 2 == 0:
            hud.wrong_way(frame)
        return frame


# --- 일시정지 ---
class PauseState(State):
    ITEMS = ["CONTINUE", "RESPAWN", "RESTART", "TRACKS"]

    def __init__(self, game, race):
        super().__init__(game)
        self.race = race
        self.selected = 0
        # 배경은 멈춘 화면을 어둡게 해서 씀
        self.bg = darken(race.draw(0.0), 0.6)

    def resume(self):
        """레이스로 돌아감"""
        self.race.next = None
        self.race.center_t = None   # 가운데 버튼이 부스트로 안 먹히게 함
        self.next = self.race

    def frame(self, dt, inp):
        count = len(self.ITEMS)
        if inp.pressed("up"):
            self.selected = (self.selected - 1) % count
        elif inp.pressed("down"):
            self.selected = (self.selected + 1) % count
        elif inp.pressed("center") or inp.pressed("b"):
            self.resume()
        elif inp.pressed("a"):
            item = self.ITEMS[self.selected]
            if item == "CONTINUE":
                self.resume()
            elif item == "RESPAWN":
                self.race.respawn()
                self.resume()
            elif item == "RESTART":
                self.next = CountdownState(self.game, RaceSession(self.game))
            elif item == "TRACKS":
                self.next = TrackSelectState(self.game)

    def draw(self, fps):
        img = self.bg.copy()
        d = ImageDraw.Draw(img)
        ui.text(d, (hud.CX, 52), "PAUSE", 24, anchor="mm", stroke=3)
        for i in range(len(self.ITEMS)):
            y = 96 + i * 26
            if i == self.selected:
                d.rectangle((50, y - 11, 190, y + 11), fill=(40, 90, 160))
                color = hud.WHITE
            else:
                color = GRAY
            ui.text(d, (hud.CX, y), self.ITEMS[i], 15, color, anchor="mm")
        ui.text(d, (hud.CX, 214), "A: SELECT   B: BACK", 11, (200, 200, 200), anchor="mm", stroke=1)
        return img


# --- 결과 ---
class ResultState(State):
    def __init__(self, game, session):
        super().__init__(game)
        self.t = 0.0
        self.session = session
        self.img = self.make_image()     # 한 번만 그림

    def make_image(self):
        session = self.session
        lap = session.lap_tracker
        cx = hud.CX
        img = darken(session.render_world(), 0.65)
        d = ImageDraw.Draw(img)

        # 총 기록
        ui.text(d, (cx, 20), "RESULT", 20, anchor="mm", stroke=3)
        ui.text(d, (cx, 44), "TOTAL", 10, LIGHT_GRAY, anchor="mm", stroke=1)
        ui.text(d, (cx, 64), ui.format_time(lap.time), 24, hud.YELLOW, anchor="mm", stroke=3)

        # NEW RECORD 아니면 기존 베스트
        if session.new_record:
            ui.text(d, (cx, 88), "NEW RECORD!", 14, hud.GREEN, anchor="mm", stroke=2)
        elif session.record and session.record.get("best_total") is not None:
            ui.text(d, (cx, 88), "RECORD " + ui.format_time(session.record["best_total"]), 11,
                    LIGHT_GRAY, anchor="mm", stroke=1)

        # 메달 (없으면 동메달 기준 보여줌)
        if session.medal:
            medal = session.medal
            hud.draw_medal(d, cx - 52, 114, 9, medal)
            ui.text(d, (cx - 36, 114), f"{medal.upper()} MEDAL", 14, progress.MEDAL_COLORS[medal], anchor="lm")
        elif session.track.medals:
            ui.text(d, (cx, 114), "BRONZE " + ui.format_time(session.track.medals["bronze"]), 11,
                    progress.MEDAL_COLORS["bronze"], anchor="mm", stroke=1)

        # 랩별 기록, 제일 빠른 건 초록으로 표시함
        lap_times = lap.lap_times
        best_index = lap_times.index(min(lap_times))
        y = 140
        for i in range(len(lap_times)):
            if i == best_index:
                color = hud.GREEN
            else:
                color = hud.WHITE
            ui.text(d, (50, y), f"LAP {i + 1}", 13, color, anchor="lm")
            ui.text(d, (168, y), ui.format_time(lap_times[i]), 13, color, anchor="rm")
            if i == best_index:
                ui.text(d, (174, y), "BEST", 9, color, anchor="lm", stroke=1)
            y += 19

        # 새로 열린 트랙
        if session.unlocked:
            ui.text(d, (cx, 202), "NEW TRACK: " + session.unlocked[0].upper(), 11, (120, 200, 255),
                    anchor="mm", stroke=2)
        ui.text(d, (cx, 224), "A: RETRY     B: TRACKS", 11, anchor="mm")
        return img

    def frame(self, dt, inp):
        self.t += dt
        # 바로 넘어가는 거 방지
        if self.t < config.RESULT_INPUT_DELAY:
            return
        if not (inp.pressed("a") or inp.pressed("b")):
            return

        if self.session.newly_all_gold:
            self.next = AllGoldState(self.game)     # 올골드면 엔딩부터 보여줌
        elif inp.pressed("a"):
            self.next = CountdownState(self.game, RaceSession(self.game))   # 다시 하기
        else:
            self.next = TrackSelectState(self.game)

    def draw(self, fps):
        return self.img


# --- 엔딩 (올골드 처음 달성) ---
class AllGoldState(State):
    def __init__(self, game):
        super().__init__(game)
        self.t = 0.0
        cx = hud.CX

        img = Image.new("RGB", (config.SCREEN_W, config.SCREEN_H), (16, 14, 30))
        d = ImageDraw.Draw(img)

        # 별 (seed 고정)
        rng = random.Random(4)
        for _ in range(60):
            x = rng.randrange(240)
            y = rng.randrange(240)
            d.point((x, y), fill=(255, 230, 150))

        n = len(game.tracks)
        for i in range(n):
            hud.draw_medal(d, cx + (i - (n - 1) / 2) * 44, 62, 15, "gold")

        ui.text(d, (cx, 116), "ALL GOLD!", 32, progress.MEDAL_COLORS["gold"], anchor="mm", stroke=4)
        ui.text(d, (cx, 148), "TIME ATTACK MASTER", 13, anchor="mm", stroke=2)

        # 기록 합계
        total = 0
        for track in game.tracks:
            total += game.save.record(track)["best_total"]
        ui.text(d, (cx, 172), "ALL TRACKS " + ui.format_time(total), 11, LIGHT_GRAY, anchor="mm", stroke=1)
        self.img = img

    def frame(self, dt, inp):
        self.t += dt
        if self.t > config.RESULT_INPUT_DELAY and any_button_pressed(inp):
            self.next = TrackSelectState(self.game)

    def draw(self, fps):
        img = self.img.copy()
        if self.t > config.RESULT_INPUT_DELAY and int(self.t * 2) % 2 == 0:
            ui.text(ImageDraw.Draw(img), (hud.CX, 212), "PRESS ANY BUTTON", 11, anchor="mm")
        return img
