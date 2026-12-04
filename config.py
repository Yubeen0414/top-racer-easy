# 게임 설정. 조작감은 거의 여기 숫자로 맞춤
# 물리 값 바꾸면 기록 초기화됨 (save.py RECORD_KEYS)

# 화면
SCREEN_W = 240
SCREEN_H = 240
TARGET_FPS = 30
PC_SCALE = 3                 # PC 창 배율

# 디스플레이 (파이)
SPI_BAUDRATE = 24_000_000    # 화면 깨지면 16M이나 8M으로 낮춤

# 맵
WORLD_W = 960                # 트랙에 size 없을 때 씀
WORLD_H = 960
ROAD_WIDTH = 70              # 차 폭 6배쯤
CURB_WIDTH = 6               # 연석
WALL_THICKNESS = 12          # 가장자리 벽

# 차 물리 (px/s)
ACCEL = 260.0
BRAKE = 420.0
REVERSE_ACCEL = 160.0
MAX_SPEED = 230.0
MAX_REVERSE = 70.0
DRAG = 0.6                   # 클수록 빨리 멈춤
GRIP = 7.0                   # 작을수록 잘 미끄러짐
TURN_RATE = 2.9              # rad/s
TURN_FULL_SPEED = 60.0       # 이 속도부터 조향 100%
GRASS_MAX_SPEED = 110.0
GRASS_DRAG = 2.5
WALL_BOUNCE = 0.35           # 벽 튕김
SAND_MAX_SPEED = 75.0
SAND_DRAG = 4.0
SAND_CORNER_TURN = 0.55      # 이 각도(rad) 넘게 꺾이는 코너 바깥에 모래가 생김

# 조작 방식 (기록이랑 무관)
# rotate: 화면이 차 따라 돎 (추천) / absolute: 조이스틱 민 방향으로 감 / classic: 예전 방식
CONTROL_MODE = "rotate"
CAMERA_TURN_SMOOTH = 5.0     # (rotate) 클수록 딱 붙음
CAMERA_ROTATE_FAST = False   # (rotate) 파이에서 느리면 True (대신 좀 거칠어짐)
ABS_DRIFT_MIN_ANGLE = 0.35   # (absolute) 드리프트 시작에 필요한 각도 차
PAUSE_HOLD_SEC = 0.6         # (absolute) 가운데 길게 = 일시정지

# 카메라
LOOKAHEAD_TIME = 0.35        # 초
LOOKAHEAD_MAX = 70.0         # px
CAMERA_SMOOTH = 6.0          # 클수록 딱 붙음

# 차 그림
CAR_LENGTH = 22
CAR_WIDTH = 12
ROTATION_STEPS = 64
SPEED_TO_KMH = 0.9           # 표시용

# 드리프트 (빠를 때 B + 조향)
DRIFT_MIN_SPEED = 120.0      # 시작 최소 속도
DRIFT_END_SPEED = 60.0       # 이보다 느려지면 끝남
DRIFT_RELEASE_GRACE = 0.25   # 조향 잠깐 놓는 건 봐줌
DRIFT_GRIP = 3.0
DRIFT_TURN_MULT = 1.25
DRIFT_KEEP = 0.8             # 클수록 속도 유지됨
DRIFT_SLIP_FULL = 0.35       # 이 정도 미끄러지면 게이지 최대 속도로 참

# 부스트
BOOST_SEGMENTS = 3           # 게이지 칸 수
BOOST_CHARGE = 0.8           # 칸/초
BOOST_SEC = 1.5
BOOST_SPEED_MULT = 1.3
BOOST_ACCEL = 300.0
BOOST_GRASS_LOSS = 0.8       # 잔디에서 초당 잃는 칸
BOOST_WALL_LOSS = 0.5        # 벽 박으면 잃는 칸

# 고스트 / 구간 기록
GHOST_HZ = 15                # 초당 저장 횟수
GHOST_ALPHA = 110            # 0~255
GHOST_SNAP_DIST = 60.0       # 이보다 멀면 리스폰으로 보고 보간 안 함
SPLIT_SHOW_SEC = 2.0
SAVE_FILE = "save_data.json"

# 고정 간격 물리 (main.py 참고)
PHYSICS_HZ = 60              # FPS랑 상관없이 고정임
MAX_STEPS_PER_FRAME = 5      # 이 이상 밀리면 그냥 버림

# 레이스
START_BACK = 14              # 출발선 뒤로 px
COUNTDOWN_SEC = 3            # 3, 2, 1
GO_SHOW_SEC = 0.8
LAP_BANNER_SEC = 2.0
FINISH_SHOW_SEC = 2.0
RESULT_INPUT_DELAY = 1.0     # 결과 화면 바로 넘어가는 거 방지

# 체크포인트 / 역주행
CHECKPOINT_MAX_JUMP = 6      # 지름길 방지
WRONG_WAY_SPEED = 25.0       # 역주행 판정 속도
WRONG_WAY_TIME = 0.8         # 이만큼 계속되면 WRONG WAY

# 개발용
SHOW_FPS = True
PROFILE = False              # 5초마다 터미널에 시간 측정 출력함
DEBUG_CHECKPOINTS = False    # 체크포인트를 노란 선으로 표시함
