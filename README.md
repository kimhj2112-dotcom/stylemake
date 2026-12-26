# stylemake

내가 가진 옷 사진을 올려 두고, 날씨 · 일정에 맞춰 날마다 코디를 짜 주고, 없는 옷 · 헤어 · 화장품 · 향수를 추천하는 개인 사이트.
HTML · CSS · JavaScript + 파이썬(표준 라이브러리만, 설치할 것 없음).

## 켜기

```bash
python server.py              # http://127.0.0.1:8851 (브라우저가 열린다)
python server.py --no-browser
```

윈도우 · 리눅스 둘 다 같은 명령. 폰은 Tailscale https 8851 (`whatareaidoing/tailscale-serve.sh` · `.cmd`).

## 기능

| 탭 | 하는 일 |
|---|---|
| 오늘 | 날씨(Open-Meteo, 무료 · 키 없음) + 일정으로 내 옷장에서 코디를 고른다. **매일 07:00**(설정에서 바꿈)에 서버가 스스로 짜서 PC 알림 · 열어 둔 화면의 브라우저 알림으로 알린다 |
| 옷장 | 옷 사진 올리기(여러 장 · 끌어다 놓기) → AI가 이름 · 종류 · 색 · 계절 · 스타일 태그. 손으로 고칠 수 있다 |
| 없는 옷 | 옷장에 없는 옷의 종류 · 색 · 스타일 추천 + 쿠팡 · 네이버쇼핑 검색 링크 |
| 헤어 | 프로필(얼굴형 · 길이 · 모질)로 헤어스타일 추천 |
| 상품 | 화장품 · 향수 등을 쿠팡 · 네이버쇼핑에서 찾아 추천 (구매 · 결제는 하지 않는다) |

## AI 경로 — 제미나이 무료 규칙대로

설정의 「AI 순서」대로 시도하고, 다 안 되면 AI 없는 기본 규칙으로 끝까지 답한다.

1. **Claude** — `claude -p`를 따로 띄운다. 연결된 MCP(구글 캘린더)가 있으면 MCP로, 없으면 로그인된 브라우저를 조작한다:
   gemini.google.com(무료 웹)에 묻기 · 쿠팡/네이버쇼핑 검색. 옷 사진은 Claude가 직접 본다.
   - 브라우저는 PC마다 다르다 (`os.name`으로 나눔): **윈도우 노트북 → ego 브라우저**(`ego-browser` CLI, Bash에서 그 명령만 허용),
     **리눅스 PC → Claude in Chrome**. `AGENT_BROWSER=ego|chrome`으로 바꿀 수 있다.
2. **제미나이 API** — `gemini_gate.py`를 거친다. 무료 키(`set-free-gemini-key`)가 없으면 승인 없이는 부르지 않고 다음으로 넘어간다.
   flash 계열만 쓰고, 429 · 403 · 결제 오류가 나면 다른 모델로 바꾸지 않는다.
3. **기본 규칙** — `core/rules.py` (기온대별 코디, 캡슐 옷장, 얼굴형별 헤어, 기본 품목 + 검색 링크).

## 일정

- 설정에 구글 캘린더 **비공개 iCal 주소**를 넣으면 그것으로 읽는다(가장 빠름).
- 없으면 Claude의 구글 캘린더 MCP로 읽는다(읽기만).

## PC에만 있는 것 (GitHub에 안 올라감)

`data/` — 옷 사진(`photos/`), `wardrobe.json`, `settings.json`(iCal 주소 포함), 날마다 코디(`plans/`), 추천 결과.
두 PC의 옷장은 따로다. 하나로 쓰려면 `STYLEMAKE_DATA` 환경변수로 같은 폴더(예: 구글 드라이브)를 가리킨다.

## 선택 환경변수 (PC마다)

| 이름 | 뜻 |
|---|---|
| `STYLEMAKE_PORT` · `STYLEMAKE_HOST` | 기본 8851 · 127.0.0.1 |
| `STYLEMAKE_DATA` | 데이터 폴더 |
| `AGENT_BROWSER` | `ego`(윈도우 기본) · `chrome`(리눅스 기본) |
| `NAVER_CLIENT_ID` · `NAVER_CLIENT_SECRET` | 네이버 검색 API(무료) — 넣으면 상품 목록을 바로 보여준다 |
| `NTFY_TOPIC` | ntfy.sh로 폰 푸시(바깥 서비스, 기본은 끔) |
| `STYLEMAKE_GEMINI_MODEL` | 기본 `gemini-2.5-flash` (flash 계열만 받는다) |

`gemini_gate.py`는 `whatareaidoing/gemini_gate.py`의 복사본이다 (`python whatareaidoing/gemini_gate.py --copy`로 다시 복사).
