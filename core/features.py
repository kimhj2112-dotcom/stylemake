"""기능 다섯 — 사진 태그 · 오늘의 스타일 · 없는 옷 추천 · 헤어 · 상품(쿠팡 · 네이버쇼핑)."""

import datetime as dt
import json

from core import ai, rules, sources, store

S = {"type": "string"}


def _profile_text(p):
    names = {"gender": "성별", "age": "나이대", "height": "키", "body": "체형", "face_shape": "얼굴형",
             "hair_length": "머리 길이", "hair_type": "모질", "skin_type": "피부 타입", "skin_tone": "피부 톤",
             "likes": "좋아하는 스타일", "dislikes": "피하는 것"}
    rows = [f"{names[k]}: {v}" for k, v in p.items() if v and k in names]
    return "\n".join(rows) or "(프로필 비어 있음)"


def _order():
    return store.settings().get("ai_order") or ["claude", "gemini_api", "rules"]


# ---------- 1. 사진 태그 ----------

TAG_SCHEMA = {"type": "object", "properties": {
    "name": S, "category": {"type": "string", "enum": store.CATEGORIES}, "color": S,
    "season": {"type": "array", "items": {"type": "string", "enum": store.SEASONS}},
    "style": {"type": "array", "items": {"type": "string", "enum": store.STYLES}}, "note": S},
    "required": ["name", "category", "color", "season", "style"]}

MIME = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif"}


def tag_item(item_id):
    it = store.get_item(item_id)
    path = store.photo_path(item_id)
    if not (it and path):
        raise ValueError("옷을 찾지 못했어요.")
    prompt = ("이 옷 사진을 보고 옷장 정리용 태그를 한국어로 달아 줘. name은 짧은 이름(예: 오버핏 데님 셔츠), "
              f"category는 {store.CATEGORIES} 중 하나, color는 주된 색 한 단어, season · style은 주어진 값 중에서, "
              "note는 소재나 특징 한 줄.")
    out, via, notes = ai.run(_order(), what="옷 사진 태그", prompt=prompt, schema=TAG_SCHEMA,
                             rules_fn=lambda: {}, image=(path.read_bytes(), MIME.get(path.suffix, "image/jpeg"), path.suffix))
    if out:
        out = {k: v for k, v in out.items() if k in store.FIELDS}
        out["tagged_by"] = via
        it = store.update_item(item_id, out)
    return {"item": it, "via": via, "notes": notes}


# ---------- 2. 오늘의 스타일 (일정 + 날씨) ----------

PLAN_SCHEMA = {"type": "object", "properties": {
    "summary": S,
    "items": {"type": "array", "items": {"type": "object", "properties": {"id": S, "why": S}, "required": ["id", "why"]}},
    "extra": {"type": "array", "items": S},
    "tips": {"type": "array", "items": S}, "hair": S},
    "required": ["summary", "items", "tips", "hair"]}


def day_events(day, notes):
    s = store.settings()
    if s.get("ics_url"):
        try:
            return sources.ics_events(s["ics_url"], day), "iCal"
        except Exception as e:  # noqa: BLE001
            notes.append(f"iCal 읽기 실패: {e}")
    if s.get("calendar_via_claude") and ai.claude_available():
        try:
            return sources.claude_events(day), "구글 캘린더 MCP"
        except Exception as e:  # noqa: BLE001
            notes.append(f"캘린더 MCP 실패: {e}")
    return [], "없음"


def daily_plan(day=None):
    day = day or dt.date.today().isoformat()
    s = store.settings()
    notes = []
    try:
        w = sources.weather(s["lat"], s["lon"], day)
    except Exception as e:  # noqa: BLE001
        w = None
        notes.append(f"날씨 못 읽음: {e}")
    events, cal_via = day_events(day, notes)
    prompt = (
        f"{day} 하루 코디를 짜 줘. 반드시 아래 '내 옷장'에 있는 옷의 id로 items를 골라(상의 · 하의 · 신발, 추우면 아우터). "
        "옷장에 없는 칸이 있으면 extra에 '이런 옷이 있으면 좋다'를 적어. tips는 날씨 · 일정에 맞춘 짧은 조언, "
        "hair는 오늘 어울리는 헤어 한 줄.\n\n"
        f"위치: {s['city']}\n날씨: {json.dumps(w, ensure_ascii=False) if w else '모름'}\n"
        f"일정: {json.dumps(events, ensure_ascii=False) if events else '없음'}\n\n"
        f"내 프로필:\n{_profile_text(s['profile'])}\n\n내 옷장:\n{store.wardrobe_text()}")
    out, via, more = ai.run(_order(), what="오늘의 코디", prompt=prompt, schema=PLAN_SCHEMA,
                            rules_fn=lambda: rules.outfit(w, events))
    notes += more
    known = {i["id"] for i in store.items()}
    out["items"] = [x for x in out.get("items", []) if x.get("id") in known]
    plan = {**out, "date": day, "weather": w, "events": events, "calendar_via": cal_via, "via": via,
            "notes": notes, "made": dt.datetime.now().strftime("%Y-%m-%d %H:%M")}
    store.save_plan(day, plan)
    return plan


# ---------- 3. 없는 옷 추천 ----------

REC_SCHEMA = {"type": "object", "properties": {"summary": S, "recs": {"type": "array", "items": {
    "type": "object", "properties": {"kind": S, "category": S, "color": S, "style": S, "why": S, "search": S},
    "required": ["kind", "color", "style", "why", "search"]}}}, "required": ["summary", "recs"]}


def missing_items(wish=""):
    s = store.settings()
    prompt = ("내 옷장을 보고, 내게 없는 옷 중 사면 좋을 옷 5~8가지를 추천해 줘. 요즘 유행(웹 검색)과 내 프로필을 반영하고, "
              "각각 옷 종류(kind) · 색(color) · 스타일(style) · 이유(why) · 쇼핑몰 검색어(search)를 적어. "
              "가지고 있는 옷과 겹치지 않게.\n\n"
              + (f"내가 원하는 것: {wish}\n\n" if wish else "")
              + f"내 프로필:\n{_profile_text(s['profile'])}\n\n내 옷장:\n{store.wardrobe_text()}")
    out, via, notes = ai.run(_order(), what="없는 옷 추천", prompt=prompt, schema=REC_SCHEMA,
                             rules_fn=rules.missing, search=True)
    for r in out.get("recs", []):
        r["links"] = sources.shop_links(r.get("search") or r.get("kind", ""))
    res = {**out, "via": via, "notes": notes, "made": dt.datetime.now().strftime("%Y-%m-%d %H:%M")}
    store.save_result("missing", res)
    return res


# ---------- 4. 헤어 ----------

HAIR_SCHEMA = {"type": "object", "properties": {"summary": S, "recs": {"type": "array", "items": {
    "type": "object", "properties": {"name": S, "why": S, "care": S, "search": S},
    "required": ["name", "why", "care", "search"]}}}, "required": ["summary", "recs"]}


def hair(wish=""):
    s = store.settings()
    prompt = ("내 얼굴형 · 머리 길이 · 모질 · 스타일 취향을 보고 어울리는 헤어스타일 3~5개를 추천해 줘(요즘 유행은 웹 검색). "
              "name(스타일 이름), why(어울리는 이유), care(손질법 한 줄), search(미용실에서 보여줄 사진 검색어).\n\n"
              + (f"원하는 것: {wish}\n\n" if wish else "") + f"내 프로필:\n{_profile_text(s['profile'])}")
    out, via, notes = ai.run(_order(), what="헤어 추천", prompt=prompt, schema=HAIR_SCHEMA,
                             rules_fn=lambda: rules.hair(s["profile"]), search=True)
    for r in out.get("recs", []):
        from urllib.parse import quote
        r["links"] = {"이미지 검색": "https://search.naver.com/search.naver?where=image&query=" + quote(r.get("search") or r["name"])}
    res = {**out, "via": via, "notes": notes, "made": dt.datetime.now().strftime("%Y-%m-%d %H:%M")}
    store.save_result("hair", res)
    return res


# ---------- 5. 화장품 · 향수 등 상품 ----------

PROD_SCHEMA = {"type": "object", "properties": {"summary": S, "recs": {"type": "array", "items": {
    "type": "object", "properties": {"name": S, "why": S, "price": S, "url": S, "search": S},
    "required": ["name", "why", "search"]}}}, "required": ["summary", "recs"]}


def products(kind="스킨케어", query=""):
    s = store.settings()
    p = s["profile"]
    want = query or kind
    # (1) 네이버 검색 API 키가 있으면 실제 상품 목록을 먼저 가져온다 (무료 API)
    listing, notes = None, []
    try:
        listing = sources.naver_shop(f"{p.get('skin_type', '')} {want}".strip(), n=10)
    except Exception as e:  # noqa: BLE001
        notes.append(f"네이버 API 실패: {e}")
    base = (f"{kind} 상품을 추천해 줘{f' (찾는 것: {query})' if query else ''}. 내 프로필에 맞춰 3~6개, "
            "각각 상품 이름(name) · 이유(why) · 대략 가격(price) · 상품 주소(url, 확실할 때만) · 검색어(search).\n\n"
            f"내 프로필:\n{_profile_text(p)}")
    if listing:
        base += "\n\n네이버쇼핑 검색 결과(이 중에서 골라도 됨):\n" + json.dumps(listing, ensure_ascii=False)
    claude_prompt = (
        "크롬(Claude in Chrome)의 새 탭에서 쿠팡(https://www.coupang.com)과 네이버쇼핑(https://search.shopping.naver.com)에서 "
        f"'{want}'를 검색해 실제로 파는 상품을 보고 골라 줘. 평점 · 리뷰 수 · 가격을 보고, 상품 주소(url)는 실제 페이지 주소로. "
        "탭은 끝나면 닫아.\n\n" + base)
    out, via, more = ai.run(_order(), what="상품 추천", prompt=base, schema=PROD_SCHEMA, claude_prompt=claude_prompt,
                            rules_fn=lambda: rules.products(kind, p, query), search=True)
    notes += more
    for r in out.get("recs", []):
        r["links"] = sources.shop_links(r.get("search") or r.get("name", ""))
    res = {**out, "kind": kind, "query": query, "listing": listing or [], "via": via, "notes": notes,
           "made": dt.datetime.now().strftime("%Y-%m-%d %H:%M")}
    store.save_result("products", res)
    return res
