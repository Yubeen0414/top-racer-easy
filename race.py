"""랩/시간/체크포인트/역주행

차 위치를 중심선에서 제일 가까운 점 번호로 바꿔서 봄. 앞으로 가면 번호가 커지니까
체크포인트 번호를 넘으면 통과임. 한 번에 너무 많이 뛰면(지름길) 무효고,
뒤로 가면서 지나간 건 무시함 (출발선 왔다갔다로 랩 올리는 거 방지).
시간은 step마다 dt씩 더하는 거라 기기 상관없이 같음.
"""
import config


class LapTracker:
    def __init__(self, track):
        self.track = track
        self.n = len(track.centerline)
        self.checkpoints = track.checkpoints    # 중심선 인덱스, 0 = 출발선

    def start(self, car):
        self.idx = self.track.nearest_index(car.x, car.y)

        # 0이 출발선이라 1부터 시작함
        if len(self.checkpoints) > 1:
            self.next_cp = 1
        else:
            self.next_cp = 0
        self.last_cp = 0            # 리스폰 위치

        self.current_lap = 1
        self.time = 0.0
        self.lap_start = 0.0
        self.lap_times = []
        self.splits = []            # 이번 랩 체크포인트 통과 시간
        self.last_lap_splits = []
        self.finished = False

        self.wrong_time = 0.0
        self.wrong_way = False

    def current_lap_time(self):
        """이번 랩 시간 (지금까지)"""
        return self.time - self.lap_start

    def step(self, dt, car):
        """"cp" / "lap" / "finish" / None"""
        if self.finished:
            return None
        self.time += dt

        event = None
        old = self.idx
        new = self.track.nearest_index(car.x, car.y)

        # 출발선 넘을 때(99 -> 1)도 +2로 나오게 % n
        forward = (new - old) % self.n

        # 너무 많이 뛰면 지름길로 보고 무시함
        if 0 < forward <= config.CHECKPOINT_MAX_JUMP:
            cp = self.checkpoints[self.next_cp]
            # old~new 사이에 cp 있으면 통과로 침
            if 0 < (cp - old) % self.n <= forward:
                event = self.pass_checkpoint()
        self.idx = new

        self.update_wrong_way(dt, car, new)
        return event

    def pass_checkpoint(self):
        self.last_cp = self.next_cp

        # 중간 체크포인트
        if self.next_cp != 0:
            self.splits.append(self.current_lap_time())
            self.next_cp = (self.next_cp + 1) % len(self.checkpoints)
            return "cp"

        # 출발선 = 한 바퀴
        self.lap_times.append(self.current_lap_time())
        self.lap_start = self.time
        self.last_lap_splits = self.splits
        self.splits = []
        if len(self.checkpoints) > 1:
            self.next_cp = 1
        else:
            self.next_cp = 0

        if len(self.lap_times) >= self.track.laps:
            self.finished = True
            self.wrong_way = False
            return "finish"

        self.current_lap += 1
        return "lap"

    def update_wrong_way(self, dt, car, idx):
        tx, ty = self.track.tangent[idx]
        # 진행 방향이랑 내적해서 음수면 역주행임
        along = car.vx * tx + car.vy * ty

        if along < -config.WRONG_WAY_SPEED:
            self.wrong_time += dt
        else:
            # 정방향이면 두 배로 빨리 빠짐
            self.wrong_time = max(0.0, self.wrong_time - 2 * dt)

        # 잠깐 뒤로 간 걸로 바로 뜨면 짜증남
        if self.wrong_time >= config.WRONG_WAY_TIME:
            self.wrong_way = True
        elif self.wrong_time == 0.0:
            self.wrong_way = False

    # --- 리스폰 ---
    def respawn_pose(self):
        """마지막으로 지난 체크포인트의 (x, y, 방향)"""
        return self.track.pose_at(self.checkpoints[self.last_cp])

    def respawned(self, car):
        """차 옮긴 다음에 불러야 함"""
        self.idx = self.track.nearest_index(car.x, car.y)
        self.wrong_time = 0.0
        self.wrong_way = False
