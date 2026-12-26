"""AI 없이도 도는 추천 규칙 — 모든 AI 경로가 안 될 때의 안전망."""

import random

from core import store

FORMAL = ("면접", "회의", "미팅", "발표", "결혼식", "상견례", "출장", "세미나", "계약", "장례")
SPORT = ("운동", "헬스", "요가", "필라테스", "등산", "러닝", "수영", "골프", "클라이밍")
DATE = ("데이트", "소개팅", "기념일", "파티", "공연", "전시")


def temp_band(w):
    t = (w["feels_min"] + w["feels_max"]) / 2 if w else 15
    if t >= 27: return "한여름", t
    if t >= 23: return "여름", t
    if t >= 17: return "선선", t
    if t >= 12: return "간절기", t
    if t >= 5: return "쌀쌀", t
    return "한겨울", t


BAND_SEASON = {"한여름": "여름", "여름": "여름", "선선": "봄", "간절기": "가을", "쌀쌀": "가을", "한겨울": "겨울"}
BAND_TIPS = {
    "한여름": "반팔 · 린넨 · 반바지, 통풍 잘 되는 밝은 색",
    "여름": "반팔이나 얇은 셔츠, 실내 냉방 대비 얇은 걸칠 것",
    "선선": "긴팔 티 · 셔츠, 얇은 가디건이나 재킷",
    "간절기": "니트 · 맨투맨에 트렌치 · 재킷",
    "쌀쌀": "두꺼운 니트, 코트나 가벼운 패딩",
    "한겨울": "기모 · 히트텍 레이어드, 롱패딩이나 두꺼운 코트, 목도리",
}


def mood(events):
    titles = " ".join(e.get("title", "") for e in events)
    if any(w in titles for w in FORMAL): return "포멀"
    if any(w in titles for w in SPORT): return "스포티"
    if any(w in titles for w in DATE): return "러블리"
    return "캐주얼"


def pick(cat, season, style, used):
    pool = [i for i in store.items() if i.get("category") == cat and i["id"] not in used]
    def score(i):
        s = 0
        if season in i.get("season", []) or not i.get("season"): s += 2
        if style in i.get("style", []): s += 2
        return s + random.random()
    pool.sort(key=score, reverse=True)
    return pool[0] if pool else None


def outfit(weather, events):
    band, t = temp_band(weather)
    season, style = BAND_SEASON[band], mood(events)
    used, chosen = set(), []
    cats = ["상의", "하의", "신발"] + (["아우터"] if band in ("간절기", "쌀쌀", "한겨울") else [])
    dress = pick("원피스", season, style, used) if style in ("러블리", "포멀") else None
    if dress:
        cats = [c for c in cats if c not in ("상의", "하의")]
        chosen.append(dress); used.add(dress["id"])
    for c in cats:
        it = pick(c, season, style, used)
        if it:
            chosen.append(it); used.add(it["id"])
    tips = [BAND_TIPS[band]]
    if weather and weather["rain"] >= 50: tips.append(f"비 올 확률 {weather['rain']}% — 우산, 젖어도 되는 신발")
    if weather and weather["uv"] and weather["uv"] >= 6: tips.append("자외선 강함 — 선크림 · 모자 · 선글라스")
    if weather and weather["tmax"] - weather["tmin"] >= 10: tips.append("일교차가 커요 — 벗고 입기 쉬운 겹쳐 입기")
    missing = [c for c in cats if c not in {i["category"] for i in chosen}]
    if missing: tips.append("옷장에 없는 칸: " + ", ".join(missing) + " — 사진을 더 올리면 골라 드려요")
    return {
        "summary": f"{band}({t:.0f}℃ 체감) · {style} 느낌",
        "items": [{"id": i["id"], "why": f"{i.get('category')} · {i.get('color') or ''} {i.get('name') or ''}".strip()} for i in chosen],
        "extra": [],
        "tips": tips,
        "hair": "비 · 바람이 강하면 묶음 머리나 고정력 있는 스타일" if weather and (weather["rain"] >= 50 or weather["wind"] >= 30) else "평소 스타일 그대로",
    }


CAPSULE = [
    ("상의", "흰색", "기본 흰 티셔츠"), ("상의", "흰색", "옥스퍼드 셔츠"), ("상의", "회색", "라운드 니트"),
    ("하의", "네이비", "생지 데님"), ("하의", "베이지", "치노 팬츠"), ("하의", "검정", "슬랙스"),
    ("아우터", "베이지", "트렌치 코트"), ("아우터", "네이비", "블레이저"), ("아우터", "검정", "경량 패딩"),
    ("신발", "흰색", "가죽 스니커즈"), ("신발", "검정", "로퍼"), ("가방", "검정", "데일리 토트백"),
]


def missing():
    have = {(i.get("category"), i.get("color")) for i in store.items()}
    have_cat = {}
    for i in store.items():
        have_cat[i.get("category")] = have_cat.get(i.get("category"), 0) + 1
    recs = []
    for cat, color, name in CAPSULE:
        if (cat, color) not in have:
            recs.append({"kind": name, "category": cat, "color": color, "style": "미니멀 · 기본템",
                         "why": f"옷장에 {color} {cat}이(가) 없어요 — 여러 옷과 맞추기 쉬운 기본템", "search": f"{color} {name}"})
    return {"summary": f"등록한 옷 {len(store.items())}벌 기준, 기본 캡슐 옷장에서 빠진 것", "recs": recs[:8]}


HAIR = {
    "둥근형": ["옆을 눌러 세로 길이를 살린 레이어드 컷", "가르마 펌", "긴 기장의 S컬"],
    "긴형": ["앞머리로 이마를 덮는 시스루뱅", "볼륨 있는 단발 C컬", "옆 볼륨 펌"],
    "각진형": ["턱선을 감싸는 부드러운 웨이브", "사이드 뱅", "레이어드 허쉬컷"],
    "역삼각형": ["턱 아래로 볼륨이 오는 단발", "옆머리를 내린 레이어드", "가벼운 히피펌"],
    "계란형": ["대부분 어울림 — 레이어드 컷", "보브 컷", "긴 생머리 끝 C컬"],
}


def hair(profile):
    shape = profile.get("face_shape") or "계란형"
    styles = HAIR.get(shape, HAIR["계란형"])
    return {"summary": f"얼굴형 {shape} 기준 (프로필에서 바꿀 수 있어요)",
            "recs": [{"name": s, "why": f"{shape} 얼굴에 균형을 맞추기 좋아요", "care": "드라이 시 뿌리 볼륨, 끝은 안으로",
                      "search": s} for s in styles]}


PRODUCTS = {
    "스킨케어": ["저자극 수분 크림", "약산성 클렌저", "무기자차 선크림"],
    "메이크업": ["톤업 선크림", "쿠션 파운데이션", "MLBB 립 틴트"],
    "향수": ["시트러스 계열 오 드 뚜왈렛", "머스크 계열 바디미스트", "우디 계열 오 드 퍼퓸"],
    "헤어": ["헤어 에센스", "볼륨 스프레이", "두피 샴푸"],
}


def products(kind, profile, query=""):
    names = [query] if query else PRODUCTS.get(kind, PRODUCTS["스킨케어"])
    skin = profile.get("skin_type") or ""
    return {"summary": f"{kind} — 쇼핑몰 검색 링크 (AI 없이 고른 기본 품목)" + (f", 피부 {skin}" if skin else ""),
            "recs": [{"name": n, "why": "많이 쓰는 기본 품목", "price": "", "search": (skin + " " + n).strip()} for n in names]}
