"""save_data.json 저장/로드

트랙별로 best_lap, best_total, splits, ghost, key를 저장함.
key는 물리 설정 + 트랙 모양 해시. 설정 바꾸면 예전 기록이랑 비교하는 게 의미 없어서
key 다르면 그 기록은 없는 걸로 침.
파일 깨지면 .bak으로 옮기고 새로 시작함.
"""
import hashlib
import json
import os

import config

VERSION = 1

# 실행 위치 상관없이 이 폴더에 저장함
THIS_FOLDER = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(THIS_FOLDER, config.SAVE_FILE)

# 기록에 영향 주는 config 값 (화면/카메라 쪽은 뺌)
RECORD_KEYS = (
    "PHYSICS_HZ", "ROAD_WIDTH", "CURB_WIDTH", "WALL_THICKNESS", "WORLD_W", "WORLD_H",
    "ACCEL", "BRAKE", "REVERSE_ACCEL", "MAX_SPEED", "MAX_REVERSE", "DRAG", "GRIP",
    "TURN_RATE", "TURN_FULL_SPEED", "GRASS_MAX_SPEED", "GRASS_DRAG", "WALL_BOUNCE",
    "SAND_MAX_SPEED", "SAND_DRAG", "SAND_CORNER_TURN",
    "CAR_WIDTH", "START_BACK", "CHECKPOINT_MAX_JUMP",
    "DRIFT_MIN_SPEED", "DRIFT_END_SPEED", "DRIFT_RELEASE_GRACE", "DRIFT_GRIP", "DRIFT_TURN_MULT",
    "DRIFT_KEEP", "DRIFT_SLIP_FULL",
    "BOOST_SEGMENTS", "BOOST_CHARGE", "BOOST_SEC", "BOOST_SPEED_MULT", "BOOST_ACCEL",
    "BOOST_GRASS_LOSS", "BOOST_WALL_LOSS",
)

# 바꿔도 기록 유지되는 트랙 필드
COSMETIC_KEYS = ("name", "medals", "theme", "lamps", "subtitle")


def fingerprint(track_data):
    """물리 값 + 트랙 모양 해시 (12자)"""
    values = []
    for name in RECORD_KEYS:
        values.append(getattr(config, name))

    # 꾸미기용 필드는 뺌
    layout = {}
    for key in track_data:
        if key not in COSMETIC_KEYS:
            layout[key] = track_data[key]

    # sha1 앞 12자만 씀
    text = json.dumps([values, layout], sort_keys=True)
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def is_valid_record(record):
    """기록 형식 검사 (파일 손으로 고쳤거나 깨졌을 때 대비)"""
    try:
        if record.get("best_lap") is not None:
            float(record["best_lap"])
        if record.get("best_total") is not None:
            float(record["best_total"])

        for point in record.get("ghost", []):
            x, y, h = point
            float(x)
            float(y)
            float(h)

        for s in record.get("splits", []):
            float(s)
        return True
    except (TypeError, ValueError, AttributeError):
        return False


class SaveData:
    def __init__(self, path=PATH):
        self.path = path
        self.data = self.load()

    def empty_data(self):
        """빈 저장 데이터"""
        return {"version": VERSION, "tracks": {}, "unlocked": []}

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)

            # 아래 except로 보냄
            if not isinstance(data, dict):
                raise ValueError("unknown format")
            if data.get("version") != VERSION:
                raise ValueError("unknown format")
            if not isinstance(data.get("tracks"), dict):
                raise ValueError("unknown format")
            return data

        except FileNotFoundError:
            # 첫 실행
            return self.empty_data()

        except (OSError, ValueError) as e:
            # 깨진 파일 (JSONDecodeError도 ValueError)
            print(f"[save] 저장 파일을 읽을 수 없어 새로 시작해요 ({e}). 기존 파일은 .bak으로 보관")
            try:
                os.replace(self.path, self.path + ".bak")
            except OSError:
                pass
            return self.empty_data()

    def write(self):
        # tmp에 쓰고 replace. 쓰다가 전원 나가도 원본은 안 깨짐
        tmp_path = self.path + ".tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, separators=(",", ":"))   # 공백 없이 저장함
            os.replace(tmp_path, self.path)
        except OSError as e:
            print(f"[save] 저장 실패: {e}")

    # 해금은 key랑 상관없이 유지됨
    def get_unlocked(self):
        """열린 트랙 이름 리스트"""
        unlocked = self.data.get("unlocked")
        if isinstance(unlocked, list):
            return unlocked
        return []

    def unlock(self, name):
        unlocked = self.get_unlocked()
        if name not in unlocked:
            self.data["unlocked"] = unlocked + [name]
            self.write()

    def record(self, track):
        """트랙 기록. 없거나 key 다르거나 깨졌으면 None"""
        record = self.data["tracks"].get(track.name)
        if not isinstance(record, dict):
            return None
        if record.get("key") != track.key:
            return None             # 옛날 설정 기록
        if not is_valid_record(record):
            return None
        return record

    def update(self, track, **fields):
        """예) save.update(track, best_lap=12.3, ghost=[...])"""
        record = self.record(track)
        if record is None:
            record = {"key": track.key}
        for name in fields:
            record[name] = fields[name]
        self.data["tracks"][track.name] = record
        self.write()
        return record
