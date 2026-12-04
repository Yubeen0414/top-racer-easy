"""트랙 데이터. TRACKS 순서 = 해금 순서

  points       중심선 기준점 (달리는 순서)
  size         맵 크기 (기본 config.WORLD_W/H)
  road_width   도로 폭 (기본 config.ROAD_WIDTH)
  checkpoints  출발선 포함 구간 수
  seed         잔디 무늬/모래/건물 배치용
  sand, sea, buildings, lamps   장식 (track.py)
  theme        바꿀 색만 (track.py DEFAULT_THEME)
  medals       메달 기준 총 기록(초)

점 옮길 때 다른 구간이랑 너무 가까우면 도로가 붙어서 지름길 생김.
중심선 간격이 도로 폭 + 연석*2 + 24px 정도는 돼야 함.

메달 기준: 중심선 따라가는 자동 운전(드리프트 X)으로 3바퀴 재서
금 -1.8% (Night City는 -3%), 은 +5%, 동 +16%. 측정값은 medals 옆 주석에 적어둠.
"""

TRACKS = [
    {
        "name": "Sunny Circuit",
        "subtitle": "DAY  -  WIDE & EASY",
        "points": [
            (160, 160), (500, 120), (800, 170), (840, 420), (640, 520),
            (820, 700), (700, 860), (380, 840), (300, 620), (140, 560), (110, 340),
        ],
        "laps": 3,
        "checkpoints": 8,
        "seed": 1,
        # 자동 37.18s, 드리프트+부스트 자동 35.73s
        "medals": {"gold": 36.5, "silver": 39.0, "bronze": 43.0},
    },
    {
        "name": "Coast Line",
        "subtitle": "SUNSET  -  NARROW, SAND",
        "points": [
            (140, 150), (400, 110), (560, 210), (700, 110), (850, 180), (860, 340),
            (730, 410), (750, 510), (860, 570), (790, 720), (580, 720), (480, 580),
            (360, 720), (170, 700), (110, 500), (250, 380), (110, 260),
        ],
        "road_width": 56,
        "laps": 3,
        "checkpoints": 10,
        "seed": 7,
        "sand": True,
        "sea": {"side": "bottom", "depth": 100, "beach": 34, "color": (60, 90, 160)},
        "theme": {
            "grass": (128, 130, 62), "grass_dot": (100, 100, 44),
            "road": (82, 70, 76), "line": (235, 205, 150),
            "curb_a": (245, 235, 215), "curb_b": (235, 115, 45),
            "sand": (228, 192, 122), "wall": (140, 112, 96), "map_bg": (60, 34, 24),
        },
        # 자동 48.22s. 좁아서 드리프트하면 모래 빠지기 쉬움
        "medals": {"gold": 47.3, "silver": 50.6, "bronze": 56.0},
    },
    {
        "name": "Night City",
        "subtitle": "NIGHT  -  LONG, S-BENDS, HAIRPIN",
        "size": (1200, 1200),
        "points": [
            (340, 125), (650, 120), (1000, 140), (1080, 300), (950, 420), (1050, 560),
            (950, 700), (1060, 850), (1000, 1060), (820, 1080), (800, 880), (710, 800),
            (620, 880), (600, 1070), (380, 1080), (200, 1000), (300, 820), (160, 700),
            (320, 560), (170, 410), (190, 240),
        ],
        "road_width": 60,
        "laps": 3,
        "checkpoints": 12,
        "seed": 3,
        "buildings": 40,
        "lamps": True,
        "theme": {
            "grass": (38, 42, 52), "grass_dot": (30, 32, 42),
            "road": (44, 44, 52), "line": (225, 190, 70),
            "curb_a": (205, 205, 215), "curb_b": (60, 95, 210),
            "wall": (70, 70, 88), "map_bg": (10, 14, 32),
            "building": (58, 62, 84), "building_edge": (96, 102, 130),
        },
        # 자동 62.85s. 마지막 트랙이라 금은 -3%
        "medals": {"gold": 61.0, "silver": 66.0, "bronze": 73.0},
    },
]
