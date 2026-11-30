"""입 모양으로 타자를 치는 프로그램.

    😮 아 (입 크게 벌리기)       -> 불이 들어온 줄/글자 선택
    😁 이 (입꼬리 옆으로 당기기) -> 띄어쓰기
    😗 우 (입술 앞으로 내밀기)   -> 한 글자(자모) 지우기

실행:  python mouth_typing.py            ('보내기' 시 지금 활성 창에 붙여넣기)
       python mouth_typing.py --dry-run  (붙여넣기 없이 이 창 안에서만 연습)
종료:  이 창에서 Esc
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import tkinter as tk
import urllib.request

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision
from PIL import Image, ImageTk

import hangul
import mouth as M
import scanner as S

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
             "face_landmarker/float16/1/face_landmarker.task")
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "face_landmarker.task")
LIPS = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]

BG, FG = "#1e1e24", "#eeeeee"
KEY_BG, ROW_BG, KEY_ON = "#33333d", "#5a4d1e", "#f0a020"
SHAPE_COLOR = {M.OPEN: "#4caf50", M.SMILE: "#2196f3", M.PUCKER: "#e91e63"}


def ensure_model() -> str:
    if not os.path.exists(MODEL_PATH):
        print("얼굴 인식 모델을 내려받는 중... (최초 1회, 약 4MB)")
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    return MODEL_PATH


class App:
    def __init__(self, root: tk.Tk, args):
        self.root, self.dry_run = root, args.dry_run
        self.tokens: list[str] = []
        self.mouth = M.MouthReader()
        self.scan = S.Scanner(args.speed)
        self.flash_text, self.flash_until = "", 0.0
        self.gui = None
        if not self.dry_run:
            import pyautogui
            pyautogui.FAILSAFE = True
            self.gui = pyautogui

        self.cap = cv2.VideoCapture(args.camera)
        if not self.cap.isOpened():
            sys.exit(f"카메라 {args.camera}번을 열 수 없습니다. --camera 1 등으로 바꿔 보세요.")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self.landmarker = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=ensure_model()),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            output_face_blendshapes=True,
        ))
        self.last_ts = 0

        self.build_ui()
        self.render_keyboard()
        root.bind("<Escape>", lambda e: self.close())
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(10, self.loop)

    # ------------------------------------------------------------------ UI
    def build_ui(self):
        r = self.root
        r.title("입 모양 타자")
        r.configure(bg=BG)
        r.attributes("-topmost", True)

        self.text_var = tk.StringVar()
        tk.Label(r, textvariable=self.text_var, font=("", 26), bg="#0d0d10", fg=FG,
                 anchor="w", padx=12, pady=10, wraplength=760, justify="left"
                 ).pack(fill="x", padx=10, pady=(10, 4))

        mid = tk.Frame(r, bg=BG)
        mid.pack(fill="x", padx=10)
        self.video = tk.Label(mid, bg="black")
        self.video.pack(side="left")

        side = tk.Frame(mid, bg=BG)
        side.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.shape_var = tk.StringVar()
        tk.Label(side, textvariable=self.shape_var, font=("", 18, "bold"), bg=BG, fg=FG
                 ).pack(anchor="w")
        self.meter = tk.Canvas(side, width=380, height=120, bg=BG, highlightthickness=0)
        self.meter.pack(anchor="w", pady=4)
        self.sliders = {}
        for shape in (M.OPEN, M.SMILE, M.PUCKER):
            s = tk.Scale(side, from_=0.1, to=0.95, resolution=0.05, orient="horizontal",
                         length=300, label=f"'{shape}' 감도 기준선 (낮을수록 예민)",
                         bg=BG, fg=FG, highlightthickness=0, troughcolor="#444",
                         command=lambda v, sh=shape: self.mouth.th.__setitem__(sh, float(v)))
            s.set(self.mouth.th[shape])
            s.pack(anchor="w")
        s = tk.Scale(side, from_=0.4, to=2.5, resolution=0.1, orient="horizontal", length=300,
                     label="불빛 이동 간격 (초)", bg=BG, fg=FG, highlightthickness=0,
                     troughcolor="#444", command=lambda v: setattr(self.scan, "interval", float(v)))
        s.set(self.scan.interval)
        s.pack(anchor="w")

        self.kb = tk.Frame(r, bg=BG)
        self.kb.pack(fill="x", padx=10, pady=8)

        help_text = ("😮 '아' = 선택     😁 '이' = 띄어쓰기     😗 '우' = 지우기     Esc = 종료\n"
                     "'보내기'를 고르면 쓴 글이 지금 활성화된 창(메모장, 카톡 입력칸 등)에 붙여넣어집니다.")
        if self.dry_run:
            help_text += "\n[연습 모드] 실제로 붙여넣지는 않습니다."
        tk.Label(r, text=help_text, bg=BG, fg="#aaaaaa", font=("", 11), justify="left"
                 ).pack(anchor="w", padx=12, pady=(0, 10))

    def render_keyboard(self):
        for w in self.kb.winfo_children():
            w.destroy()
        self.key_labels = []
        for ri, row in enumerate(self.scan.rows):
            fr = tk.Frame(self.kb, bg=BG)
            fr.pack(anchor="w", pady=2)
            labels = []
            for key in row:
                wide = key in S.CONTROLS
                lab = tk.Label(fr, text=key, font=("", 15 if wide else 20, "bold"),
                               width=6 if wide else 3, bg=KEY_BG, fg=FG, pady=4)
                lab.pack(side="left", padx=2)
                labels.append(lab)
            self.key_labels.append(labels)
        self.shown_layout = self.scan.layout

    def paint_keyboard(self):
        if self.shown_layout != self.scan.layout:
            self.render_keyboard()
        for ri, labels in enumerate(self.key_labels):
            for ci, lab in enumerate(labels):
                if ri == self.scan.row and self.scan.level == "col" and ci == self.scan.col:
                    color = KEY_ON
                elif ri == self.scan.row:
                    color = KEY_ON if self.scan.level == "row" else ROW_BG
                else:
                    color = KEY_BG
                if lab.cget("bg") != color:
                    lab.configure(bg=color, fg="#111" if color == KEY_ON else FG)

    def paint_meter(self):
        c = self.meter
        c.delete("all")
        for i, shape in enumerate((M.OPEN, M.SMILE, M.PUCKER)):
            y = 10 + i * 36
            v = min(self.mouth.values[shape], 1.0)
            c.create_text(4, y + 12, text=shape, anchor="w", fill=FG, font=("", 16, "bold"))
            c.create_rectangle(40, y, 360, y + 24, fill="#2a2a30", outline="")
            c.create_rectangle(40, y, 40 + 320 * v, y + 24, fill=SHAPE_COLOR[shape], outline="")
            tx = 40 + 320 * self.mouth.th[shape]
            c.create_line(tx, y - 3, tx, y + 27, fill="white", width=2)

    # --------------------------------------------------------------- 동작
    def act(self, key: str):
        if key == S.SPACE:
            self.tokens.append(" ")
        elif key == S.BKSP:
            if self.tokens:
                self.tokens.pop()
        elif key == S.SEND:
            self.send(enter=False)
        elif key == S.ENTER:
            self.send(enter=True)
        elif key in (S.LANG, S.NUM):
            pass
        else:
            self.tokens.append(key)

    def send(self, enter: bool):
        text = hangul.compose(self.tokens)
        self.show(f"보냄: {text}" if text else ("엔터" if enter else "보낼 글이 없어요"))
        if self.gui:
            if text:
                # 한글은 키 입력으로 치기 어려우므로 클립보드에 넣고 붙여넣기 한다
                self.root.clipboard_clear()
                self.root.clipboard_append(text)
                self.root.update()
                self.gui.hotkey("command" if sys.platform == "darwin" else "ctrl", "v")
            if enter:
                time.sleep(0.05)
                self.gui.press("enter")
        self.tokens.clear()

    def show(self, msg: str):
        self.flash_text, self.flash_until = msg, time.monotonic() + 1.5
        print(msg)

    # ---------------------------------------------------------- 메인 루프
    def loop(self):
        ok, frame = self.cap.read()
        if ok:
            frame = cv2.flip(frame, 1)
            ts = max(int(time.monotonic() * 1000), self.last_ts + 1)
            self.last_ts = ts
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            res = self.landmarker.detect_for_video(
                mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)
            now = time.monotonic()

            bs = None
            if res.face_blendshapes:
                bs = {c.category_name: c.score for c in res.face_blendshapes[0]}
                h, w = rgb.shape[:2]
                pts = [(int(res.face_landmarks[0][i].x * w), int(res.face_landmarks[0][i].y * h))
                       for i in LIPS]
                for a, b in zip(pts, pts[1:] + pts[:1]):
                    cv2.line(rgb, a, b, (0, 255, 0), 2)

            event = self.mouth.update(bs, now)
            if event == M.OPEN:
                key = self.scan.select(now)
                if key:
                    self.act(key)
            elif event == M.SMILE:
                self.act(S.SPACE)
            elif event == M.PUCKER:
                self.act(S.BKSP)
            self.scan.tick(now)

            img = Image.fromarray(rgb).resize((320, 240))
            self.photo = ImageTk.PhotoImage(img)
            self.video.configure(image=self.photo)

            shown = self.flash_text if now < self.flash_until else ""
            self.text_var.set((hangul.compose(self.tokens) + "▏") + (f"    ({shown})" if shown else ""))
            self.shape_var.set(f"지금 입 모양: {self.mouth.shape}")
            self.paint_meter()
            self.paint_keyboard()
        self.root.after(15, self.loop)

    def close(self):
        self.cap.release()
        self.landmarker.close()
        self.root.destroy()


def main():
    ap = argparse.ArgumentParser(description="입 모양으로 타자 치기")
    ap.add_argument("--camera", type=int, default=0, help="카메라 번호 (기본 0)")
    ap.add_argument("--speed", type=float, default=1.0, help="불빛 이동 간격(초), 기본 1.0")
    ap.add_argument("--dry-run", action="store_true", help="붙여넣기 없이 연습만")
    args = ap.parse_args()
    root = tk.Tk()
    App(root, args)
    root.mainloop()


if __name__ == "__main__":
    main()
