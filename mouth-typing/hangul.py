"""자모(ㄱ, ㅏ, ...) 입력 목록을 완성된 한글 문자열로 조합한다.

    [ㅎ, ㅏ, ㄴ, ㄱ, ㅡ, ㄹ]  ──▶  "한글"

지우기는 마지막 자모 하나를 빼고 다시 조합하면 되므로 자연스럽게
'한' → '하' → 'ㅎ' 순서로 지워진다.
"""
CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
JONG = ["", "ㄱ", "ㄲ", "ㄳ", "ㄴ", "ㄵ", "ㄶ", "ㄷ", "ㄹ", "ㄺ", "ㄻ", "ㄼ", "ㄽ", "ㄾ",
        "ㄿ", "ㅀ", "ㅁ", "ㅂ", "ㅄ", "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"]
VOWEL_PAIRS = {("ㅗ", "ㅏ"): "ㅘ", ("ㅗ", "ㅐ"): "ㅙ", ("ㅗ", "ㅣ"): "ㅚ", ("ㅜ", "ㅓ"): "ㅝ",
               ("ㅜ", "ㅔ"): "ㅞ", ("ㅜ", "ㅣ"): "ㅟ", ("ㅡ", "ㅣ"): "ㅢ"}
FINAL_PAIRS = {("ㄱ", "ㅅ"): "ㄳ", ("ㄴ", "ㅈ"): "ㄵ", ("ㄴ", "ㅎ"): "ㄶ", ("ㄹ", "ㄱ"): "ㄺ",
               ("ㄹ", "ㅁ"): "ㄻ", ("ㄹ", "ㅂ"): "ㄼ", ("ㄹ", "ㅅ"): "ㄽ", ("ㄹ", "ㅌ"): "ㄾ",
               ("ㄹ", "ㅍ"): "ㄿ", ("ㄹ", "ㅎ"): "ㅀ", ("ㅂ", "ㅅ"): "ㅄ"}
FINAL_SPLIT = {v: k for k, v in FINAL_PAIRS.items()}


def is_consonant(c: str) -> bool:
    return c in CHO


def is_vowel(c: str) -> bool:
    return c in JUNG


def compose(tokens) -> str:
    out: list[str] = []
    cho = jung = jong = None

    def flush():
        nonlocal cho, jung, jong
        if cho and jung:
            out.append(chr(0xAC00 + (CHO.index(cho) * 21 + JUNG.index(jung)) * 28
                           + JONG.index(jong or "")))
        else:
            out.extend(c for c in (cho, jung) if c)
        cho = jung = jong = None

    for t in tokens:
        if is_consonant(t):
            if cho and jung and not jong and t in JONG:
                jong = t
            elif jong and (jong, t) in FINAL_PAIRS:
                jong = FINAL_PAIRS[(jong, t)]
            else:
                flush()
                cho = t
        elif is_vowel(t):
            if jong:                      # 받침이 다음 글자의 첫소리로 넘어감: 갑+ㅏ → 가바
                first, moved = FINAL_SPLIT.get(jong, (None, jong))
                jong = first
                flush()
                cho, jung = moved, t
            elif cho and not jung:
                jung = t
            elif jung and (jung, t) in VOWEL_PAIRS:
                jung = VOWEL_PAIRS[(jung, t)]
            else:
                flush()
                jung = t
        else:
            flush()
            out.append(t)
    flush()
    return "".join(out)
