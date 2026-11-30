# ✊✊ 제스처로 컴퓨터 끄기 (Gesture Shutdown)

웹캠 앞에서 **양손 주먹을 3초** 보여주면 모든 프로그램을 닫고 컴퓨터를 끕니다.

## 흐름

```
   ✊   ✊           ⏳ 3초 유지             ⚠️ 10초 카운트다운            💤
  양손 주먹   ──▶   [■■■■■■□□□]   ──▶      화면이 빨개짐       ──▶   프로그램 종료
                    주먹 풀면 처음으로       "SHUTDOWN IN 7"           + 전원 끄기
                                                │
                                        🖐️ 손바닥 / Esc
                                                ▼
                                             ❌ 취소
```

## 안전장치

| 안전장치 | 이유 |
|---|---|
| **양손** 모두 주먹이어야 함 | 한 손 주먹은 평소에도 자주 나옴 |
| 3초 동안 유지 | 순간적인 동작으로는 안 켜짐 |
| 10초 카운트다운 + 손바닥/Esc로 취소 | 실수했을 때 되돌릴 시간 |
| 기본은 **일반 종료** | 저장 안 한 문서가 있으면 "저장할까요?" 창이 떠서 작업이 안 날아감 |

## 설치 & 실행

```bash
cd gesture-shutdown
pip install -r requirements.txt
```

**먼저 꼭 테스트 모드로 해보세요** (실제로 끄지 않음):

```bash
python gesture_shutdown.py --test
```

실제 사용:

```bash
python gesture_shutdown.py
```

저장 안 한 프로그램까지 강제로 닫고 끄기 (작업 내용이 사라질 수 있음!):

```bash
python gesture_shutdown.py --force
```

- 프로그램 종료: 카메라 창에서 `q`
- 운영체제별 끄는 명령:

```
 Windows : shutdown /s /t 0        (--force 시 /f 추가)
 macOS   : System Events → 시스템 종료 (--force 시 sudo shutdown -h now)
 Linux   : systemctl poweroff      (--force 시 -i 추가)
```
