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


SITE_KEYS = ["google", "trip", "airline", "agency"]


def serpapi_get(params):
    """SerpApi Google Flights 호출 1회 (무료 플랜 월 250회 차감)"""
    q = {"engine": "google_flights", "currency": "KRW", "hl": "ko", "api_key": SERPAPI_KEY}
    q.update(params)
    url = "https://serpapi.com/search.json?" + urllib.parse.urlencode(q)
    try:
        res = json.loads(urllib.request.urlopen(url, timeout=40).read().decode("utf-8"))
        info = {k: (len(v) if isinstance(v, list) else v) for k, v in res.items()
                if k in ("error", "best_flights", "other_flights", "booking_options")}
        print(f"  SerpApi {[k for k in params if k.endswith('token')] or 'search'} -> {info}")
        if res.get("booking_options"):
            print("  booking_options[0] =", json.dumps(res["booking_options"][0], ensure_ascii=False)[:600])
        for key in ("best_flights", "other_flights"):
            if res.get(key):
                f0 = res[key][0]
                print(f"  {key}[0] keys={list(f0.keys())} price={f0.get('price')}")
                break
        return res
    except urllib.error.HTTPError as e:
        print(f"SerpApi HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")
        raise


def cheapest(flights):
    flights = [f for f in flights if isinstance(f.get("price"), (int, float))]
    return min(flights, key=lambda f: f["price"]) if flights else None


def fill_sellers(out, options):
    """판매처 목록을 트립닷컴 / 항공사 직접 / 기타 여행사로 나눠 각 최저가 기록"""
    trip = [o for o in options if "trip.com" in o[0].lower() or "트립닷컴" in o[0]]
    airline = [o for o in options if o[2]]
    agency = [o for o in options if not o[2] and o not in trip]
    for key, group in (("trip", trip), ("airline", airline), ("agency", agency)):
        if group:
            name, price, _ = min(group, key=lambda o: o[1])
            out[key] = price
            out["names"][key] = name


def fetch_via_serpapi(fav):
    """구글 플라이트 최저가 + 그 항공편의 판매처별(트립닷컴·항공사·여행사) 실제 가격 조회.
    왕복은 호출 3회(출국편 → 귀국편 → 판매처), 편도는 2회."""
    is_round = fav.get("tripType", "round") == "round"
    params = {
        "departure_id": fav["origin"], "arrival_id": fav["dest"],
        "outbound_date": fav["depDate"], "type": "1" if is_round else "2",
    }
    if is_round:
        params["return_date"] = fav.get("retDate") or fav["depDate"]

    res = serpapi_get(params)
    flights = (res.get("best_flights") or []) + (res.get("other_flights") or [])
    first = cheapest(flights)
    chosen = None
    if not first and is_round:
        # 첫 화면에 가격이 없는 노선(예: 꾸이년)은 출국편을 골라 귀국편 화면에서 왕복 가격을 확인
        pick = next((f for f in flights if f.get("departure_token")), None)
        if pick:
            res2 = serpapi_get({**params, "departure_token": pick["departure_token"]})
            rets = (res2.get("best_flights") or []) + (res2.get("other_flights") or [])
            chosen = cheapest(rets)
            first = chosen
            if not first:
                # 귀국편에도 가격이 없으면 판매처 화면에서 가격 확인 (호출 3회째)
                rb = next((f for f in rets if f.get("booking_token")), None)
                if rb:
                    res3 = serpapi_get({**params, "booking_token": rb["booking_token"]})
                    priced = []
                    for opt in res3.get("booking_options") or []:
                        t = opt.get("together") or {}
                        if isinstance(t.get("price"), (int, float)) and t.get("book_with"):
                            priced.append((t["book_with"], int(t["price"]), bool(t.get("airline"))))
                    print(f"[{fav['id']}] 판매처 {len(priced)}곳: {priced[:8]}")
                    if priced:
                        out = {k: None for k in SITE_KEYS}
                        out["names"] = {}
                        out["google"] = min(p[1] for p in priced)
                        fill_sellers(out, priced)
                        return out
    if not first:
        print(f"[{fav['id']}] 구글 플라이트에 가격이 표시된 항공편 없음")
        return None

    out = {k: None for k in SITE_KEYS}
    out["names"] = {}
    out["google"] = int(first["price"])

    try:
        if chosen is None:
            chosen = first
            if is_round and first.get("departure_token"):
                res2 = serpapi_get({**params, "departure_token": first["departure_token"]})
                chosen = cheapest((res2.get("best_flights") or []) + (res2.get("other_flights") or [])) or first
        token = chosen.get("booking_token")
        if not token:
            print(f"[{fav['id']}] booking_token 없음 - 구글 최저가만 기록")
            return out

        res3 = serpapi_get({**params, "booking_token": token})
        options = []
        for opt in res3.get("booking_options") or []:
            t = opt.get("together")
            if t and t.get("book_with"):
                price = t.get("price")
                if not isinstance(price, (int, float)):
                    # 판매처가 하나뿐이면 구글이 판매처 가격을 따로 주지 않음 → 선택한 항공편 가격과 동일
                    price = chosen.get("price") if len(res3.get("booking_options") or []) == 1 else None
                if isinstance(price, (int, float)):
                    options.append((t["book_with"], int(price), bool(t.get("airline"))))
        print(f"[{fav['id']}] 판매처 {len(options)}곳: {options[:8]}")

        fill_sellers(out, options)
    except Exception as e:
        print(f"[{fav['id']}] 판매처 조회 오류(구글 최저가는 기록): {e}")
    return out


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
    vals = [int(v) for v in parsed.values() if isinstance(v, (int, float)) and v > 30000]
    out = {"google": min(vals), "trip": None, "airline": None, "agency": None, "names": {}}
    t = parsed.get("trip")
    if isinstance(t, (int, float)) and t > 30000:
        out["trip"] = int(t)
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
            print(f"[{fid}] 실시간 조회 실패 - 이번 회차는 기록하지 않음")
            old = data["favoritesData"].get(fid)
            if old:
                old["meta"] = fav
                old["history"] = [h for h in old.get("history", []) if h.get("v") == 2]
                if (old.get("latest") or {}).get("v") != 2:
                    old["latest"] = old["history"][-1] if old["history"] else None
            continue

        entry = {"time": time_label, "v": 2, "names": prices.get("names", {})}
        for k in SITE_KEYS:
            entry[k] = prices.get(k)

        bucket = data["favoritesData"].setdefault(fid, {"meta": fav, "latest": entry, "history": []})
        bucket["meta"] = fav
        bucket["latest"] = entry
        # 예전(추정치) 형식 기록은 버리고 실제 조회 기록만 유지
        bucket["history"] = [h for h in bucket.get("history", []) if h.get("v") == 2]
        bucket["history"].append(entry)
        bucket["history"] = bucket["history"][-60:]

        labels = {"google": "구글 플라이트", "trip": "트립닷컴", "airline": "항공사 직접", "agency": "여행사"}
        best_key = min((k for k in SITE_KEYS if entry.get(k)), key=lambda k: entry[k])
        best_name = entry["names"].get(best_key) or labels[best_key]
        data["logs"].insert(0, {
            "date": full_date_str,
            "route": f"⭐ {fav['label']} (성인1)",
            "site": f"[자동수집] {labels[best_key]}" + (f" · {best_name}" if best_name != labels[best_key] else ""),
            "price": entry[best_key] + bag_fee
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