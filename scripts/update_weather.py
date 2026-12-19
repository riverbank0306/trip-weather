#!/usr/bin/env python3
"""
2026/12/24 - 12/28 環島天氣自動更新腳本
優先順序：
  1. 中央氣象署（CWA）官方預報（3天逐3小時 / 1週鄉鎮預報）→ 覆蓋為主並明確備註
  2. Google 天氣（Google Maps Platform Weather API：forecast/hours:lookup、forecast/days:lookup）→ CWA 尚未涵蓋時為主，或作為交叉比對備註
  3. 離線基準備份（若兩組 API Key 皆未設定或均呼叫失敗時保留原有基準資料）
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

TZ_TW = dt.timezone(dt.timedelta(hours=8))
DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "weather.json"

CWA_BASE = "https://opendata.cwa.gov.tw/api/v1/rest/datastore"
GOOGLE_DAYS_URL = "https://weather.googleapis.com/v1/forecast/days:lookup"
GOOGLE_HOURS_URL = "https://weather.googleapis.com/v1/forecast/hours:lookup"

# 縣市對應之 CWA 鄉鎮預報資料集代碼（官方 Open Data）
COUNTY_DATASETS = {
    "宜蘭縣": {"3d": "F-D0047-001", "7d": "F-D0047-003"},
    "南投縣": {"3d": "F-D0047-021", "7d": "F-D0047-023"},
    "嘉義縣": {"3d": "F-D0047-029", "7d": "F-D0047-031"},
    "屏東縣": {"3d": "F-D0047-033", "7d": "F-D0047-035"},
    "臺東縣": {"3d": "F-D0047-037", "7d": "F-D0047-039"},
    "花蓮縣": {"3d": "F-D0047-041", "7d": "F-D0047-043"},
    "臺北市": {"3d": "F-D0047-061", "7d": "F-D0047-063"},
    "高雄市": {"3d": "F-D0047-065", "7d": "F-D0047-067"},
    "新北市": {"3d": "F-D0047-069", "7d": "F-D0047-071"},
    "臺中市": {"3d": "F-D0047-073", "7d": "F-D0047-075"},
}

# 已停用先前實測回傳 HTTP 404 之登山資料集代碼，避免重複報錯並保留高海拔警示防線
CWA_MOUNTAIN_DATASETS: dict[str, str] = {}

ITINERARY = [
    {
        "date": "2026-12-24",
        "label": "12/24 (四)",
        "summary": "北東迎風微雨，中段過山轉晴",
        "stops": [
            {
                "id": "d1_luzhou_xizhi",
                "time": "05:00",
                "name": "蘆洲、汐止",
                "elevation": "平地／近山",
                "county": "新北市",
                "townships": ["汐止區", "蘆洲區"],
                "lat": 25.0671,
                "lon": 121.6615,
                "high_altitude": False,
                "terrain_note": "汐止偏東北迎風面，清晨降雨機率高於蘆洲",
            },
            {
                "id": "d1_nangang",
                "time": "05:30",
                "name": "南港",
                "elevation": "近山迎風",
                "county": "臺北市",
                "townships": ["南港區"],
                "lat": 25.0547,
                "lon": 121.6070,
                "high_altitude": False,
                "terrain_note": "鄰近南港山系，清晨偏涼濕度較高",
            },
            {
                "id": "d1_pinglin",
                "time": "06:30",
                "name": "坪林",
                "elevation": "山區",
                "county": "新北市",
                "townships": ["坪林區"],
                "lat": 24.9373,
                "lon": 121.7115,
                "high_altitude": False,
                "fog_prone": True,
                "terrain_note": "北宜山區迎風地形，實溫低於平地、高濕易起霧",
            },
            {
                "id": "d1_yilan",
                "time": "07:30",
                "name": "宜蘭",
                "elevation": "平地",
                "county": "宜蘭縣",
                "townships": ["宜蘭市"],
                "lat": 24.7570,
                "lon": 121.7530,
                "high_altitude": False,
                "terrain_note": "東北季風迎風面，留意局部短暫雨",
            },
            {
                "id": "d1_nanshan",
                "time": "10:00",
                "name": "南山",
                "elevation": "1,200m",
                "county": "宜蘭縣",
                "townships": ["大同鄉"],
                "lat": 24.4426,
                "lon": 121.3802,
                "high_altitude": True,
                "fog_prone": True,
                "terrain_note": "中海拔迎風山谷易起霧與低溫，鄉鎮平地網格不可直接套用",
            },
            {
                "id": "d1_lishan",
                "time": "12:00",
                "name": "梨山",
                "elevation": "1,950m",
                "county": "臺中市",
                "townships": ["和平區"],
                "lat": 24.2547,
                "lon": 121.2494,
                "high_altitude": True,
                "terrain_note": "高海拔山區，實溫低於和平區整體網格平均",
            },
            {
                "id": "d1_wuling",
                "time": "13:30",
                "name": "武嶺",
                "elevation": "3,275m",
                "county": "南投縣",
                "townships": ["仁愛鄉"],
                "mountain_keywords": ["武嶺", "合歡山主峰", "合歡山"],
                "lat": 24.1370,
                "lon": 121.2757,
                "high_altitude": True,
                "fog_prone": True,
                "terrain_note": "高山午後易起霧與強陣風；鄉鎮與 Google 網格均有偏高誤差，務必於出發前覆核合歡山實況",
            },
            {
                "id": "d1_puli",
                "time": "16:00",
                "name": "埔里",
                "elevation": "450m",
                "county": "南投縣",
                "townships": ["埔里鎮"],
                "lat": 23.9663,
                "lon": 120.9675,
                "high_altitude": False,
                "terrain_note": "背風盆地天氣相對穩定，但日夜溫差顯著",
            },
            {
                "id": "d1_shuili",
                "time": "19:00",
                "name": "水里",
                "elevation": "河谷",
                "county": "南投縣",
                "townships": ["水里鄉"],
                "lat": 23.8126,
                "lon": 120.8551,
                "high_altitude": False,
                "terrain_note": "入夜後輻射冷卻降溫快",
            },
        ],
    },
    {
        "date": "2026-12-25",
        "label": "12/25 (五)",
        "summary": "中南晴暖，入夜冷空氣南下",
        "stops": [
            {
                "id": "d2_shuili",
                "time": "06:00",
                "name": "水里",
                "elevation": "河谷",
                "county": "南投縣",
                "townships": ["水里鄉"],
                "lat": 23.8126,
                "lon": 120.8551,
                "high_altitude": False,
                "fog_prone": True,
                "terrain_note": "清晨接近當日低溫，留意河谷晨霧",
            },
            {
                "id": "d2_tataka",
                "time": "08:00",
                "name": "塔塔加",
                "elevation": "2,610m",
                "county": "南投縣",
                "townships": ["信義鄉"],
                "mountain_keywords": ["塔塔加", "鹿林山", "麟趾山", "玉山前峰"],
                "lat": 23.4875,
                "lon": 120.8886,
                "high_altitude": True,
                "terrain_note": "高海拔鞍部，上午 08:00 實溫明顯低於鄉鎮平均網格",
            },
            {
                "id": "d2_alishan",
                "time": "09:00",
                "name": "阿里山",
                "elevation": "2,200m",
                "county": "嘉義縣",
                "townships": ["阿里山鄉"],
                "mountain_keywords": ["阿里山", "祝山", "大塔山"],
                "lat": 23.5103,
                "lon": 120.8038,
                "high_altitude": True,
                "terrain_note": "遊樂區實溫通常低於阿里山鄉平均網格",
            },
            {
                "id": "d2_namaxia",
                "time": "11:00",
                "name": "那瑪夏",
                "elevation": "500–800m",
                "county": "高雄市",
                "townships": ["那瑪夏區"],
                "lat": 23.2683,
                "lon": 120.7192,
                "high_altitude": False,
                "terrain_note": "山區河谷背風側，白天相對穩定",
            },
            {
                "id": "d2_jiaxian",
                "time": "16:00",
                "name": "甲仙",
                "elevation": "淺山河谷",
                "county": "高雄市",
                "townships": ["甲仙區"],
                "lat": 23.0811,
                "lon": 120.5886,
                "high_altitude": False,
                "terrain_note": "16:00 後山谷轉涼速度加快",
            },
            {
                "id": "d2_fangliao",
                "time": "20:00",
                "name": "枋寮",
                "elevation": "沿海",
                "county": "屏東縣",
                "townships": ["枋寮鄉"],
                "lat": 22.3652,
                "lon": 120.5944,
                "high_altitude": False,
                "terrain_note": "冷空氣南下過程，沿海風勢可能略增",
            },
        ],
    },
    {
        "date": "2026-12-26",
        "label": "12/26 (六)",
        "summary": "冷空氣南下，東岸風強降溫",
        "stops": [
            {
                "id": "d3_fangliao",
                "time": "08:00",
                "name": "枋寮",
                "elevation": "沿海",
                "county": "屏東縣",
                "townships": ["枋寮鄉"],
                "lat": 22.3652,
                "lon": 120.5944,
                "high_altitude": False,
                "terrain_note": "降溫有感，上午西岸相對較乾",
            },
            {
                "id": "d3_xuhai",
                "time": "12:00",
                "name": "旭海",
                "elevation": "東岸迎風",
                "county": "屏東縣",
                "townships": ["牡丹鄉"],
                "lat": 22.1965,
                "lon": 120.8878,
                "high_altitude": False,
                "wind_prone": True,
                "terrain_note": "面太平洋受落山風與東北季風直接吹拂，風勢與局部雨機率較高",
            },
            {
                "id": "d3_jinlun",
                "time": "14:00",
                "name": "金崙",
                "elevation": "東岸沿海",
                "county": "臺東縣",
                "townships": ["太麻里鄉"],
                "lat": 22.5326,
                "lon": 120.9631,
                "high_altitude": False,
                "wind_prone": True,
                "terrain_note": "東岸沿海東北風增強，留意側風",
            },
            {
                "id": "d3_taitung",
                "time": "18:00",
                "name": "臺東",
                "elevation": "市區平地",
                "county": "臺東縣",
                "townships": ["臺東市"],
                "lat": 22.7583,
                "lon": 121.1444,
                "high_altitude": False,
                "terrain_note": "入夜後東北風強、體感轉涼",
            },
        ],
    },
    {
        "date": "2026-12-27",
        "label": "12/27 (日)",
        "summary": "冷空氣影響，花東縱谷陰涼",
        "stops": [
            {
                "id": "d4_taitung",
                "time": "08:00",
                "name": "臺東",
                "elevation": "市區平地",
                "county": "臺東縣",
                "townships": ["臺東市"],
                "lat": 22.7583,
                "lon": 121.1444,
                "high_altitude": False,
                "wind_prone": True,
                "terrain_note": "清晨偏涼，留意北風與陣風",
            },
            {
                "id": "d4_yuli",
                "time": "12:00",
                "name": "玉里",
                "elevation": "花東縱谷",
                "county": "花蓮縣",
                "townships": ["玉里鎮"],
                "lat": 23.3365,
                "lon": 121.3164,
                "high_altitude": False,
                "terrain_note": "縱谷受海岸山脈阻隔風較弱，但雲多偏涼",
            },
            {
                "id": "d4_fenglin",
                "time": "15:00",
                "name": "鳳林",
                "elevation": "花東縱谷",
                "county": "花蓮縣",
                "townships": ["鳳林鎮"],
                "lat": 23.7445,
                "lon": 121.4488,
                "high_altitude": False,
                "terrain_note": "往花蓮北段移動，水氣與涼意漸增",
            },
            {
                "id": "d4_hualien",
                "time": "18:00",
                "name": "花蓮",
                "elevation": "北段沿海",
                "county": "花蓮縣",
                "townships": ["花蓮市"],
                "lat": 23.9872,
                "lon": 121.6015,
                "high_altitude": False,
                "terrain_note": "傍晚後明顯轉冷，留意局部短暫雨",
            },
        ],
    },
    {
        "date": "2026-12-28",
        "label": "12/28 (一)",
        "summary": "北東涼冷，坪林夜騎重點防寒",
        "stops": [
            {
                "id": "d5_hualien",
                "time": "08:00",
                "name": "花蓮",
                "elevation": "北段沿海",
                "county": "花蓮縣",
                "townships": ["花蓮市"],
                "lat": 23.9872,
                "lon": 121.6015,
                "high_altitude": False,
                "terrain_note": "清晨偏冷，出發留意沿海濕度",
            },
            {
                "id": "d5_xiulin",
                "time": "12:00",
                "name": "秀林鄉 (蘇花沿海)",
                "elevation": "蘇花廊道",
                "county": "花蓮縣",
                "townships": ["秀林鄉"],
                "lat": 24.3036,
                "lon": 121.7495,
                "high_altitude": False,
                "wind_prone": True,
                "terrain_note": "定位於台 9 線和平沿海段（排除秀林山區低溫網格）；迎風面留意陣風與降雨",
            },
            {
                "id": "d5_yilan",
                "time": "15:00",
                "name": "宜蘭",
                "elevation": "平地",
                "county": "宜蘭縣",
                "townships": ["宜蘭市"],
                "lat": 24.7570,
                "lon": 121.7530,
                "high_altitude": False,
                "terrain_note": "東北季風迎風面，午後涼冷且降雨機率高",
            },
            {
                "id": "d5_pinglin",
                "time": "18:00",
                "name": "坪林",
                "elevation": "山區",
                "county": "新北市",
                "townships": ["坪林區"],
                "lat": 24.9373,
                "lon": 121.7115,
                "high_altitude": False,
                "fog_prone": True,
                "terrain_note": "晚間低溫高濕易起濃霧，屬北返防寒與視線重點路段",
            },
            {
                "id": "d5_taipei_return",
                "time": "20:00",
                "name": "南港、汐止、蘆洲",
                "elevation": "平地／近山",
                "county": "臺北市",
                "townships": ["南港區"],
                "lat": 25.0547,
                "lon": 121.6070,
                "high_altitude": False,
                "terrain_note": "入夜偏冷，迎風側南港與汐止降雨機率高於蘆洲",
            },
        ],
    },
]


def http_get_json(url: str, timeout: int = 25) -> tuple[dict[str, Any] | None, str | None]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "TaiwanMotoWeatherBot/1.0 (+https://pages.github.com)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw), None
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="ignore")[:180]
        except Exception:
            pass
        return None, f"HTTP {exc.code}: {body}"
    except Exception as exc:
        return None, str(exc)


def parse_iso(ts: str) -> dt.datetime | None:
    if not ts:
        return None
    try:
        ts_clean = ts.replace("Z", "+00:00").replace(" ", "T")
        parsed = dt.datetime.fromisoformat(ts_clean)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=TZ_TW)
        return parsed.astimezone(TZ_TW)
    except ValueError:
        return None


def extract_cwa_value(ev_list: Any, preferred_keys: tuple[str, ...]) -> str | None:
    if not ev_list:
        return None
    if isinstance(ev_list, dict):
        ev_list = [ev_list]
    if not isinstance(ev_list, list):
        return None
    for item in ev_list:
        if not isinstance(item, dict):
            continue
        for key in preferred_keys:
            val = item.get(key)
            if val not in (None, "", "-"):
                return str(val).strip()
        if item.get("value") not in (None, "", "-"):
            return str(item["value"]).strip()
    for item in ev_list:
        if isinstance(item, dict):
            for k, v in item.items():
                if "Code" not in k and "measures" not in k and v not in (None, "", "-"):
                    return str(v).strip()
    return None


def normalize_cwa_locations(payload: dict[str, Any]) -> list[dict[str, Any]]:
    records = payload.get("records") or {}
    loc_groups = records.get("Locations") or records.get("locations") or []
    result: list[dict[str, Any]] = []
    for group in loc_groups:
        locs = group.get("Location") or group.get("location") or []
        result.extend(locs)
    return result


def parse_cwa_location_record(
    loc_obj: dict[str, Any], target_dt: dt.datetime, granularity: str
) -> dict[str, Any] | None:
    """從單一 CWA Location 物件抽取最接近 target_dt 的預報數值。"""
    elements = loc_obj.get("WeatherElement") or loc_obj.get("weatherElement") or []
    if not elements:
        return None

    target_date = target_dt.date()
    parsed: dict[str, Any] = {
        "temp": None,
        "min_temp": None,
        "max_temp": None,
        "pop": None,
        "rh": None,
        "wind_ms": None,
        "wx": None,
        "matched_window": None,
    }

    def find_best_slot(time_list: list[dict[str, Any]]) -> dict[str, Any] | None:
        best_slot = None
        best_diff = None
        for t in time_list:
            start_s = t.get("StartTime") or t.get("startTime")
            end_s = t.get("EndTime") or t.get("endTime")
            data_s = t.get("DataTime") or t.get("dataTime")

            if start_s and end_s:
                s_dt = parse_iso(start_s)
                e_dt = parse_iso(end_s)
                if not s_dt or not e_dt:
                    continue
                if s_dt <= target_dt < e_dt:
                    return t
                if s_dt.date() == target_date or e_dt.date() == target_date:
                    mid = s_dt + (e_dt - s_dt) / 2
                    diff = abs((mid - target_dt).total_seconds())
                    if diff <= 12 * 3600 and (best_diff is None or diff < best_diff):
                        best_diff = diff
                        best_slot = t
            elif data_s:
                d_dt = parse_iso(data_s)
                if not d_dt:
                    continue
                diff = abs((d_dt - target_dt).total_seconds())
                max_gap = 3 * 3600 if granularity == "3d" else 12 * 3600
                if diff <= max_gap and (best_diff is None or diff < best_diff):
                    best_diff = diff
                    best_slot = t
        return best_slot

    for elem in elements:
        ename = elem.get("ElementName") or elem.get("elementName") or ""
        times = elem.get("Time") or elem.get("time") or []
        slot = find_best_slot(times)
        if not slot:
            continue
        ev = slot.get("ElementValue") or slot.get("elementValue")

        if ename in ("溫度", "T", "平均溫度"):
            val = extract_cwa_value(ev, ("Temperature", "value"))
            if val is not None:
                parsed["temp"] = _to_float(val)
        elif ename in ("最高溫度", "MaxT"):
            val = extract_cwa_value(ev, ("MaxTemperature", "Temperature", "value"))
            if val is not None:
                parsed["max_temp"] = _to_float(val)
        elif ename in ("最低溫度", "MinT"):
            val = extract_cwa_value(ev, ("MinTemperature", "Temperature", "value"))
            if val is not None:
                parsed["min_temp"] = _to_float(val)
        elif "降雨機率" in ename or ename in ("PoP", "PoP6h", "PoP12h"):
            val = extract_cwa_value(ev, ("ProbabilityOfPrecipitation", "value"))
            if val is not None:
                parsed["pop"] = _to_int(val)
        elif ename in ("相對濕度", "RH", "平均相對濕度"):
            val = extract_cwa_value(ev, ("RelativeHumidity", "value"))
            if val is not None:
                parsed["rh"] = _to_int(val)
        elif ename in ("風速", "WS", "最大風速"):
            val = extract_cwa_value(ev, ("WindSpeed", "value"))
            if val is not None:
                parsed["wind_ms"] = _to_float(val)
        elif ename in ("天氣現象", "Wx"):
            val = extract_cwa_value(ev, ("Weather", "value"))
            if val:
                parsed["wx"] = val

        if not parsed["matched_window"]:
            st = slot.get("StartTime") or slot.get("startTime") or slot.get("DataTime") or slot.get("dataTime")
            en = slot.get("EndTime") or slot.get("endTime")
            if st and en:
                s_dt, e_dt = parse_iso(st), parse_iso(en)
                if s_dt and e_dt:
                    parsed["matched_window"] = f"{s_dt.strftime('%m/%d %H:%M')}–{e_dt.strftime('%H:%M')}"
            elif st:
                s_dt = parse_iso(st)
                if s_dt:
                    parsed["matched_window"] = s_dt.strftime("%m/%d %H:%M")

    if parsed["temp"] is None and parsed["min_temp"] is None and parsed["max_temp"] is None:
        return None
    return parsed


def _to_float(v: Any) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _to_int(v: Any) -> int | None:
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None


def fetch_cwa_all(api_key: str) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    """抓取所有需要的 CWA 縣市鄉鎮（及已啟用的登山）預報資料集。"""
    cache: dict[str, list[dict[str, Any]]] = {}
    errors: list[str] = []

    needed_ids: list[str] = []
    for ds in COUNTY_DATASETS.values():
        needed_ids.extend([ds["3d"], ds["7d"]])
    for ds_id in CWA_MOUNTAIN_DATASETS.values():
        if ds_id:
            needed_ids.append(ds_id)

    for ds_id in needed_ids:
        url = f"{CWA_BASE}/{ds_id}?Authorization={urllib.parse.quote(api_key)}&format=JSON"
        data, err = http_get_json(url)
        if err or not data:
            errors.append(f"{ds_id}: {err}")
            continue
        cache[ds_id] = normalize_cwa_locations(data)

    return cache, errors


def lookup_cwa_for_stop(
    cwa_cache: dict[str, list[dict[str, Any]]],
    stop: dict[str, Any],
    target_dt: dt.datetime,
) -> dict[str, Any] | None:
    """
    查詢單一站點的 CWA 資料：
    1. 若有已啟用的登山預報資料集與關鍵字，優先查詢登山點位
    2. 否則查詢 縣市鄉鎮三天3小時 → 縣市鄉鎮一週預報
    """
    m_keywords = stop.get("mountain_keywords") or []
    if m_keywords and CWA_MOUNTAIN_DATASETS:
        for gran in ("3d", "7d"):
            ds_id = CWA_MOUNTAIN_DATASETS.get(gran)
            if not ds_id:
                continue
            for loc in cwa_cache.get(ds_id, []):
                lname = loc.get("LocationName") or loc.get("locationName") or ""
                if any(kw in lname for kw in m_keywords):
                    rec = parse_cwa_location_record(loc, target_dt, gran)
                    if rec:
                        rec["dataset_id"] = ds_id
                        rec["granularity"] = "3h_mountain" if gran == "3d" else "7d_mountain"
                        rec["location_matched"] = lname
                        rec["is_mountain_station"] = True
                        return rec

    ds_map = COUNTY_DATASETS.get(stop["county"])
    if not ds_map:
        return None
    for gran in ("3d", "7d"):
        ds_id = ds_map[gran]
        locs = cwa_cache.get(ds_id, [])
        for town in stop["townships"]:
            for loc in locs:
                lname = loc.get("LocationName") or loc.get("locationName") or ""
                if lname == town:
                    rec = parse_cwa_location_record(loc, target_dt, gran)
                    if rec:
                        rec["dataset_id"] = ds_id
                        rec["granularity"] = "3h_township" if gran == "3d" else "7d_township"
                        rec["location_matched"] = f"{stop['county']}{lname}"
                        rec["is_mountain_station"] = False
                        return rec
    return None


def fetch_google_weather_for_coords(
    api_key: str,
    lat: float,
    lon: float,
    needed_dates: set[dt.date],
    now_tw: dt.datetime,
) -> tuple[dict[str, Any], list[str]]:
    """
    呼叫 Google Maps Platform Weather API：
    - forecast/days:lookup（最多 10 天每日預報，明確指定 pageSize=10 並處理 nextPageToken）
    - 若目標日期在未來範圍內且未關閉 GOOGLE_FETCH_HOURLY，亦分頁抓取 forecast/hours:lookup
    """
    errors: list[str] = []
    days_by_date: dict[str, dict[str, Any]] = {}
    hours_by_key: dict[str, dict[str, Any]] = {}

    # 1. Daily forecast (up to 10 days, 加上 pageSize=10 與分頁避免預設只回傳前 5 天)
    day_page_token = None
    day_pages = 0
    while day_pages < 3:
        q_days: dict[str, Any] = {
            "key": api_key,
            "location.latitude": f"{lat:.4f}",
            "location.longitude": f"{lon:.4f}",
            "days": 10,
            "pageSize": 10,
            "unitsSystem": "METRIC",
            "languageCode": "zh-TW",
        }
        if day_page_token:
            q_days["pageToken"] = day_page_token
        data, err = http_get_json(f"{GOOGLE_DAYS_URL}?{urllib.parse.urlencode(q_days)}")
        if err or not data:
            errors.append(f"days({lat},{lon}): {err}")
            break
        for d in data.get("forecastDays", []):
            dd = d.get("displayDate") or {}
            y, m, day = dd.get("year"), dd.get("month"), dd.get("day")
            if not (y and m and day):
                continue
            date_str = f"{y:04d}-{m:02d}-{day:02d}"
            day_part = d.get("daytimeForecast") or {}
            night_part = d.get("nighttimeForecast") or {}
            days_by_date[date_str] = {
                "min_temp": _to_float((d.get("minTemperature") or {}).get("degrees")),
                "max_temp": _to_float((d.get("maxTemperature") or {}).get("degrees")),
                "day_wx": ((day_part.get("weatherCondition") or {}).get("description") or {}).get("text"),
                "night_wx": ((night_part.get("weatherCondition") or {}).get("description") or {}).get("text"),
                "day_pop": _to_int(((day_part.get("precipitation") or {}).get("probability") or {}).get("percent")),
                "night_pop": _to_int(((night_part.get("precipitation") or {}).get("probability") or {}).get("percent")),
                "day_rh": _to_int(day_part.get("relativeHumidity")),
                "night_rh": _to_int(night_part.get("relativeHumidity")),
                "day_wind_kmh": _to_float(((day_part.get("wind") or {}).get("speed") or {}).get("value")),
                "night_wind_kmh": _to_float(((night_part.get("wind") or {}).get("speed") or {}).get("value")),
            }
        day_page_token = data.get("nextPageToken")
        day_pages += 1
        if not day_page_token:
            break

    # 2. Hourly forecast (only when enabled and needed_dates falls within horizon)
    fetch_hourly = os.environ.get("GOOGLE_FETCH_HOURLY", "auto").lower()
    max_hourly_horizon = 240 if fetch_hourly == "true" else 72
    if fetch_hourly != "false":
        max_needed_hours = 0
        for d_obj in needed_dates:
            end_of_day = dt.datetime.combine(d_obj, dt.time(23, 0), tzinfo=TZ_TW)
            diff_h = int((end_of_day - now_tw).total_seconds() // 3600) + 1
            if 0 < diff_h <= max_hourly_horizon:
                max_needed_hours = max(max_needed_hours, diff_h)

        if max_needed_hours > 0:
            hours_req = min(240, max(24, max_needed_hours))
            page_token = None
            pages = 0
            while pages < 10:
                q: dict[str, Any] = {
                    "key": api_key,
                    "location.latitude": f"{lat:.4f}",
                    "location.longitude": f"{lon:.4f}",
                    "hours": hours_req,
                    "pageSize": 24,
                    "unitsSystem": "METRIC",
                    "languageCode": "zh-TW",
                }
                if page_token:
                    q["pageToken"] = page_token
                hdata, herr = http_get_json(f"{GOOGLE_HOURS_URL}?{urllib.parse.urlencode(q)}")
                if herr or not hdata:
                    errors.append(f"hours({lat},{lon}): {herr}")
                    break
                for h in hdata.get("forecastHours", []):
                    ddt = h.get("displayDateTime") or {}
                    y, m, day, hr = ddt.get("year"), ddt.get("month"), ddt.get("day"), ddt.get("hours")
                    if y and m and day is not None and hr is not None:
                        key = f"{y:04d}-{m:02d}-{day:02d} {int(hr):02d}:00"
                        hours_by_key[key] = {
                            "temp": _to_float((h.get("temperature") or {}).get("degrees")),
                            "feels_like": _to_float((h.get("feelsLikeTemperature") or {}).get("degrees")),
                            "wx": ((h.get("weatherCondition") or {}).get("description") or {}).get("text"),
                            "pop": _to_int(((h.get("precipitation") or {}).get("probability") or {}).get("percent")),
                            "rh": _to_int(h.get("relativeHumidity")),
                            "wind_kmh": _to_float(((h.get("wind") or {}).get("speed") or {}).get("value")),
                        }
                page_token = hdata.get("nextPageToken")
                pages += 1
                if not page_token:
                    break

    return {"days": days_by_date, "hours": hours_by_key}, errors


def lookup_google_for_stop(
    g_bundle: dict[str, Any] | None, target_dt: dt.datetime
) -> dict[str, Any] | None:
    if not g_bundle:
        return None
    date_str = target_dt.strftime("%Y-%m-%d")
    hour_key = target_dt.strftime("%Y-%m-%d %H:00")

    h_rec = (g_bundle.get("hours") or {}).get(hour_key)
    if h_rec and h_rec.get("temp") is not None:
        return {
            "granularity": "hourly",
            "temp": h_rec["temp"],
            "min_temp": None,
            "max_temp": None,
            "pop": h_rec.get("pop"),
            "rh": h_rec.get("rh"),
            "wind_kmh": h_rec.get("wind_kmh"),
            "wx": h_rec.get("wx"),
            "matched_window": target_dt.strftime("%m/%d %H:00"),
        }

    d_rec = (g_bundle.get("days") or {}).get(date_str)
    if d_rec and (d_rec.get("min_temp") is not None or d_rec.get("max_temp") is not None):
        is_night = target_dt.hour < 6 or target_dt.hour >= 18
        return {
            "granularity": "daily",
            "temp": None,
            "min_temp": d_rec.get("min_temp"),
            "max_temp": d_rec.get("max_temp"),
            "pop": d_rec.get("night_pop") if is_night else d_rec.get("day_pop"),
            "rh": d_rec.get("night_rh") if is_night else d_rec.get("day_rh"),
            "wind_kmh": d_rec.get("night_wind_kmh") if is_night else d_rec.get("day_wind_kmh"),
            "wx": (d_rec.get("night_wx") if is_night else d_rec.get("day_wx")) or d_rec.get("day_wx"),
            "matched_window": f"{target_dt.strftime('%m/%d')} {'夜間' if is_night else '日間'}",
        }
    return None


def fmt_temp_display(rec: dict[str, Any]) -> str:
    if rec.get("temp") is not None:
        return f"{int(round(rec['temp']))}°C"
    mn, mx = rec.get("min_temp"), rec.get("max_temp")
    if mn is not None and mx is not None:
        return f"{int(round(mn))}–{int(round(mx))}°C"
    if mx is not None:
        return f"{int(round(mx))}°C"
    if mn is not None:
        return f"{int(round(mn))}°C"
    return "無數據"


def pick_weather_emoji(wx: str | None, pop: int | None, fog_prone: bool = False) -> str:
    text = wx or ""
    if any(k in text for k in ("雷", "暴")):
        return "⛈️"
    if any(k in text for k in ("大雨", "豪雨", "陣雨", "雨")) or (pop is not None and pop >= 50):
        return "🌧️"
    if any(k in text for k in ("短暫", "小雨", "零星")) or (pop is not None and pop >= 30):
        return "🌦️"
    if fog_prone and any(k in text for k in ("陰", "多雲", "霧")):
        return "🌫️"
    if "陰" in text:
        return "☁️"
    if any(k in text for k in ("多雲", "局部晴")):
        return "⛅"
    if "晴" in text:
        return "☀️"
    return "🌤️"


def compute_risk(
    stop: dict[str, Any],
    primary: dict[str, Any] | None,
    altitude_warning: bool,
) -> tuple[str, str]:
    """回傳 (level: green|yellow|red, short_status)"""
    if altitude_warning:
        return "red", "高山網格偏高／待官方高山實況覆核"
    if not primary:
        return "red", "尚無即時預報資料"

    wx = primary.get("wx") or "多雲"
    pop = primary.get("pop")
    rh = primary.get("rh")
    low_t = primary.get("temp") if primary.get("temp") is not None else primary.get("min_temp")
    wind_kmh = primary.get("wind_kmh")
    if wind_kmh is None and primary.get("wind_ms") is not None:
        wind_kmh = primary["wind_ms"] * 3.6

    if low_t is not None and low_t <= 10:
        return "red", f"低溫警戒 ({wx})"
    if stop.get("fog_prone") and ((rh is not None and rh >= 90) or (pop is not None and pop >= 40)):
        return "red", f"高濕易起濃霧 ({wx})"
    if pop is not None and pop >= 60:
        return "red", f"高降雨機率 {pop}% ({wx})"

    if (pop is not None and pop >= 30) or any(k in wx for k in ("雨", "陣雨")):
        pop_s = f" 降雨{pop}%" if pop is not None else ""
        return "yellow", f"{wx}{pop_s}"
    if stop.get("wind_prone") or (wind_kmh is not None and wind_kmh >= 22):
        return "yellow", f"{wx} · 留意強陣風"
    if stop.get("fog_prone"):
        return "yellow", f"{wx} · 留意山區起霧"
    if low_t is not None and low_t <= 14:
        return "yellow", f"{wx} · 體感偏冷"

    return "green", wx


def build_data() -> dict[str, Any]:
    now_tw = dt.datetime.now(TZ_TW)
    cwa_key = os.environ.get("CWA_API_KEY", "").strip()
    google_key = os.environ.get("GOOGLE_WEATHER_API_KEY", "").strip()

    baseline_by_id: dict[str, dict[str, Any]] = {}
    if DATA_PATH.exists():
        try:
            old = json.loads(DATA_PATH.read_text(encoding="utf-8"))
            for d in old.get("days", []):
                for s in d.get("stops", []):
                    baseline_by_id[s["id"]] = s
        except Exception:
            pass

    cwa_cache: dict[str, list[dict[str, Any]]] = {}
    cwa_errors: list[str] = []
    if cwa_key:
        cwa_cache, cwa_errors = fetch_cwa_all(cwa_key)

    google_cache: dict[tuple[float, float], dict[str, Any]] = {}
    google_errors: list[str] = []
    if google_key:
        coord_dates: dict[tuple[float, float], set[dt.date]] = {}
        for day in ITINERARY:
            d_obj = dt.date.fromisoformat(day["date"])
            for stop in day["stops"]:
                coord = (round(stop["lat"], 4), round(stop["lon"], 4))
                coord_dates.setdefault(coord, set()).add(d_obj)
        for (lat, lon), dset in coord_dates.items():
            bundle, errs = fetch_google_weather_for_coords(google_key, lat, lon, dset, now_tw)
            google_cache[(lat, lon)] = bundle
            google_errors.extend(errs)

    output_days: list[dict[str, Any]] = []
    cwa_used_count = 0
    google_used_count = 0
    fallback_used_count = 0

    for day in ITINERARY:
        day_stops: list[dict[str, Any]] = []
        for stop in day["stops"]:
            hh, mm = map(int, stop["time"].split(":"))
            d_obj = dt.date.fromisoformat(day["date"])
            target_dt = dt.datetime(d_obj.year, d_obj.month, d_obj.day, hh, mm, tzinfo=TZ_TW)

            cwa_rec = lookup_cwa_for_stop(cwa_cache, stop, target_dt) if cwa_key else None
            coord = (round(stop["lat"], 4), round(stop["lon"], 4))
            google_rec = lookup_google_for_stop(google_cache.get(coord), target_dt) if google_key else None

            altitude_warning = False
            source_type = "baseline"
            source_badge = "📦 基準備份"
            source_remark = "尚未設定即時 API Key，顯示 2026/12/19 查核基準值"
            primary_rec: dict[str, Any] | None = None

            if cwa_rec:
                if stop.get("high_altitude") and not cwa_rec.get("is_mountain_station"):
                    altitude_warning = True
                primary_rec = cwa_rec
                source_type = "cwa"
                cwa_used_count += 1
                gran_label = {
                    "3h_mountain": "中央氣象署・登山逐3小時",
                    "7d_mountain": "中央氣象署・登山一週",
                    "3h_township": "中央氣象署・鄉鎮逐3小時",
                    "7d_township": "中央氣象署・鄉鎮一週",
                }.get(cwa_rec["granularity"], "中央氣象署")
                source_badge = f"🏛️ {gran_label}"
                if google_rec:
                    source_remark = (
                        f"以中央氣象署為主（站點：{cwa_rec['location_matched']}，"
                        f"時段：{cwa_rec.get('matched_window') or '當日'}）；"
                        f"同時已比對 Google 天氣（{fmt_temp_display(google_rec)}）"
                    )
                else:
                    source_remark = (
                        f"以中央氣象署為主（站點：{cwa_rec['location_matched']}，"
                        f"時段：{cwa_rec.get('matched_window') or '當日'}）"
                    )
                if altitude_warning:
                    source_remark += " ⚠️ 注意：此為鄉鎮平均網格，實測氣溫將顯著低於顯示數值"
            elif google_rec:
                if stop.get("high_altitude"):
                    altitude_warning = True
                primary_rec = google_rec
                source_type = "google"
                google_used_count += 1
                g_label = "Google 天氣・逐時" if google_rec["granularity"] == "hourly" else "Google 天氣・每日"
                source_badge = f"📍 {g_label}"
                source_remark = (
                    f"暫以 Google 天氣呈現（時段：{google_rec.get('matched_window') or '當日'}），"
                    "中央氣象署尚未發布該時段預報，待官方釋出後將自動切換為中央氣象署為主"
                )
                if altitude_warning:
                    source_remark += " ⚠️ 注意：Google 高山網格常因平均海拔偏低而高估氣溫，不代表實測山溫"
            else:
                fallback_used_count += 1
                old_stop = baseline_by_id.get(stop["id"])
                if old_stop:
                    day_stops.append(old_stop)
                    continue

            risk, short_status = compute_risk(stop, primary_rec, altitude_warning)
            wx_text = (primary_rec or {}).get("wx") or "—"
            pop_val = (primary_rec or {}).get("pop")
            rh_val = (primary_rec or {}).get("rh")
            wind_kmh = (primary_rec or {}).get("wind_kmh")
            if wind_kmh is None and (primary_rec or {}).get("wind_ms") is not None:
                wind_kmh = round(primary_rec["wind_ms"] * 3.6, 1)

            temp_str = fmt_temp_display(primary_rec) if primary_rec else "無數據"
            if altitude_warning and temp_str != "無數據":
                temp_display = f"⚠️ {temp_str} (網格)"
            else:
                temp_display = temp_str

            comparison = {
                "cwa": (
                    {
                        "temp": fmt_temp_display(cwa_rec),
                        "wx": cwa_rec.get("wx"),
                        "pop": cwa_rec.get("pop"),
                        "rh": cwa_rec.get("rh"),
                        "location": cwa_rec.get("location_matched"),
                        "window": cwa_rec.get("matched_window"),
                        "dataset": cwa_rec.get("dataset_id"),
                    }
                    if cwa_rec
                    else None
                ),
                "google": (
                    {
                        "temp": fmt_temp_display(google_rec),
                        "wx": google_rec.get("wx"),
                        "pop": google_rec.get("pop"),
                        "rh": google_rec.get("rh"),
                        "window": google_rec.get("matched_window"),
                        "granularity": google_rec.get("granularity"),
                    }
                    if google_rec
                    else None
                ),
            }

            day_stops.append(
                {
                    "id": stop["id"],
                    "time": stop["time"],
                    "name": stop["name"],
                    "elevation": stop["elevation"],
                    "county": stop["county"],
                    "temp": temp_display,
                    "emoji": pick_weather_emoji(wx_text, pop_val, bool(stop.get("fog_prone"))),
                    "risk": risk,
                    "status": short_status,
                    "wx": wx_text,
                    "pop": pop_val,
                    "rh": rh_val,
                    "windKmh": round(wind_kmh, 1) if wind_kmh is not None else None,
                    "sourceType": source_type,
                    "sourceBadge": source_badge,
                    "sourceRemark": source_remark,
                    "altitudeWarning": altitude_warning,
                    "terrainNote": stop["terrain_note"],
                    "comparison": comparison,
                }
            )

        output_days.append(
            {
                "date": day["date"],
                "label": day["label"],
                "summary": day["summary"],
                "stops": day_stops,
            }
        )

    sample_google_dates: list[str] = []
    for bundle in google_cache.values():
        ds = sorted((bundle.get("days") or {}).keys())
        if ds:
            sample_google_dates = ds
            break

    return {
        "updatedAt": now_tw.strftime("%Y-%m-%d %H:%M CST"),
        "priorityRule": "中央氣象署（CWA）官方預報優先；若官方尚未發布該日期／時段，則暫以 Google 天氣（Google Maps Platform Weather API）呈現並清楚標註來源。",
        "sourcesStatus": {
            "cwaConfigured": bool(cwa_key),
            "googleConfigured": bool(google_key),
            "googleDatesSample": sample_google_dates,
            "cwaStopsCount": cwa_used_count,
            "googleStopsCount": google_used_count,
            "baselineStopsCount": fallback_used_count,
            "cwaErrors": cwa_errors[:5],
            "googleErrors": google_errors[:5],
        },
        "days": output_days,
    }


def main() -> int:
    result = build_data()
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATA_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    st = result["sourcesStatus"]
    print(
        f"[update_weather] Keys(CWA={st['cwaConfigured']}, Google={st['googleConfigured']}) | "
        f"GoogleDates={st['googleDatesSample']}"
    )
    print(
        f"[update_weather] Updated {DATA_PATH} at {result['updatedAt']} | "
        f"CWA={st['cwaStopsCount']} Google={st['googleStopsCount']} Baseline={st['baselineStopsCount']}"
    )
    if st["cwaErrors"]:
        print(f"[update_weather] CWA warnings: {st['cwaErrors']}", file=sys.stderr)
    if st["googleErrors"]:
        print(f"[update_weather] Google warnings: {st['googleErrors']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
