"""메달/해금 규칙

해금은 기록이랑 따로 저장해서 물리 값 바꿔서 기록 날아가도 안 잠김
"""

# 좋은 순서
MEDALS = ["gold", "silver", "bronze"]

MEDAL_COLORS = {
    "gold": (255, 200, 40),
    "silver": (200, 205, 215),
    "bronze": (205, 125, 55),
}


def medal_for(track, total):
    """총 기록 -> 메달 이름 or None"""
    if total is None:
        return None
    if not track.medals:
        return None

    for medal in MEDALS:
        if total <= track.medals[medal]:
            return medal
    return None


def best_medal(game, track):
    """저장된 최고 기록으로 받은 메달"""
    record = game.save.record(track)
    if record is None:
        return None
    return medal_for(track, record.get("best_total"))


def is_unlocked(game, index):
    """index번 트랙이 열려 있는지"""
    if index == 0:
        return True             # 첫 트랙은 항상 열림
    name = game.tracks[index].name
    return name in game.save.get_unlocked()


def sync_unlocks(game):
    """동메달 이상인 트랙의 다음 트랙을 엶. 새로 열린 이름들을 돌려줌 (NEW TRACK 표시용)"""
    opened = []
    for i in range(len(game.tracks) - 1):
        track = game.tracks[i]
        next_track = game.tracks[i + 1]
        if best_medal(game, track) is None:
            continue
        if next_track.name in game.save.get_unlocked():
            continue
        game.save.unlock(next_track.name)
        opened.append(next_track.name)
    return opened


def all_gold(game):
    """모든 트랙에서 금메달을 땄는지"""
    for track in game.tracks:
        if best_medal(game, track) != "gold":
            return False
    return True
