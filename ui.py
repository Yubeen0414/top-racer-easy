"""폰트, 글자, 시간 포맷"""
from PIL import ImageFont

# 앞에서부터 열리는 거 씀
FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",   # 파이 (fonts-dejavu)
    "DejaVuSans-Bold.ttf",
    "arialbd.ttf",                                            # 윈도우
]

# 크기별 캐시
font_cache = {}


def font(size):
    if size in font_cache:
        return font_cache[size]

    loaded = None
    for path in FONT_PATHS:
        try:
            loaded = ImageFont.truetype(path, size)
            break
        except OSError:
            pass

    # 다 실패하면 기본 폰트 씀
    if loaded is None:
        loaded = ImageFont.load_default(size)

    font_cache[size] = loaded
    return loaded


def text(d, xy, s, size, fill=(255, 255, 255), anchor="la", stroke=2):
    """검은 테두리 글자

    anchor: "la" 왼쪽 위, "ra" 오른쪽 위, "mm" 가운데 (나머지는 PIL 문서 참고)
    """
    d.text(xy, s, font=font(size), fill=fill, anchor=anchor,
           stroke_width=stroke, stroke_fill=(0, 0, 0))


def format_time(t):
    """72.5 -> 1:12.50"""
    if t is None:
        return "-:--.--"
    minutes = int(t // 60)
    seconds = t - minutes * 60
    # 2.5 -> "02.50"
    return f"{minutes}:{seconds:05.2f}"
