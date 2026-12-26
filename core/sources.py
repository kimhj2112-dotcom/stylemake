"""바깥 자료 — 날씨(Open-Meteo, 무료 · 키 없음) · 일정(iCal 주소 또는 Claude의 구글 캘린더 MCP) · 쇼핑 검색."""

import datetime as dt
import json
import os
import re
import urllib.parse
import urllib.request

UA = {"User-Agent": "stylemake/0.1"}

WMO = {0: "맑음", 1: "대체로 맑음", 2: "구름 조금", 3: "흐림", 45: "안개", 48: "안개", 51: "약한 이슬비", 53: "이슬비",
       55: "강한 이슬비", 61: "약한 비", 63: "비", 65: "강한 비", 66: "어는 비", 67: "어는 비", 71: "약한 눈", 73: "눈",
       75: "많은 눈", 77: "싸락눈", 80: "소나기", 81: "소나기", 82: "강한 소나기", 85: "눈 소나기", 86: "눈 소나기",
       95: "뇌우", 96: "뇌우(우박)", 99: "뇌우(우박)"}


def _get(url, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


# ---------- 날씨 ----------

def geocode(name):
    """도시 이름 → 좌표. 한국어 이름은 「부산」보다 「부산광역시」가 잘 잡혀서 몇 가지 붙여 보고 인구가 가장 많은 곳을 고른다."""
    name = name.strip()
    best = None
    for q in dict.fromkeys([name, name + "광역시", name + "특별시", name + "특별자치시", name + "시", name + "특별자치도"]):
        qs = urllib.parse.urlencode({"name": q, "count": 5, "language": "ko", "format": "json"})
        try:
            results = json.loads(_get(f"https://geocoding-api.open-meteo.com/v1/search?{qs}")).get("results") or []
        except Exception:  # noqa: BLE001
            continue
        for r in results:
            score = (r.get("population") or 0) + (1 if r.get("feature_code", "").startswith("PPL") else 0)
            if best is None or score > best[0]:
                best = (score, r)
    if not best:
        return None
    r = best[1]
    return {"city": name, "lat": r["latitude"], "lon": r["longitude"]}


def weather(lat, lon, day=None):
    q = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 3,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,apparent_temperature_min,"
                 "apparent_temperature_max,precipitation_probability_max,wind_speed_10m_max,uv_index_max",
    })
    d = json.loads(_get(f"https://api.open-meteo.com/v1/forecast?{q}"))["daily"]
    day = day or dt.date.today().isoformat()
    i = d["time"].index(day) if day in d["time"] else 0
    code = d["weather_code"][i]
    return {
        "date": d["time"][i], "code": code, "sky": WMO.get(code, "?"),
        "tmin": d["temperature_2m_min"][i], "tmax": d["temperature_2m_max"][i],
        "feels_min": d["apparent_temperature_min"][i], "feels_max": d["apparent_temperature_max"][i],
        "rain": d["precipitation_probability_max"][i] or 0, "wind": d["wind_speed_10m_max"][i],
        "uv": d["uv_index_max"][i],
    }


# ---------- 일정 (iCal) ----------

def _unfold(text):
    return re.sub(r"\r?\n[ \t]", "", text)


def _ics_date(value):
    v = value.split(":")[-1].strip()
    try:
        if len(v) == 8:
            return dt.date(int(v[:4]), int(v[4:6]), int(v[6:8])), None
        t = dt.datetime.strptime(v[:15], "%Y%m%dT%H%M%S")
        if v.endswith("Z"):
            t = t.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
        return t.date(), t.strftime("%H:%M")
    except ValueError:
        return None, None


def ics_events(url, day=None):
    """구글 캘린더 설정 → 「비공개 iCal 형식 주소」. 반복 일정(RRULE)은 매주 · 매일만 대충 본다."""
    if not url.startswith(("https://", "http://", "webcal://")):
        return []
    text = _unfold(_get(url.replace("webcal://", "https://", 1), timeout=30).decode("utf-8", "replace"))
    day = dt.date.fromisoformat(day) if day else dt.date.today()
    events = []
    for block in text.split("BEGIN:VEVENT")[1:]:
        block = block.split("END:VEVENT")[0]
        fields = {}
        for line in block.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                fields.setdefault(k.split(";")[0], (line, v))
        if "DTSTART" not in fields:
            continue
        start, time_ = _ics_date(fields["DTSTART"][0])
        if not start:
            continue
        hit = start == day
        rrule = fields.get("RRULE", ("", ""))[1]
        if not hit and rrule and start <= day:
            until = re.search(r"UNTIL=(\d{8})", rrule)
            if not until or day <= dt.date(int(until[1][:4]), int(until[1][4:6]), int(until[1][6:8])):
                if "FREQ=DAILY" in rrule:
                    hit = True
                elif "FREQ=WEEKLY" in rrule:
                    days = re.search(r"BYDAY=([A-Z,]+)", rrule)
                    names = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
                    hit = (names[day.weekday()] in days[1].split(",")) if days else start.weekday() == day.weekday()
        if hit:
            summary = fields.get("SUMMARY", ("", ""))[1].replace("\\,", ",").strip()
            loc = fields.get("LOCATION", ("", ""))[1].replace("\\,", ",").strip()
            events.append({"time": time_ or "종일", "title": summary or "(제목 없음)", "where": loc})
    return sorted(events, key=lambda e: e["time"])


EVENTS_SCHEMA = {"type": "object", "properties": {"events": {"type": "array", "items": {
    "type": "object", "properties": {"time": {"type": "string"}, "title": {"type": "string"},
                                     "where": {"type": "string"}}, "required": ["time", "title"]}}},
    "required": ["events"]}


def claude_events(day):
    """iCal 주소가 없을 때 — Claude의 구글 캘린더 MCP로 그날 일정을 읽는다 (읽기만)."""
    from core import ai
    prompt = (f"구글 캘린더 MCP로 {day} 하루(내 기본 캘린더, 한국 시간)의 일정을 읽어서 시간 · 제목 · 장소만 돌려줘. "
              "일정을 만들거나 고치거나 지우지 말고 읽기만 해. 일정이 없으면 빈 배열.")
    out = ai.claude(prompt, EVENTS_SCHEMA, tools=("mcp__claude_ai_Google_Calendar",))
    return out.get("events", [])


# ---------- 쇼핑 ----------

def shop_links(query):
    q = urllib.parse.quote(query)
    return {
        "쿠팡": f"https://www.coupang.com/np/search?q={q}",
        "네이버쇼핑": f"https://search.shopping.naver.com/search/all?query={q}",
    }


def naver_shop(query, n=5):
    """네이버 검색 API(무료, 하루 25,000회) — NAVER_CLIENT_ID · NAVER_CLIENT_SECRET 를 PC 환경변수에 넣었을 때만."""
    cid, sec = os.environ.get("NAVER_CLIENT_ID"), os.environ.get("NAVER_CLIENT_SECRET")
    if not (cid and sec):
        return None
    q = urllib.parse.urlencode({"query": query, "display": n, "sort": "sim"})
    req = urllib.request.Request(f"https://openapi.naver.com/v1/search/shop.json?{q}",
                                 headers={"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": sec, **UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        items = json.loads(r.read().decode("utf-8")).get("items", [])
    strip = lambda s: re.sub(r"<[^>]+>", "", s or "")  # noqa: E731
    return [{"title": strip(i.get("title")), "price": i.get("lprice"), "mall": i.get("mallName"),
             "url": i.get("link"), "image": i.get("image")} for i in items]
