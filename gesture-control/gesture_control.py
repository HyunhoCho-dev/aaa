"""웹캠 손 제스처로 컴퓨터(마우스·키보드)를 조작하는 프로그램.

실행:  python gesture_control.py            (실제 조작)
       python gesture_control.py --dry-run  (조작 없이 인식 결과만 화면에 표시)
종료:  카메라 창에서 q 또는 ESC
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import urllib.request

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

import gestures as g

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
             "hand_landmarker/float16/1/hand_landmarker.task")
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hand_landmarker.task")

# ---- 조정 가능한 값 -------------------------------------------------------
FRAME_MARGIN = 0.18      # 카메라 화면 가장자리 18%는 버리고 안쪽 영역을 모니터 전체에 대응
SMOOTHING = 0.25         # 0~1, 작을수록 커서가 부드럽지만 느리게 따라옴
PINCH_ON, PINCH_OFF = 0.35, 0.50   # 엄지·검지 집기 판정 (손 크기 대비 거리)
SCROLL_GAIN = 2500       # 스크롤 민감도
SWIPE_DIST = 0.18        # 화면 폭 대비 이만큼 좌우로 움직이면 스와이프
SWIPE_TIME = 0.6         # 이 시간(초) 안에 움직여야 스와이프
PALM_HOLD = 1.0          # 손바닥을 이 시간(초) 보여주면 제어 ON/OFF
RIGHT_HOLD = 0.4         # 🤘 를 이 시간 유지하면 우클릭
COOLDOWN = 0.8           # 스와이프·우클릭·토글 후 재입력 대기 시간
# --------------------------------------------------------------------------


def ensure_model() -> str:
    if not os.path.exists(MODEL_PATH):
        print("손 인식 모델을 내려받는 중... (최초 1회, 약 7MB)")
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    return MODEL_PATH


class DryRunMouse:
    """--dry-run 용 가짜 pyautogui. 실제로 아무것도 누르지 않는다."""
    FAILSAFE = True
    PAUSE = 0

    def size(self):
        return (1920, 1080)

    def __getattr__(self, name):
        return lambda *a, **k: None


class Controller:
    def __init__(self, gui, dry_run: bool):
        self.gui = gui
        self.dry_run = dry_run
        self.sw, self.sh = gui.size()
        self.enabled = True
        self.cx, self.cy = self.sw / 2, self.sh / 2
        self.pinch = g.Hysteresis(PINCH_ON, PINCH_OFF)
        self.mouse_down = False
        self.prev_scroll_y = None
        self.swipe_hist: list[tuple[float, float]] = []
        self.gesture_since = 0.0
        self.last_gesture = g.NONE
        self.cooldown_until = 0.0
        self.message = ""
        self.message_until = 0.0

    def flash(self, text: str, now: float):
        self.message, self.message_until = text, now + 1.0
        print(text)

    def release_mouse(self):
        if self.mouse_down:
            self.gui.mouseUp()
            self.mouse_down = False

    def to_screen(self, x: float, y: float) -> tuple[float, float]:
        m = FRAME_MARGIN
        nx = min(max((x - m) / (1 - 2 * m), 0.0), 1.0)
        ny = min(max((y - m) / (1 - 2 * m), 0.0), 1.0)
        # 화면 모서리에 닿으면 pyautogui 안전장치가 걸리므로 2px 안쪽으로 제한
        return 2 + nx * (self.sw - 5), 2 + ny * (self.sh - 5)

    def update(self, lm, now: float) -> str:
        gesture = g.classify(lm)
        if gesture != self.last_gesture:
            self.last_gesture, self.gesture_since = gesture, now
            self.prev_scroll_y = None
            self.swipe_hist.clear()
            if gesture != g.MOVE:
                self.release_mouse()
                self.pinch.state = False
        held = now - self.gesture_since
        ready = now >= self.cooldown_until

        # 손바닥 1초 유지 -> 제어 켜기/끄기 (꺼져 있을 때도 동작)
        if gesture == g.PALM and held >= PALM_HOLD and ready:
            self.enabled = not self.enabled
            self.cooldown_until = now + COOLDOWN * 2
            self.flash("제어 ON" if self.enabled else "제어 OFF (손바닥 1초로 다시 켜기)", now)
        if not self.enabled:
            return gesture

        if gesture == g.MOVE:
            # 검지 뿌리(5번)를 기준점으로 써서, 집기 동작 중에도 커서가 흔들리지 않게 함
            tx, ty = self.to_screen(lm[g.INDEX_MCP].x, lm[g.INDEX_MCP].y)
            self.cx += (tx - self.cx) * SMOOTHING
            self.cy += (ty - self.cy) * SMOOTHING
            self.gui.moveTo(self.cx, self.cy)
            pinched = self.pinch.update(g.pinch_ratio(lm))
            if pinched and not self.mouse_down:
                self.gui.mouseDown()
                self.mouse_down = True
            elif not pinched and self.mouse_down:
                self.gui.mouseUp()
                self.mouse_down = False

        elif gesture == g.SCROLL:
            y = (lm[g.INDEX_TIP].y + lm[g.MIDDLE_TIP].y) / 2
            if self.prev_scroll_y is not None:
                dy = self.prev_scroll_y - y          # 손을 올리면 위로 스크롤
                amount = int(dy * SCROLL_GAIN)
                if abs(amount) >= 1:
                    self.gui.scroll(amount)
                    self.prev_scroll_y = y
            else:
                self.prev_scroll_y = y

        elif gesture == g.SWIPE and ready:
            x = lm[g.MIDDLE_MCP].x
            self.swipe_hist.append((now, x))
            self.swipe_hist = [(t, v) for t, v in self.swipe_hist if now - t <= SWIPE_TIME]
            dx = x - self.swipe_hist[0][1]
            if abs(dx) >= SWIPE_DIST:
                key = "right" if dx > 0 else "left"
                self.gui.press(key)
                self.flash(f"스와이프 → {key} 키", now)
                self.swipe_hist.clear()
                self.cooldown_until = now + COOLDOWN

        elif gesture == g.RIGHT and held >= RIGHT_HOLD and ready:
            self.gui.click(button="right")
            self.flash("우클릭", now)
            self.cooldown_until = now + COOLDOWN

        return gesture


def draw_overlay(frame, lm, gesture: str, ctl: Controller, now: float):
    h, w = frame.shape[:2]
    m = FRAME_MARGIN
    cv2.rectangle(frame, (int(w * m), int(h * m)), (int(w * (1 - m)), int(h * (1 - m))),
                  (255, 200, 0), 1)
    if lm is not None:
        pts = [(int(p.x * w), int(p.y * h)) for p in lm]
        for a, b in g.HAND_CONNECTIONS:
            cv2.line(frame, pts[a], pts[b], (0, 255, 0), 2)
        for p in pts:
            cv2.circle(frame, p, 4, (0, 0, 255), -1)
        if gesture == g.MOVE:
            color = (0, 0, 255) if ctl.mouse_down else (255, 255, 255)
            cv2.line(frame, pts[g.THUMB_TIP], pts[g.INDEX_TIP], color, 2)

    status = "ON" if ctl.enabled else "OFF"
    mode = "DRY-RUN " if ctl.dry_run else ""
    label = f"{mode}[{status}] {gesture}" + (" (CLICK)" if ctl.mouse_down else "")
    cv2.rectangle(frame, (0, 0), (w, 36), (0, 0, 0), -1)
    cv2.putText(frame, label, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                (0, 255, 0) if ctl.enabled else (0, 0, 255), 2)
    if now < ctl.message_until:
        ascii_msg = {"우클릭": "RIGHT CLICK"}.get(ctl.message, "")
        if ctl.message.startswith("스와이프"):
            ascii_msg = "SWIPE " + ctl.message.split()[-2].upper()
        elif ctl.message.startswith("제어"):
            ascii_msg = "CONTROL " + status
        cv2.putText(frame, ascii_msg, (10, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 255), 2)


def main():
    ap = argparse.ArgumentParser(description="손 제스처로 컴퓨터 조작")
    ap.add_argument("--camera", type=int, default=0, help="카메라 번호 (기본 0)")
    ap.add_argument("--dry-run", action="store_true", help="실제 조작 없이 인식만 확인")
    args = ap.parse_args()

    if args.dry_run:
        gui = DryRunMouse()
    else:
        import pyautogui as gui
        gui.FAILSAFE = True   # 마우스를 화면 모서리로 세게 밀면 프로그램이 멈추는 비상 정지
        gui.PAUSE = 0

    options = vision.HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=ensure_model()),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=1,
        min_hand_detection_confidence=0.6,
        min_hand_presence_confidence=0.6,
        min_tracking_confidence=0.5,
    )
    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        sys.exit(f"카메라 {args.camera}번을 열 수 없습니다. --camera 1 등으로 바꿔 보세요.")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    ctl = Controller(gui, args.dry_run)
    last_ts = 0
    print("시작! 카메라 창에서 q 또는 ESC로 종료합니다.")
    with vision.HandLandmarker.create_from_options(options) as landmarker:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frame = cv2.flip(frame, 1)   # 거울 모드: 손을 오른쪽으로 → 커서도 오른쪽
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            ts = max(int(time.monotonic() * 1000), last_ts + 1)
            last_ts = ts
            result = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)

            now = time.monotonic()
            lm = result.hand_landmarks[0] if result.hand_landmarks else None
            if lm is not None:
                gesture = ctl.update(lm, now)
            else:
                gesture = g.NONE
                ctl.release_mouse()
                ctl.last_gesture = g.NONE

            draw_overlay(frame, lm, gesture, ctl, now)
            cv2.imshow("Gesture Control", frame)
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break

    ctl.release_mouse()
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
