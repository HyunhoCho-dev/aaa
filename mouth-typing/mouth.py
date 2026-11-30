"""얼굴 표정 값(blendshapes)으로 입 모양을 구분하고, '한 번의 동작'을 이벤트로 바꾼다.

   😐 보통  ──▶  😮 '아' 0.2초 유지  ──▶  이벤트 1번 발생
                                         (다시 😐 로 돌아와야 다음 이벤트 가능)
"""
from __future__ import annotations

NEUTRAL = "보통"
OPEN = "아"      # 입 크게 벌리기       -> 선택
SMILE = "이"     # 입꼬리 옆으로 당기기 -> 띄어쓰기
PUCKER = "우"    # 입술 앞으로 내밀기   -> 지우기
NO_FACE = "얼굴 없음"


def mouth_values(bs: dict) -> dict:
    return {
        OPEN: bs.get("jawOpen", 0.0),
        SMILE: (bs.get("mouthSmileLeft", 0.0) + bs.get("mouthSmileRight", 0.0)
                + bs.get("mouthStretchLeft", 0.0) + bs.get("mouthStretchRight", 0.0)) / 2,
        PUCKER: max(bs.get("mouthPucker", 0.0), bs.get("mouthFunnel", 0.0)),
    }


class MouthReader:
    def __init__(self, thresholds=None, hold: float = 0.2):
        self.th = thresholds or {OPEN: 0.45, SMILE: 0.55, PUCKER: 0.6}
        self.hold = hold
        self.shape = NO_FACE
        self.since = 0.0
        self.armed = False
        self.values = {OPEN: 0.0, SMILE: 0.0, PUCKER: 0.0}

    def classify(self, v: dict) -> str:
        if v[OPEN] > self.th[OPEN]:
            return OPEN
        if v[PUCKER] > self.th[PUCKER]:
            return PUCKER
        if v[SMILE] > self.th[SMILE]:
            return SMILE
        return NEUTRAL

    def update(self, bs: dict | None, now: float) -> str | None:
        """입 모양이 새로 만들어져 hold 시간 동안 유지되면 그 모양을 한 번 돌려준다."""
        if bs is None:
            self.shape, self.armed = NO_FACE, False
            return None
        self.values = mouth_values(bs)
        shape = self.classify(self.values)
        if shape != self.shape:
            self.shape, self.since = shape, now
        if shape == NEUTRAL:
            self.armed = True
            return None
        if self.armed and now - self.since >= self.hold:
            self.armed = False
            return shape
        return None
