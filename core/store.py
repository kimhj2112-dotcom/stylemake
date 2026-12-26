"""옷장 · 설정 · 날마다 나온 결과를 data/ 에 저장한다. data/ 는 PC에만 있다(GitHub에 올리지 않음)."""

import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("STYLEMAKE_DATA", ROOT / "data"))
PHOTOS = DATA / "photos"
PLANS = DATA / "plans"
WARDROBE = DATA / "wardrobe.json"
SETTINGS = DATA / "settings.json"
RESULTS = DATA / "results.json"

_lock = threading.Lock()

CATEGORIES = ["상의", "하의", "아우터", "원피스", "신발", "가방", "액세서리", "기타"]
SEASONS = ["봄", "여름", "가을", "겨울"]
STYLES = ["캐주얼", "포멀", "스트릿", "미니멀", "스포티", "러블리", "빈티지", "아웃도어"]

DEFAULT_SETTINGS = {
    "city": "서울",
    "lat": 37.5665,
    "lon": 126.9780,
    "notify_time": "07:00",
    "ics_url": "",              # 구글 캘린더 「비공개 iCal 주소」 — 있으면 이것으로 일정을 읽는다
    "calendar_via_claude": True,  # ics_url 이 없으면 Claude(구글 캘린더 MCP)로 읽는다
    "ai_order": ["claude", "gemini_api", "rules"],  # 웹(크롬 제미나이) → 무료 키 API → AI 없이
    "profile": {
        "gender": "", "age": "", "height": "", "body": "",
        "face_shape": "", "hair_length": "", "hair_type": "",
        "skin_type": "", "skin_tone": "", "likes": "", "dislikes": "",
    },
}

ID_RE = re.compile(r"^[a-f0-9]{12}$")


def _read(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


# ---------- 설정 ----------

def settings():
    s = _read(SETTINGS, {})
    out = {**DEFAULT_SETTINGS, **s}
    out["profile"] = {**DEFAULT_SETTINGS["profile"], **(s.get("profile") or {})}
    return out


def save_settings(new):
    with _lock:
        cur = settings()
        for k in DEFAULT_SETTINGS:
            if k in new:
                cur[k] = {**cur["profile"], **new[k]} if k == "profile" else new[k]
        _write(SETTINGS, cur)
        return cur


# ---------- 옷장 ----------

def items():
    return _read(WARDROBE, [])


def get_item(item_id):
    return next((i for i in items() if i["id"] == item_id), None)


def add_item(data, ext):
    item_id = uuid.uuid4().hex[:12]
    PHOTOS.mkdir(parents=True, exist_ok=True)
    (PHOTOS / f"{item_id}{ext}").write_bytes(data)
    item = {"id": item_id, "file": f"{item_id}{ext}", "name": "", "category": "", "color": "",
            "season": [], "style": [], "note": "", "tagged_by": "", "added": time.strftime("%Y-%m-%d %H:%M")}
    with _lock:
        all_items = items()
        all_items.append(item)
        _write(WARDROBE, all_items)
    return item


FIELDS = ("name", "category", "color", "season", "style", "note", "tagged_by")


def update_item(item_id, changes):
    with _lock:
        all_items = items()
        for it in all_items:
            if it["id"] == item_id:
                for k in FIELDS:
                    if k in changes:
                        v = changes[k]
                        it[k] = [str(x) for x in v] if k in ("season", "style") else str(v)[:200]
                _write(WARDROBE, all_items)
                return it
    return None


def delete_item(item_id):
    with _lock:
        all_items = items()
        keep = [i for i in all_items if i["id"] != item_id]
        if len(keep) == len(all_items):
            return False
        gone = next(i for i in all_items if i["id"] == item_id)
        _write(WARDROBE, keep)
    try:
        (PHOTOS / gone["file"]).unlink()
    except OSError:
        pass
    return True


def photo_path(item_id):
    if not ID_RE.match(item_id or ""):
        return None
    it = get_item(item_id)
    if not it:
        return None
    p = PHOTOS / it["file"]
    return p if p.is_file() else None


def wardrobe_text(limit=200):
    """AI에게 줄 옷장 목록 (사진 없이 글로)."""
    rows = []
    for it in items()[:limit]:
        bits = [it.get("category") or "?", it.get("color") or "", it.get("name") or ""]
        extra = ",".join(it.get("season", []) + it.get("style", []))
        rows.append(f"- [{it['id']}] {' '.join(b for b in bits if b)}" + (f" ({extra})" if extra else "")
                    + (f" — {it['note']}" if it.get("note") else ""))
    return "\n".join(rows) or "(아직 등록한 옷이 없음)"


# ---------- 결과 ----------

def save_plan(date, plan):
    _write(PLANS / f"{date}.json", plan)


def plan(date):
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date or ""):
        return None
    return _read(PLANS / f"{date}.json", None)


def save_result(kind, result):
    with _lock:
        r = _read(RESULTS, {})
        r[kind] = result
        _write(RESULTS, r)


def results():
    return _read(RESULTS, {})
