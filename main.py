"""Top Racer : Ghost Lap

python main.py 로 실행. 조작은 README에 있음.

물리는 1/60초 고정 간격으로 돌림. 프레임마다 물리 한 번 돌리면 PC랑 파이에서 dt가 달라서
같은 주행인데 기록이 미묘하게 달라짐. 그래서 흐른 시간을 acc에 모아두고 1/60씩 꺼내 씀.
(파이에서 한 프레임 0.05초 걸리면 step이 3번 돎)
"""
import time

from PIL import Image, ImageDraw

import config
import hardware
import progress
import ui
from save import SaveData
from states import TitleState
from track import Track
from tracks import TRACKS

MINIMAP_SIZE = 64
THUMB_SIZE = 120        # 트랙 선택 썸네일


class Game:
    """저장 데이터, 트랙 목록, 고른 트랙 같은 공용 데이터

    트랙 그림/미니맵/썸네일은 오래 걸려서 시작할 때 미리 만듦. on_progress는 로딩 화면용 콜백임
    """

    def __init__(self, save=None, on_progress=None):
        if save is None:
            save = SaveData()
        self.save = save

        self.tracks = []
        for i in range(len(TRACKS)):
            if on_progress is not None:
                on_progress(i, len(TRACKS))
            track = Track(TRACKS[i])
            track.make_minimap(MINIMAP_SIZE)
            track.thumb = track.image.resize((THUMB_SIZE, THUMB_SIZE), Image.BILINEAR)
            self.tracks.append(track)

        self.track_index = 0
        progress.sync_unlocks(self)

    def current_track(self):
        return self.tracks[self.track_index]


class StepInput:
    """step에 넘기는 입력

    한 프레임에 step이 여러 번 돌 수 있는데 pressed를 그대로 넘기면 부스트가 두 번 나감.
    그래서 pressed는 모아뒀다가 첫 step에만 넘김.
    """

    def __init__(self, inp):
        self.inp = inp
        self.pending = set()        # 아직 안 넘긴 pressed

    def collect(self):
        """프레임마다 부름"""
        for name in hardware.BUTTONS:
            if self.inp.pressed(name):
                self.pending.add(name)

    def consume(self):
        """step 끝나면 비움"""
        self.pending.clear()

    def held(self, name):
        return self.inp.held(name)

    def pressed(self, name):
        return name in self.pending


class Profiler:
    """PROFILE=True면 5초마다 update/draw/show/sleep 시간을 출력함"""

    def __init__(self):
        self.reset()

    def reset(self):
        self.frames = 0
        self.times = {"update": 0.0, "draw": 0.0, "show": 0.0, "sleep": 0.0}
        self.start = time.perf_counter()

    def add(self, key, sec):
        self.times[key] += sec

    def frame_done(self):
        self.frames += 1
        elapsed = time.perf_counter() - self.start
        if config.PROFILE and elapsed >= 5.0:
            parts = []
            for key in self.times:
                ms = self.times[key] / self.frames * 1000     # ms/frame
                parts.append(f"{key} {ms:5.1f}ms")
            fps = self.frames / elapsed
            print(f"[profile] {fps:5.1f} FPS  |  " + "  ".join(parts))
            self.reset()


def run(hw, game):
    inp = hardware.Input(hw)
    step_inp = StepInput(inp)
    state = TitleState(game)

    step_dt = 1.0 / config.PHYSICS_HZ
    frame_time = 1.0 / config.TARGET_FPS
    acc = 0.0                                  # 아직 처리 안 한 시간
    last = time.perf_counter()
    fps = float(config.TARGET_FPS)
    profiler = Profiler()

    while hw.running:
        now = time.perf_counter()
        dt = now - last
        dt = min(dt, 0.25)      # 오래 멈췄다 돌아왔을 때 폭주 방지
        last = now
        if dt > 0:
            # FPS 표시 스무딩
            fps = fps * 0.9 + (1.0 / dt) * 0.1

        # 입력
        inp.update()
        step_inp.collect()
        state.frame(dt, inp)

        # 물리 (고정 간격)
        acc += dt
        steps = 0
        while acc >= step_dt and state.next is None:
            state.step(step_dt, step_inp)
            step_inp.consume()
            acc -= step_dt
            steps += 1
            if steps >= config.MAX_STEPS_PER_FRAME:
                acc = 0.0           # 너무 밀리면 버림
                break

        # 상태 전환
        if state.next is not None:
            state = state.next
            acc = 0.0
            step_inp.consume()      # 전환에 쓴 버튼이 다음 화면에서 또 안 먹히게 함

        # 그리기 + 전송
        t1 = time.perf_counter()
        frame = state.draw(fps)
        t2 = time.perf_counter()
        hw.show(frame)
        t3 = time.perf_counter()
        profiler.add("update", t1 - now)
        profiler.add("draw", t2 - t1)
        profiler.add("show", t3 - t2)

        # 남는 시간만큼 쉼
        spare = frame_time - (time.perf_counter() - now)
        if spare > 0:
            time.sleep(spare)
            profiler.add("sleep", spare)
        profiler.frame_done()


def loading_screen(hw, i, n):
    """로딩 화면 (i / n)"""
    img = Image.new("RGB", (config.SCREEN_W, config.SCREEN_H), (12, 14, 22))
    d = ImageDraw.Draw(img)
    cx = config.SCREEN_W // 2
    ui.text(d, (cx, 100), "TOP RACER", 24, anchor="mm", stroke=3)
    ui.text(d, (cx, 132), f"LOADING TRACKS {i + 1}/{n}", 11, (180, 180, 180), anchor="mm", stroke=1)

    # 진행 바
    d.rectangle((60, 148, 180, 154), outline=(90, 90, 90))
    filled = int(118 * i / n)
    d.rectangle((61, 149, 61 + filled, 153), fill=(60, 210, 255))
    hw.show(img)


def main():
    hw = hardware.create()

    def show_loading(i, n):
        loading_screen(hw, i, n)

    try:
        game = Game(on_progress=show_loading)
        run(hw, game)
    except KeyboardInterrupt:
        pass                # Ctrl+C
    finally:
        hw.close()


if __name__ == "__main__":
    main()
