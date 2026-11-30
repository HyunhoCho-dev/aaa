"""손 랜드마크(21개 점)로부터 제스처를 판별하는 순수 로직.

카메라나 마우스에 의존하지 않으므로 단독으로 테스트할 수 있다.

MediaPipe 손 랜드마크 번호:
        8   12  16  20      <- 손가락 끝(TIP)
        |   |   |   |
        6   10  14  18      <- 둘째 마디(PIP)
        |   |   |   |
    4   5---9---13--17      <- 손가락 뿌리(MCP)
     \\  |           /
      2 |          /
       \\|         /
         0 (손목)
"""
from __future__ import annotations

import math
from dataclasses import dataclass

WRIST = 0
THUMB_TIP = 4
INDEX_MCP, INDEX_PIP, INDEX_TIP = 5, 6, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP = 9, 10, 12
RING_PIP, RING_TIP = 14, 16
PINKY_MCP, PINKY_PIP, PINKY_TIP = 17, 18, 20

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
]

# 제스처 이름
MOVE = "MOVE"          # 검지만 폄       -> 커서 이동 (+ 엄지·검지 집기 = 클릭/드래그)
SCROLL = "SCROLL"      # 검지+중지 폄    -> 위아래로 움직여 스크롤
SWIPE = "SWIPE"        # 검지+중지+약지  -> 좌우로 휙 = ← / → 키
RIGHT = "RIGHT_CLICK"  # 검지+새끼 (🤘)  -> 우클릭
PALM = "PALM"          # 다섯 손가락 폄  -> 1초 유지 시 제어 ON/OFF
FIST = "FIST"          # 주먹            -> 아무 동작 안 함 (쉬기)
NONE = "NONE"


def dist(a, b) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def hand_size(lm) -> float:
    """손목~중지 뿌리 거리. 손이 카메라에서 멀어져도 비율로 판단하기 위한 기준 길이."""
    return max(dist(lm[WRIST], lm[MIDDLE_MCP]), 1e-6)


def finger_up(lm, tip: int, pip: int) -> bool:
    """손가락 끝이 둘째 마디보다 손목에서 더 멀면 '펴진' 것으로 본다 (손 기울기에 강함)."""
    w = lm[WRIST]
    return dist(lm[tip], w) > dist(lm[pip], w) * 1.1


def thumb_out(lm) -> bool:
    """엄지 끝이 검지 뿌리에서 충분히 떨어져 있으면 엄지가 펴진 것."""
    return dist(lm[THUMB_TIP], lm[INDEX_MCP]) / hand_size(lm) > 0.6


def fingers_state(lm) -> tuple[bool, bool, bool, bool]:
    return (
        finger_up(lm, INDEX_TIP, INDEX_PIP),
        finger_up(lm, MIDDLE_TIP, MIDDLE_PIP),
        finger_up(lm, RING_TIP, RING_PIP),
        finger_up(lm, PINKY_TIP, PINKY_PIP),
    )


def classify(lm) -> str:
    i, m, r, p = fingers_state(lm)
    if i and m and r and p:
        return PALM if thumb_out(lm) else NONE
    if i and m and r and not p:
        return SWIPE
    if i and m and not r and not p:
        return SCROLL
    if i and not m and not r and p:
        return RIGHT
    if i and not m and not r and not p:
        return MOVE
    if not (i or m or r or p):
        return FIST
    return NONE


def pinch_ratio(lm) -> float:
    """엄지 끝~검지 끝 거리 / 손 크기. 작을수록 집은 상태."""
    return dist(lm[THUMB_TIP], lm[INDEX_TIP]) / hand_size(lm)


@dataclass
class Hysteresis:
    """깜빡임 방지: on 임계값 아래로 내려가야 켜지고, off 임계값 위로 올라가야 꺼진다."""
    on: float
    off: float
    state: bool = False

    def update(self, value: float) -> bool:
        if self.state and value > self.off:
            self.state = False
        elif not self.state and value < self.on:
            self.state = True
        return self.state
