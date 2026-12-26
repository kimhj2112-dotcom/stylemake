"""AI 경로 — 무료 규칙(whatareaidoing/gemini-free-rules.md) 순서대로 시도한다.

  claude      Claude Code(`claude -p`)를 따로 띄운다. 이 Claude는 사용자의 MCP(구글 캘린더 등)와
              로그인된 브라우저를 쓴다 → gemini.google.com(무료 웹)에 물어보거나,
              쇼핑 사이트를 검색하거나, 옷 사진을 직접 본다. (사용자의 Claude 구독으로 돈다)
              브라우저는 PC마다 다르다 — 윈도우 노트북: ego 브라우저(`ego-browser` CLI),
              리눅스 PC: Claude in Chrome. 환경변수 AGENT_BROWSER=ego|chrome 으로 바꿀 수 있다.
  gemini_api  제미나이 API. 반드시 gemini_gate 를 거친다 — 무료 키가 없으면 승인 없이는 멈춘다.
              모델은 flash 계열만 쓴다.
  rules       AI 없이 이 사이트 안의 규칙(core/rules.py)으로.

결제 · 구매 · 유료 플랜은 어느 경로에서도 하지 않는다 (Claude에게 주는 지시에도 넣는다).
"""

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gemini_gate as gate  # noqa: E402

PROJECT = "stylemake"
GEMINI_MODEL = os.environ.get("STYLEMAKE_GEMINI_MODEL", "gemini-2.5-flash")
CLAUDE_TIMEOUT = int(os.environ.get("STYLEMAKE_CLAUDE_TIMEOUT", "600"))
# 윈도우 노트북은 ego 브라우저, 리눅스 PC는 Claude in Chrome (makeshort 와 같은 나눔)
BROWSER = os.environ.get("AGENT_BROWSER") or ("ego" if os.name == "nt" else "chrome")
BROWSER_NAME = {"ego": "ego 브라우저", "chrome": "Claude in Chrome"}.get(BROWSER, BROWSER)

NO_PAY = ("절대 하지 말 것: 구매 · 장바구니 담기 · 결제 · 구독 · 유료 플랜 업그레이드 · 로그인 정보 입력 · 글 올리기. "
          "무료 사용량이 끝났다는 화면이나 결제 · 업그레이드 권유가 뜨면 누르지 말고 그 단계는 건너뛴다. "
          "검색하고 읽기만 한다.")


class Skip(RuntimeError):
    """이 경로는 지금 못 쓴다 → 다음 경로로."""


def gemini_model_ok(model):
    """기본 · flash · flash-lite 만. pro · image · imagen · veo 같은 이름은 쓰지 않는다."""
    m = (model or "").lower()
    return "flash" in m and not gate.is_paid_model(m)


# ---------- 제미나이 API (무료 키 + 관문) ----------

def gemini_api(what, prompt, image=None, search=False):
    if not gemini_model_ok(GEMINI_MODEL):
        raise Skip(f"{GEMINI_MODEL} 은(는) 유료일 수 있는 모델이라 쓰지 않아요.")
    try:
        key = gate.text_key(PROJECT, what)
    except gate.NeedApproval as e:
        raise Skip(str(e))
    except gate.NoKey as e:
        raise Skip(str(e))
    parts = [{"text": prompt}]
    if image:
        data, mime = image
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}})
    body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"temperature": 0.7}}
    if search:
        body["tools"] = [{"google_search": {}}]
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
        json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            out = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        # 429 · 403 · 결제 오류 → 다른 모델로 다시 시도하지 않고 다음 경로로
        raise Skip(f"제미나이 API 오류 {e.code} — 다른 모델로 바꾸지 않고 다음 방법으로 넘어가요.")
    except (urllib.error.URLError, TimeoutError) as e:
        raise Skip(f"제미나이 API 연결 실패: {e}")
    text = "".join(p.get("text", "") for c in out.get("candidates", [])[:1]
                   for p in c.get("content", {}).get("parts", []))
    return parse_json(text)


def parse_json(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.strip("`").split("\n", 1)[-1]
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b < a:
        raise Skip("AI 답에서 JSON을 찾지 못했어요.")
    try:
        return json.loads(text[a:b + 1])
    except ValueError:
        raise Skip("AI 답의 JSON을 읽지 못했어요.")


# ---------- Claude Code (MCP · 브라우저) ----------

def browser_intro():
    """Claude에게 줄 「브라우저 쓰는 법」 첫 줄 — 이 PC 쪽만."""
    if BROWSER == "ego":
        return ("브라우저는 사용자가 로그인해 둔 **ego 브라우저**를 쓴다. 먼저 `ego-browser skill` 을 실행해 사용법을 읽고, "
                "작업 공간(taskSpace) 하나를 새로 열어 그 안에서만 탭을 연다. 사용자의 다른 탭 · 작업 공간은 건드리지 않는다. "
                "Claude in Chrome 은 쓰지 않는다. 끝나면 연 탭을 닫는다.")
    return ("브라우저는 **Claude in Chrome**(사용자의 로그인된 크롬, `mcp__claude-in-chrome__*` 도구)을 쓴다. "
            "`tabs_context_mcp`(createIfEmpty) 다음 `tabs_create_mcp` 로 새 탭을 열어 그 탭에서만 일하고, "
            "글은 `get_page_text` 로 읽는다. 사용자의 다른 탭은 건드리지 않는다. ego-browser 는 쓰지 않는다. 끝나면 연 탭을 닫는다.")

def claude_available():
    return bool(shutil.which("claude"))


def claude(prompt, schema, tools=(), browser=False, files=None):
    """claude -p 로 따로 도는 Claude에게 맡긴다. files: {이름: 바이트} — 임시 폴더에 두고 Read 로 읽힌다."""
    exe = shutil.which("claude")
    if not exe:
        raise Skip("Claude Code CLI(claude)가 없어요.")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "PASEO_"))}
    allowed = list(tools) + (["Read"] if files else [])
    use_chrome = browser and BROWSER == "chrome"
    if use_chrome:
        allowed.append("mcp__claude-in-chrome")
    elif browser and BROWSER == "ego":
        if not shutil.which("ego-browser"):
            raise Skip("ego 브라우저(ego-browser 명령)를 찾지 못했어요.")
        # ego-browser 명령만 허용 (스크립트 파일은 임시 폴더에 Write 로 써서 넘긴다)
        allowed += ["Bash(ego-browser:*)", "Write", "Read"]
        prompt = browser_intro() + "\n\n" + prompt
    if use_chrome:
        prompt = browser_intro() + "\n\n" + prompt
    cmd = [exe, "-p", "--output-format", "json", "--json-schema", json.dumps(schema),
           "--permission-mode", "dontAsk", "--chrome" if use_chrome else "--no-chrome"]
    if allowed:
        cmd += ["--allowedTools", ",".join(allowed)]
    with tempfile.TemporaryDirectory(prefix="stylemake-") as tmp:
        for name, data in (files or {}).items():
            (Path(tmp) / name).write_bytes(data)
        try:
            r = subprocess.run(cmd, input=prompt + "\n\n" + NO_PAY, cwd=tmp, env=env, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=CLAUDE_TIMEOUT,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise Skip("Claude가 제시간에 끝내지 못했어요.")
    if r.returncode != 0:
        raise Skip("Claude 실행 실패: " + ((r.stderr or r.stdout).strip()[-200:] or "알 수 없음"))
    try:
        out = json.loads(r.stdout)
    except ValueError:
        raise Skip("Claude 답을 읽지 못했어요.")
    if out.get("is_error"):
        raise Skip("Claude 오류: " + str(out.get("result", ""))[-200:])
    if out.get("structured_output") is not None:
        return out["structured_output"]
    return parse_json(str(out.get("result", "")))


# ---------- 순서대로 시도 ----------

def run(order, *, what, prompt, schema, rules_fn, claude_prompt=None, claude_tools=(), browser=True,
        image=None, search=False):
    """order 대로 시도하고 (결과, 쓴 경로, 건너뛴 이유들) 을 돌려준다. rules 는 언제나 마지막 안전망."""
    notes = []
    order = [o for o in order if o in ("claude", "gemini_api", "rules")] or ["rules"]
    if "rules" not in order:
        order.append("rules")
    for way in order:
        try:
            if way == "claude":
                files = {"photo" + image[2]: image[0]} if image else None
                cp = claude_prompt or (
                    "새 탭에서 https://gemini.google.com/app 을 열고 아래 질문을 그대로 "
                    "제미나이에게 물어본 뒤, 제미나이의 답을 정해진 JSON 형식으로 옮겨 돌려줘. 제미나이 웹이 안 되면 "
                    "네가 직접 웹을 검색해서 답해. 탭은 끝나면 닫아.\n\n질문:\n" + prompt)
                if files:
                    cp += "\n\n사진 파일: " + next(iter(files)) + " (Read 도구로 직접 봐)"
                return claude(cp, schema, claude_tools, browser=browser and not image, files=files), "claude", notes
            if way == "gemini_api":
                img = (image[0], image[1]) if image else None
                return gemini_api(what, prompt + "\n\n반드시 JSON 하나로만 답해. 형식: " + json.dumps(schema, ensure_ascii=False),
                                  image=img, search=search), "gemini_api", notes
            if way == "rules":
                return rules_fn(), "rules", notes
        except Skip as e:
            notes.append(f"{way}: {e}")
    return rules_fn(), "rules", notes
