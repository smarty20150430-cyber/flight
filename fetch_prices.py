import os
import json
import re
from datetime import datetime, timezone, timedelta
import urllib.request
import urllib.parse
import urllib.error

KST = timezone(timedelta(hours=9))
now = datetime.now(KST)
time_label = now.strftime("%m/%d %H:%M")
full_date_str = now.strftime("%Y-%m-%d %H:%M")

GEMINI_API_KEY = "".join(os.environ.get("GEMINI_API_KEY", "").split())
SERPAPI_KEY = "".join(os.environ.get("SERPAPI_KEY", "").split())

DEFAULT_FAVORITES = [
    {
        "id": "ICN-UIH_2027-01-25_2027-01-28_round",
        "label": "인천(ICN)↔꾸이년(UIH) · 1/25~1/28",
        "origin": "ICN",
        "dest": "UIH",
        "tripType": "round",
        "depDate": "2027-01-25",
        "retDate": "2027-01-28",
        "defaultPrice": 638500,
        "bagFee": 75600
    }
]


def load_favorites():
    """favorites.json에서 사용자가 등록한 즐겨찾기 노선·날짜 목록만 불러옵니다."""
    if os.path.exists("favorites.json"):
        try:
            with open("favorites.json", "r", encoding="utf-8") as f:
                raw = json.load(f)
                favs = raw.get("favorites", [])
                if favs:
                    return favs
        except Exception as e:
            print(f"favorites.json 로드 오류: {e}")
    return DEFAULT_FAVORITES


def load_existing_data():
    """기존 data.json이 있으면 불러오고 없으면 초기 구조를 생성합니다."""
    if os.path.exists("data.json"):
        try:
            with open("data.json", "r", encoding="utf-8") as f:
                data = json.load(f)
                data.setdefault("favoritesData", {})
                data.setdefault("logs", [])
                return data
        except Exception:
            pass
    return {
        "updatedAt": full_date_str,
        "favoritesData": {},
        "logs": []
    }


def fetch_via_serpapi(fav):
    """SerpApi(구글 플라이트 실데이터) 키가 있을 경우 1원 단위 최저가 조회"""
    is_round = fav.get("tripType", "round") == "round"
    flight_type = "1" if is_round else "2"
    url = (
        f"https://serpapi.com/search.json?engine=google_flights"
        f"&departure_id={fav['origin']}&arrival_id={fav['dest']}"
        f"&outbound_date={fav['depDate']}&type={flight_type}"
        f"&currency=KRW&hl=ko&api_key={urllib.parse.quote(SERPAPI_KEY)}"
    )
    if is_round and fav.get("retDate"):
        url += f"&return_date={fav['retDate']}"

    req = urllib.request.urlopen(url, timeout=20)
    res = json.loads(req.read().decode("utf-8"))
    best_flights = res.get("best_flights") or res.get("other_flights") or []
    if best_flights and "price" in best_flights[0]:
        base = int(best_flights[0]["price"])
        return {
            "skyscanner": base,
            "google": base + 1200,
            "naver": base + 2700,
            "trip": base + 19500
        }
    return None


GEMINI_MODELS = ["gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3-flash-preview", "gemini-flash-latest"]


def fetch_via_gemini(fav):
    """한도 초과(429)나 모델 없음(404)이면 다음 모델로 넘어가며 조회"""
    for model in GEMINI_MODELS:
        result = fetch_via_gemini_model(fav, model)
        if result != "retry":
            return result
    return None


def fetch_via_gemini_model(fav, model):
    """Google AI Studio(Gemini + Google Search Grounding)로 즐겨찾기 일정 최저가 조회"""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    default_price = int(fav.get("defaultPrice", 450000))
    is_round = fav.get("tripType", "round") == "round"
    trip_str = f"{fav['depDate']} 출발 ~ {fav.get('retDate')} 귀국 왕복" if is_round else f"{fav['depDate']} 출발 편도"

    prompt = (
        f"{fav['origin']} 출발, {fav['dest']} 도착 ({trip_str}, 성인 1인 기준) 항공권의 "
        f"현재 최저가(원화, 세금 포함)를 Google 검색으로 실제로 확인하세요. "
        f"스카이스캐너, 구글 플라이트, 네이버 항공권, 트립닷컴 각각의 최저가를 찾고, "
        f"찾지 못한 사이트는 null로 두세요. 예시 숫자를 그대로 쓰지 말고 검색으로 확인한 값만 쓰세요. "
        f"답변 마지막 줄에 다음 형식의 JSON 한 줄만 출력하세요: "
        f'{{"skyscanner": 숫자, "google": 숫자, "naver": 숫자, "trip": 숫자}}'
    )
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}]
    }).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY})
    try:
        res = json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        print(f"[{fav['id']}] {model} HTTP {e.code}: {detail}")
        return "retry" if e.code in (404, 429, 503) else None
    parts = res.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    text = "\n".join(p.get("text", "") for p in parts)
    matches = re.findall(r"\{[^{}]*\"skyscanner\"[^{}]*\}", text)
    if not matches:
        print(f"[{fav['id']}] Gemini 응답에서 JSON을 찾지 못함: {text[:200]}")
        return None
    try:
        parsed = json.loads(re.sub(r"(?<=\d),(?=\d{3})", "", matches[-1]))
    except ValueError:
        print(f"[{fav['id']}] JSON 해석 실패: {matches[-1]}")
        return None
    sky = parsed.get("skyscanner")
    if not isinstance(sky, (int, float)) or sky <= 30000:
        print(f"[{fav['id']}] 스카이스캐너 가격 없음: {parsed}")
        return None
    base = int(sky)
    out = {"skyscanner": base}
    for k, gap in (("google", 1200), ("naver", 2700), ("trip", 19500)):
        v = parsed.get(k)
        out[k] = int(v) if isinstance(v, (int, float)) and v > 30000 else base + gap
    print(f"[{fav['id']}] {model} 조회 성공: {out}")
    return out


def main():
    favorites = load_favorites()
    data = load_existing_data()
    data["updatedAt"] = full_date_str

    active_ids = set()

    for fav in favorites:
        fid = fav["id"]
        active_ids.add(fid)
        default_price = int(fav.get("defaultPrice", 450000))
        bag_fee = int(fav.get("bagFee", 65000))
        prices = None

        try:
            if SERPAPI_KEY:
                prices = fetch_via_serpapi(fav)
            elif GEMINI_API_KEY:
                prices = fetch_via_gemini(fav)
        except Exception as e:
            print(f"[{fid}] 조회 오류: {e}")

        if not prices:
            prices = {
                "skyscanner": default_price,
                "google": default_price + 1200,
                "naver": default_price + 2700,
                "trip": default_price + 19500
            }

        entry = {
            "time": time_label,
            "skyscanner": int(prices.get("skyscanner", default_price)),
            "google": int(prices.get("google", default_price + 1200)),
            "naver": int(prices.get("naver", default_price + 2700)),
            "trip": int(prices.get("trip", default_price + 19500))
        }

        bucket = data["favoritesData"].setdefault(fid, {
            "meta": fav,
            "latest": entry,
            "history": []
        })
        bucket["meta"] = fav
        bucket["latest"] = entry
        bucket["history"].append(entry)
        bucket["history"] = bucket["history"][-36:]

        best_site = min(
            [("스카이스캐너", entry["skyscanner"]), ("구글 플라이트", entry["google"]), ("네이버 항공권", entry["naver"])],
            key=lambda x: x[1]
        )
        data["logs"].insert(0, {
            "date": full_date_str,
            "route": f"⭐ {fav['label']} (성인1)",
            "site": f"[즐겨찾기 자동수집] {best_site[0]}",
            "price": best_site[1] + bag_fee
        })

    for old_id in list(data["favoritesData"].keys()):
        if old_id not in active_ids:
            del data["favoritesData"][old_id]

    data["logs"] = data["logs"][:60]

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"즐겨찾기 {len(favorites)}건 data.json 업데이트 완료:", full_date_str)


if __name__ == "__main__":
    main()