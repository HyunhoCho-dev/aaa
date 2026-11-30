"""손 제스처로 컴퓨터 끄기.

    ✊✊ 양손 주먹 3초 유지  ──▶  ⚠️ 10초 카운트다운  ──▶  모든 프로그램 종료 + 전원 끄기
                                   │
                                   └─ 🖐️ 손바닥 보이기 / Esc  ──▶  취소

실행:  python gesture_shutdown.py           (실제로 꺼짐)
       python gesture_shutdown.py --test    (끄지 않고 "꺼질 뻔했다"고만 표시)
종료:  카메라 창에서 q
"""
from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
import time
import urllib.request

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
             "hand_landmarker/float16/1/hand_landmarker.task")
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hand_landmarker.task")

HOLD_SECONDS = 3.0        # 양손 주먹을 이만큼 유지해야 카운트다운 시작
COUNTDOWN_SECONDS = 10    # 이 시간 안에 손바닥을 보이면 취소

IDLE, HOLDING, COUNTDOWN, DONE = "IDLE", "HOLDING", "COUNTDOWN", "DONE"

CONNECTIONS = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10),
               (10, 11), (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (17, 18),
               (18, 19), (19, 20), (0, 17)]


# ------------------------------------------------------------ 손 모양 판별
def _d(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def fingers_up(lm) -> list[bool]:
    """검지·중지·약지·새끼가 펴졌는지. 손목→끝이 손목→둘째마디보다 멀면 폄."""
    w = lm[0]
    return [_d(lm[tip], w) > _d(lm[pip], w) * 1.1 for tip, pip in ((8, 6), (12, 10), (16, 14), (20, 18))]


def is_fist(lm) -> bool:
    return not any(fingers_up(lm))


def is_palm(lm) -> bool:
    return all(fingers_up(lm))


# ------------------------------------------------------------ 컴퓨터 끄기
def shutdown_command(force: bool) -> list[str]:
    if sys.platform.startswith("win"):
        # /s 끄기, /t 0 바로. /f 는 저장 안 한 프로그램도 강제로 닫음
        return ["shutdown", "/s", "/t", "0"] + (["/f"] if force else [])
    if sys.platform == "darwin":
        if force:
            return ["sudo", "shutdown", "-h", "now"]
        return ["osascript", "-e", 'tell application "System Events" to shut down']
    return ["systemctl", "poweroff"] + (["-i"] if force else [])


def shutdown(force: bool, test: bool):
    cmd = shutdown_command(force)
    if test:
        print("[테스트 모드] 실제였다면 이 명령을 실행했습니다:", " ".join(cmd))
        return
    print("컴퓨터를 끕니다:", " ".join(cmd))
    subprocess.run(cmd, check=False)


# ------------------------------------------------------------ 상태 기계
class ShutdownTrigger:
    """IDLE ─(양손 주먹)─▶ HOLDING ─(3초)─▶ COUNTDOWN ─(10초)─▶ DONE
                 ▲            │                 │
                 └─(주먹 풂)───┘                 └─(손바닥/Esc)─▶ IDLE (취소)"""

    def __init__(self, hold=HOLD_SECONDS, countdown=COUNTDOWN_SECONDS):
        self.hold, self.countdown = hold, countdown
        self.state = IDLE
        self.since = 0.0

    def update(self, hands: list, now: float) -> str:
        fists = len(hands) == 2 and all(is_fist(h) for h in hands)
        palm = any(is_palm(h) for h in hands)

        if self.state == IDLE and fists:
            self.state, self.since = HOLDING, now
        elif self.state == HOLDING:
            if not fists:
                self.state = IDLE
            elif now - self.since >= self.hold:
                self.state, self.since = COUNTDOWN, now
                print(f"\a⚠️  {self.countdown}초 뒤 컴퓨터가 꺼집니다! 취소하려면 손바닥을 보이거나 Esc")
        elif self.state == COUNTDOWN:
            if palm:
                self.cancel()
            elif now - self.since >= self.countdown:
                self.state = DONE
        return self.state

    def cancel(self):
        if self.state == COUNTDOWN:
            print("취소했습니다.")
        self.state = IDLE

    def remaining(self, now: float) -> float:
        total = self.hold if self.state == HOLDING else self.countdown
        return max(total - (now - self.since), 0.0)


# ------------------------------------------------------------ 화면 표시
def draw(frame, hands, trig: ShutdownTrigger, now: float, test: bool):
    h, w = frame.shape[:2]
    for lm in hands:
        pts = [(int(p.x * w), int(p.y * h)) for p in lm]
        color = (0, 0, 255) if is_fist(lm) else (0, 255, 0)
        for a, b in CONNECTIONS:
            cv2.line(frame, pts[a], pts[b], color, 2)

    top = "TEST MODE  " if test else ""
    cv2.rectangle(frame, (0, 0), (w, 34), (0, 0, 0), -1)
    cv2.putText(frame, top + "Both fists 3s = SHUTDOWN   |   q = quit", (10, 23),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

    if trig.state == HOLDING:
        ratio = 1 - trig.remaining(now) / trig.hold
        cv2.rectangle(frame, (40, h - 60), (40 + int((w - 80) * ratio), h - 30), (0, 165, 255), -1)
        cv2.rectangle(frame, (40, h - 60), (w - 40, h - 30), (255, 255, 255), 2)
        cv2.putText(frame, "Hold...", (40, h - 70), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 165, 255), 2)
    elif trig.state == COUNTDOWN:
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (w, h), (0, 0, 200), -1)
        cv2.addWeighted(overlay, 0.45, frame, 0.55, 0, frame)
        n = math.ceil(trig.remaining(now))
        cv2.putText(frame, "SHUTDOWN IN", (w // 2 - 150, h // 2 - 70),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.3, (255, 255, 255), 3)
        cv2.putText(frame, str(n), (w // 2 - 50 if n >= 10 else w // 2 - 30, h // 2 + 50),
                    cv2.FONT_HERSHEY_SIMPLEX, 4, (255, 255, 255), 8)
        cv2.putText(frame, "Show OPEN PALM or press ESC to cancel", (30, h - 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2)


def ensure_model() -> str:
    if not os.path.exists(MODEL_PATH):
        print("손 인식 모델을 내려받는 중... (최초 1회, 약 7MB)")
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    return MODEL_PATH


def main():
    ap = argparse.ArgumentParser(description="손 제스처로 컴퓨터 끄기")
    ap.add_argument("--test", action="store_true", help="실제로 끄지 않고 시험만")
    ap.add_argument("--force", action="store_true",
                    help="저장 안 한 프로그램도 강제로 닫음 (작업 내용이 사라질 수 있음)")
    ap.add_argument("--camera", type=int, default=0)
    args = ap.parse_args()

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        sys.exit(f"카메라 {args.camera}번을 열 수 없습니다. --camera 1 등으로 바꿔 보세요.")

    options = vision.HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=ensure_model()),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=2,
        min_hand_detection_confidence=0.6,
        min_hand_presence_confidence=0.6,
        min_tracking_confidence=0.5,
    )
    trig = ShutdownTrigger()
    win = "Gesture Shutdown"
    last_ts = 0
    print("대기 중... 양손 주먹을 3초 유지하면 끄기 카운트다운이 시작됩니다." + (" [테스트 모드]" if args.test else ""))

    with vision.HandLandmarker.create_from_options(options) as landmarker:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frame = cv2.flip(frame, 1)
            ts = max(int(time.monotonic() * 1000), last_ts + 1)
            last_ts = ts
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            res = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)
            now = time.monotonic()

            before = trig.state
            state = trig.update(res.hand_landmarks, now)
            if state == COUNTDOWN and before != COUNTDOWN:
                try:   # 카운트다운이 시작되면 창을 맨 앞으로
                    cv2.setWindowProperty(win, cv2.WND_PROP_TOPMOST, 1)
                except cv2.error:
                    pass

            draw(frame, res.hand_landmarks, trig, now, args.test)
            cv2.imshow(win, frame)
            key = cv2.waitKey(1) & 0xFF
            if key == 27:
                trig.cancel()
            elif key == ord("q") and trig.state != COUNTDOWN:
                break

            if state == DONE:
                cap.release()
                cv2.destroyAllWindows()
                shutdown(args.force, args.test)
                if not args.test:
                    return
                print("[테스트 모드] 다시 대기합니다.")
                trig.state = IDLE
                cap = cv2.VideoCapture(args.camera)

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
