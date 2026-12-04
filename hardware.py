"""화면/버튼 입출력. 파이면 TFT 보넷, PC면 pygame 창 + 키보드를 씀.
게임 코드는 이것만 쓰니까 어디서 돌리든 똑같이 동작함.
"""
import os

import config

# 버튼 이름들
BUTTONS = ("up", "down", "left", "right", "center", "a", "b")


# --- 파이 (TFT 보넷) ---
class PiHardware:
    def __init__(self):
        # 파이에만 있는 라이브러리라 여기서 import
        import board
        import digitalio
        import numpy
        from adafruit_rgb_display import st7789

        # ST7789
        # 핀, offset, rotation은 Adafruit 예제 값 그대로 씀
        self.disp = st7789.ST7789(
            board.SPI(),
            height=240,
            y_offset=80,
            rotation=180,
            cs=digitalio.DigitalInOut(board.CE0),
            dc=digitalio.DigitalInOut(board.D25),
            rst=digitalio.DigitalInOut(board.D24),
            baudrate=config.SPI_BAUDRATE,
        )

        # 백라이트 (D26). 안 켜면 화면 안 보임
        self.backlight = digitalio.DigitalInOut(board.D26)
        self.backlight.switch_to_output()
        self.backlight.value = True

        pins = {
            "up": board.D17,
            "down": board.D22,
            "left": board.D27,
            "right": board.D23,
            "center": board.D4,
            "a": board.D5,
            "b": board.D6,
        }

        # 입력 + 풀업. 평소 True, 누르면 False
        self.buttons = {}
        for name in pins:
            button = digitalio.DigitalInOut(pins[name])
            button.direction = digitalio.Direction.INPUT
            button.pull = digitalio.Pull.UP
            self.buttons[name] = button

        # 파이는 Ctrl+C로 끔
        self.running = True

        self.np = numpy
        # 빠른 전송 실패하면 False
        self.use_fast_show = True

    def read_input(self):
        """{버튼 이름: 눌림 여부}"""
        result = {}
        for name in self.buttons:
            # 풀업이라 반전함
            result[name] = not self.buttons[name].value
        return result

    def show(self, image):
        """PIL 이미지 -> 화면

        disp.image()가 픽셀마다 파이썬 루프를 돌아서 너무 느림. 같은 변환을 numpy로 해서 직접 보냄.
        라이브러리 버전 달라서 터지면 원래 방식으로 돌아감.
        """
        if self.use_fast_show:
            try:
                self.fast_show(image)
                return
            except Exception as e:
                print("[hardware] 빠른 화면 전송 실패해서 기본 방식으로 바꿈:", e)
                self.use_fast_show = False

        # 느린 기본 방식
        self.disp.image(image)

    def fast_show(self, image):
        np = self.np

        # 보넷 화면이 180도 뒤집혀 있음 (disp.image()도 이렇게 함)
        if self.disp.rotation != 0:
            image = image.rotate(self.disp.rotation, expand=True)
        width, height = image.size

        # 시프트해야 해서 uint16
        pixels = np.asarray(image.convert("RGB"), dtype=np.uint16)
        r = pixels[:, :, 0]
        g = pixels[:, :, 1]
        b = pixels[:, :, 2]

        # RGB888 -> RGB565 (R 5bit / G 6bit / B 5bit)
        r5 = (r & 0xF8) << 8
        g6 = (g & 0xFC) << 3
        b5 = b >> 3
        color565 = r5 | g6 | b5

        # 빅 엔디안
        data = color565.astype(">u2").tobytes()

        # _block은 내부 함수인데 그냥 직접 부름
        self.disp._block(0, 0, width - 1, height - 1, data)

    def close(self):
        """화면을 지움"""
        from PIL import Image
        black = Image.new("RGB", (config.SCREEN_W, config.SCREEN_H))
        self.disp.image(black)


# --- PC (pygame) ---
# 방향키=조이스틱, Z/Space=A, X=B, Enter=가운데, Esc=종료
class PCHardware:
    def __init__(self):
        import pygame
        self.pg = pygame
        pygame.init()

        # 240은 PC에서 너무 작음
        width = config.SCREEN_W * config.PC_SCALE
        height = config.SCREEN_H * config.PC_SCALE
        self.screen = pygame.display.set_mode((width, height))
        pygame.display.set_caption("Top Racer (PC)")

        self.keymap = {
            "up": [pygame.K_UP],
            "down": [pygame.K_DOWN],
            "left": [pygame.K_LEFT],
            "right": [pygame.K_RIGHT],
            "center": [pygame.K_RETURN],
            "a": [pygame.K_z, pygame.K_SPACE],
            "b": [pygame.K_x],
        }
        self.running = True

    def read_input(self):
        pg = self.pg

        # 이벤트 계속 비워줘야 '응답 없음' 안 뜸
        for event in pg.event.get():
            if event.type == pg.QUIT:
                self.running = False
            elif event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
                self.running = False

        keys = pg.key.get_pressed()
        result = {}
        for name in self.keymap:
            pressed = False
            for key in self.keymap[name]:
                if keys[key]:
                    pressed = True
            result[name] = pressed
        return result

    def show(self, image):
        # PIL -> pygame, 창 크기로 늘림
        surface = self.pg.image.frombuffer(image.tobytes(), image.size, "RGB")
        surface = self.pg.transform.scale(surface, self.screen.get_size())
        self.screen.blit(surface, (0, 0))
        self.pg.display.flip()

    def close(self):
        self.pg.quit()


# --- 파이/PC 고르기 ---
def create():
    """board가 import 되면 파이임. FORCE_PC=1이면 파이에서도 PC 모드 (테스트용)"""
    if os.environ.get("FORCE_PC") == "1":
        return PCHardware()

    try:
        import board  # noqa: F401
        is_pi = True
    except (ImportError, NotImplementedError, RuntimeError):
        is_pi = False

    if is_pi:
        return PiHardware()
    else:
        return PCHardware()


# --- 입력 ---
# held = 누르는 동안 계속, pressed = 누른 순간 한 번
class Input:
    def __init__(self, hw):
        self.hw = hw
        self.now = {}
        for name in BUTTONS:
            self.now[name] = False
        self.prev = dict(self.now)

    def update(self):
        """매 프레임 한 번 부름"""
        self.prev = self.now
        self.now = self.hw.read_input()

    def held(self, name):
        return self.now[name]

    def pressed(self, name):
        return self.now[name] and not self.prev[name]
