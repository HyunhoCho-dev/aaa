"""자동으로 줄 → 글자를 차례대로 비추는 '스캔 키보드'.

  1단계: 줄 고르기                2단계: 글자 고르기
  ▶ ㄱ ㄴ ㄷ ㄹ ...  (불빛 이동)     ㄱ ㄴ [ㄷ] ㄹ ...  (불빛 이동)
    ㅇ ㅈ ㅊ ㅋ ...                 원하는 글자에서 '아' → 입력!
  원하는 줄에서 '아' → 2단계
"""
from __future__ import annotations

SPACE, BKSP, LANG, NUM, SEND, ENTER = "띄움", "지움", "한/영", "123", "보내기", "엔터"
CONTROLS = [SPACE, BKSP, LANG, NUM, SEND, ENTER]

LAYOUTS = {
    "ko": [list("ㅇㄱㄴㄷㄹㅁㅂ"), list("ㅅㅈㅊㅋㅌㅍㅎ"), list("ㅏㅓㅗㅜㅡㅣ"),
           list("ㅐㅔㅑㅕㅛㅠ"), list("ㄲㄸㅃㅆㅉㅒㅖ"), CONTROLS],
    "en": [list("abcdefg"), list("hijklmn"), list("opqrstu"), list("vwxyz.,"), CONTROLS],
    "num": [list("12345"), list("67890"), list(".,?!-~"), list("()@:/^"), CONTROLS],
}


class Scanner:
    def __init__(self, interval: float = 1.0):
        self.interval = interval
        self.layout = "ko"
        self.text_layout = "ko"
        self.level = "row"      # "row" = 줄 고르는 중, "col" = 글자 고르는 중
        self.row = self.col = 0
        self.last = 0.0
        self.loops = 0

    @property
    def rows(self):
        return LAYOUTS[self.layout]

    def tick(self, now: float):
        if now - self.last < self.interval:
            return
        self.last = now
        if self.level == "row":
            self.row = (self.row + 1) % len(self.rows)
        else:
            self.col += 1
            if self.col >= len(self.rows[self.row]):
                self.col = 0
                self.loops += 1
                if self.loops >= 2:     # 두 바퀴 돌도록 안 고르면 줄 고르기로 돌아감
                    self.level = "row"

    def select(self, now: float) -> str | None:
        self.last = now
        if self.level == "row":
            self.level, self.col, self.loops = "col", 0, 0
            return None
        key = self.rows[self.row][self.col]
        self.level = "row"
        if key == LANG:
            self.text_layout = self.layout = "en" if self.text_layout == "ko" else "ko"
            self.row = 0
        elif key == NUM:
            self.layout = self.text_layout if self.layout == "num" else "num"
            self.row = 0
        return key
