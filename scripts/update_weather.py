#!/usr/bin/env python3
"""
2027/02/27 - 03/01 福壽山賞櫻天氣自動更新腳本（三來源＋全日24小時時間軸・除錯強化版）
優先順序：
  1. 中央氣象署（CWA）官方預報為主（3天逐3小時 → 1週日夜；福壽山／梨山鎖定官方育樂與農場專區）
  2. Open-Meteo 為第二順位（全日24小時逐時預報＋高海拔 elevation 降尺度校正）
  3. Google 天氣為第三順位（10 小時冷卻＋429 等至台灣 16:00 重置保護＋僅補抓真正新增站點）
本次更正與除錯：
  - 更正時間：02/27 07:00 宜蘭、07:30 大同鄉、08:00 南山村；03/01 10:00 白冷
  - 修正 Google 10 天預報天數差一天（days_ahead <= 9，原 <= 10 會於 2/17–2/19 每小時重複補抓撞 429）
  - 修正冷卻期補抓邏輯：僅對「先前檔案不存在的新站點」才在冷卻期補抓，避免單站缺值時每小時重試
  - 修正行程微調時（如改時間）仍能正確刷新 updatedAt，同時在資料無變動時維持零空提交
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

TZ_TW = dt.timezone(dt.timedelta(hours=8))
DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "weather.json"

CWA_REST_BASE = "https://opendata.cwa.gov.tw/api/v1/rest/datastore"
CWA_FILE_BASE = "https://opendata.cwa.gov.tw/fileapi/v1/opendataapi"
GOOGLE_DAYS_URL = "https://weather.googleapis.com/v1/forecast/days:lookup"
GOOGLE_HOURS_URL = "https://weather.googleapis.com/v1/forecast/hours:lookup"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

COUNTY_DATASETS = {
    "宜蘭縣": {"3d": "F-D0047-001", "7d": "F-D0047-003"},
    "桃園市": {"3d": "F-D0047-005", "7d": "F-D0047-007"},
    "新竹縣": {"3d": "F-D0047-009", "7d": "F-D0047-011"},
    "苗栗縣": {"3d": "F-D0047-013", "7d": "F-D0047-015"},
    "南投縣": {"3d": "F-D0047-021", "7d": "F-D0047-023"},
    "臺北市": {"3d": "F-D0047-061", "7d": "F-D0047-063"},
    "新北市": {"3d": "F-D0047-069", "7d": "F-D0047-071"},
    "臺中市": {"3d": "F-D0047-073", "7d": "F-D0047-075"},
}

CWA_RECREATION_DATASETS = {
    "F-B0053-013": {"gran": "7d", "label": "中央氣象署・農場旅遊一週"},
    "F-B0053-045": {"gran": "7d", "label": "中央氣象署・國家風景區一週"},
}

WMO_CODE_ZH = {
    0: "晴朗",
    1: "大致晴朗",
    2: "局部多雲",
    3: "陰天",
    45: "有霧",
    48: "霧淞",
    51: "微毛毛雨",
    53: "毛毛雨",
    55: "濃毛毛雨",
    56: "微凍毛毛雨",
    57: "凍毛毛雨",
    61: "小雨",
    63: "中雨",
    65: "大雨",
    66: "小凍雨",
    67: "大凍雨",
    71: "小雪",
    73: "中雪",
    75: "大雪",
    77: "雪粒",
    80: "短暫陣雨",
    81: "陣雨",
    82: "強陣雨",
    85: "短暫陣雪",
    86: "強陣雪",
    95: "雷雨",
    96: "雷雨夾小冰雹",
    99: "雷雨夾冰雹",
}

ITINERARY = [
    {
        "date": "2027-02-27",
        "label": "02/27 (六)",
        "summary": "尚未進入預報期（2/14 起自動更新）",
        "stops": [
            {
                "id": "d1_shenkeng",
                "time": "05:00",
                "name": "深坑",
                "elevation": "平地／近山",
                "county": "新北市",
                "townships": ["深坑區"],
                "lat": 25.0014,
                "lon": 121.6176,
                "high_altitude": False,
                "terrain_note": "出發點（北深路一帶）；清晨盆地邊緣偏涼，出發前確認雨具與防風層",
            },
            {
                "id": "d1_pinglin",
                "time": "05:30",
                "name": "坪林",
                "elevation": "山區",
                "county": "新北市",
                "townships": ["坪林區"],
                "lat": 24.9373,
                "lon": 121.7115,
                "high_altitude": False,
                "fog_prone": True,
                "terrain_note": "北宜公路迎風山區，清晨低溫且高濕易起霧，留意路面潮濕",
            },
            {
                "id": "d1_yilan",
                "time": "07:00",
                "name": "宜蘭",
                "elevation": "平地",
                "county": "宜蘭縣",
                "townships": ["宜蘭市"],
                "lat": 24.7570,
                "lon": 121.7530,
                "high_altitude": False,
                "terrain_note": "蘭陽平原迎風面，冬末初春易受東北季風影響出現局部短暫雨",
            },
            {
                "id": "d1_datong",
                "time": "07:30",
                "name": "大同鄉",
                "elevation": "蘭陽溪谷",
                "county": "宜蘭縣",
                "townships": ["大同鄉"],
                "lat": 24.6806,
                "lon": 121.6073,
                "high_altitude": False,
                "terrain_note": "台 7 線進入蘭陽溪谷段（定位於崙埤行政中心），河谷清晨偏涼且風勢略增",
            },
            {
                "id": "d1_nanshan",
                "time": "08:00",
                "name": "南山村",
                "elevation": "1,200m",
                "elevation_m": 1200,
                "county": "宜蘭縣",
                "townships": ["大同鄉"],
                "lat": 24.4426,
                "lon": 121.3802,
                "high_altitude": True,
                "fog_prone": True,
                "terrain_note": "台 7 甲線中海拔迎風高麗菜谷，極易起濃霧與低溫；CWA 無原鄉公開 API，請點左側原鄉南山專頁或看 Open-Meteo 1,200m 校正值",
            },
            {
                "id": "d1_fushoushan",
                "time": "11:00",
                "name": "福壽山農場",
                "elevation": "2,215m",
                "elevation_m": 2215,
                "county": "臺中市",
                "townships": ["和平區"],
                "recreation_lookups": [
                    ("F-B0053-013", ["福壽山農場", "福壽山"]),
                    ("F-B0053-045", ["梨山遊客中心", "梨山"]),
                ],
                "lat": 24.2449,
                "lon": 121.2430,
                "high_altitude": True,
                "fog_prone": True,
                "terrain_note": "高海拔賞櫻核心區（千櫻園周邊約 2,200m）；CWA 優先抓取農場旅遊專區「福壽山農場」，Open-Meteo 已指定 2,215m 海拔校正",
            },
            {
                "id": "d1_lishan",
                "time": "18:00",
                "name": "梨山里",
                "elevation": "1,950m",
                "elevation_m": 1950,
                "county": "臺中市",
                "townships": ["和平區"],
                "recreation_lookups": [
                    ("F-B0053-045", ["梨山遊客中心", "梨山"]),
                ],
                "lat": 24.2547,
                "lon": 121.2494,
                "high_altitude": True,
                "terrain_note": "入夜後高山輻射冷卻降溫極快；CWA 優先抓取「參山國家風景區(梨山遊客中心)」，Open-Meteo 已指定 1,950m 校正",
            },
        ],
    },
    {
        "date": "2027-02-28",
        "label": "02/28 (日)",
        "summary": "尚未進入預報期（2/14 起自動更新）",
        "stops": [
            {
                "id": "d2_lishan",
                "time": "05:00",
                "name": "梨山里",
                "elevation": "1,950m",
                "elevation_m": 1950,
                "county": "臺中市",
                "townships": ["和平區"],
                "recreation_lookups": [
                    ("F-B0053-045", ["梨山遊客中心", "梨山"]),
                ],
                "lat": 24.2547,
                "lon": 121.2494,
                "high_altitude": True,
                "terrain_note": "清晨接近當日最低溫，高山路面留意結霜與低溫保暖",
            },
            {
                "id": "d2_fushoushan",
                "time": "07:30",
                "name": "福壽山農場",
                "elevation": "2,215m",
                "elevation_m": 2215,
                "county": "臺中市",
                "townships": ["和平區"],
                "recreation_lookups": [
                    ("F-B0053-013", ["福壽山農場", "福壽山"]),
                    ("F-B0053-045", ["梨山遊客中心", "梨山"]),
                ],
                "lat": 24.2449,
                "lon": 121.2430,
                "high_altitude": True,
                "fog_prone": True,
                "terrain_note": "清晨賞櫻體感寒冷但能見度通常較午後佳；CWA 優先抓取「福壽山農場」專區，Open-Meteo 已指定 2,215m 校正",
            },
            {
                "id": "d2_cuihua",
                "time": "11:00",
                "name": "仁愛鄉翠華村",
                "elevation": "高山部落",
                "county": "南投縣",
                "townships": ["仁愛鄉"],
                "lat": 24.1934,
                "lon": 121.2266,
                "high_altitude": True,
                "fog_prone": True,
                "terrain_note": "力行產業道路（華崗／翠巒一帶）高海拔路段，若遇降雨極易泥濘落石與起霧；CWA 無原鄉公開 API，請點左側原鄉翠華專頁或參考 Open-Meteo 地形實測高程值",
            },
            {
                "id": "d2_datong_renai",
                "time": "13:00",
                "name": "仁愛鄉大同村",
                "elevation": "約 1,150m",
                "county": "南投縣",
                "townships": ["仁愛鄉"],
                "lat": 24.0222,
                "lon": 121.1320,
                "high_altitude": True,
                "fog_prone": True,
                "terrain_note": "定位於大同村霧社（台 14 線／投 89 線交會處，海拔約 1,150m）；若上行至清境農場（約 1,750m）氣溫會再低 3–4°C，可點下方清境專頁對照",
            },
            {
                "id": "d2_puli",
                "time": "14:00",
                "name": "埔里",
                "elevation": "450m",
                "county": "南投縣",
                "townships": ["埔里鎮"],
                "lat": 23.9663,
                "lon": 120.9675,
                "high_altitude": False,
                "terrain_note": "下山回到背風盆地，氣溫明顯回暖但日夜溫差大",
            },
        ],
    },
    {
        "date": "2027-03-01",
        "label": "03/01 (一)",
        "summary": "尚未進入預報期（2/14 起自動更新）",
        "stops": [
            {
                "id": "d3_puli",
                "time": "08:00",
                "name": "埔里",
                "elevation": "450m",
                "county": "南投縣",
                "townships": ["埔里鎮"],
                "lat": 23.9663,
                "lon": 120.9675,
                "high_altitude": False,
                "fog_prone": True,
                "terrain_note": "盆地清晨偏涼，偶有輻射晨霧",
            },
            {
                "id": "d3_baileng",
                "time": "10:00",
                "name": "白冷",
                "elevation": "約 620m",
                "county": "臺中市",
                "townships": ["和平區"],
                "lat": 24.1827,
                "lon": 120.9298,
                "high_altitude": False,
                "terrain_note": "台 8 線和平區天輪里（定位於白冷測站 619m）；注意 CWA 和平區鄉鎮預報涵蓋高海拔區域，平緩溪谷氣溫請同步參考右側 Open-Meteo",
            },
            {
                "id": "d3_shitan",
                "time": "12:00",
                "name": "獅潭",
                "elevation": "台3線山城",
                "county": "苗栗縣",
                "townships": ["獅潭鄉"],
                "lat": 24.5400,
                "lon": 120.9200,
                "high_altitude": False,
                "terrain_note": "台 3 線苗栗內山河谷段，中午氣溫舒適，留意彎道陰影處濕滑",
            },
            {
                "id": "d3_zhudong",
                "time": "13:00",
                "name": "竹東",
                "elevation": "淺山丘陵",
                "county": "新竹縣",
                "townships": ["竹東鎮"],
                "lat": 24.6955,
                "lon": 121.0975,
                "high_altitude": False,
                "terrain_note": "台 3 線新竹丘陵段，午後風勢可能略增",
            },
            {
                "id": "d3_daxi",
                "time": "15:00",
                "name": "大溪",
                "elevation": "台3線河階",
                "county": "桃園市",
                "townships": ["大溪區"],
                "lat": 24.8829,
                "lon": 121.2655,
                "high_altitude": False,
                "terrain_note": "進入北部迎風側邊緣，若遇東北季風雲量與水氣會開始增加",
            },
            {
                "id": "d3_taipei",
                "time": "17:00",
                "name": "臺北",
                "elevation": "盆地市區",
                "county": "臺北市",
                "townships": ["中正區"],
                "lat": 25.0478,
                "lon": 121.5171,
                "high_altitude": False,
                "terrain_note": "傍晚進入大臺北都會區，留意車流與日落後降溫",
            },
            {
                "id": "d3_luzhou",
                "time": "18:00",
                "name": "蘆洲",
                "elevation": "平地",
                "county": "新北市",
                "townships": ["蘆洲區"],
                "lat": 25.0833,
                "lon": 121.4667,
                "high_altitude": False,
                "terrain_note": "臺北盆地西北側平地，降雨機率通常略低於迎風側汐止",
            },
            {
                "id": "d3_xizhi",
                "time": "18:00",
                "name": "汐止",
                "elevation": "平地／近山",
                "county": "新北市",
                "townships": ["汐止區"],
                "lat": 25.0671,
                "lon": 121.6615,
                "high_altitude": False,
                "terrain_note": "大臺北東北迎風面，入夜後濕度與局部短暫雨機率較高",
            },
        ],
    },
]


def http_get_text(url: str, timeout: int = 30) -> tuple[str | None, str | None, int | None]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "TaiwanMotoWeatherBot/2.3 (+https://pages.github.com)",
            "Accept": "application/json, application/xml, text/xml, */*",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace"), None, getattr(resp, "status", 200)
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="ignore")[:180]
        except Exception:
            pass
        return None, f"HTTP {exc.code}: {body}", exc.code
    except Exception as exc:
        return None, str(exc), None


def http_get_json(url: str, timeout: int = 25) -> tuple[dict[str, Any] | None, str | None, int | None]:
    raw, err, code = http_get_text(url, timeout=timeout)
    if err or raw is None:
        return None, err, code
    try:
        return json.loads(raw), None, code
    except Exception as exc:
        return None, f"JSON decode error: {exc}", code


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


def parse_cst_stamp(ts: str | None) -> dt.datetime | None:
    if not ts:
        return None
    try:
        clean = ts.replace(" CST", "").strip()
        return dt.datetime.strptime(clean, "%Y-%m-%d %H:%M").replace(tzinfo=TZ_TW)
    except ValueError:
        return None


def last_google_reset_cst(now_tw: dt.datetime) -> dt.datetime:
    """Google Maps Platform 每日配額於太平洋時間 00:00（台灣時間 16:00）重置。"""
    today_reset = now_tw.replace(hour=16, minute=0, second=0, microsecond=0)
    if now_tw >= today_reset:
        return today_reset
    return today_reset - dt.timedelta(days=1)


def round_to_nearest_hour_dt(target_dt: dt.datetime) -> dt.datetime:
    """與前端完全一致：分鐘 >= 30 進位至下一整點（上限為當日 23:00）。"""
    hr = min(23, target_dt.hour + 1) if target_dt.minute >= 30 else target_dt.hour
    return target_dt.replace(hour=hr, minute=0, second=0, microsecond=0)


def _as_list(val: Any) -> list[Any]:
    if val is None:
        return []
    return val if isinstance(val, list) else [val]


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


def _short_stop_name(name: str) -> str:
    return name.split(" (", 1)[0].split("、", 1)[0].strip()


def _extract_temps(temp_str: str | None) -> list[int]:
    """安全擷取溫度數值，正確處理負溫與全形／半形區間符號（如 -3–2°C、14-18°C）。"""
    if not temp_str:
        return []
    return [int(x) for x in re.findall(r"(?<!\d)-?\d+", str(temp_str))]


def build_day_summary(day_stops: list[dict[str, Any]], fallback: str) -> str:
    """依據當日所有站點最新抓取數據，自動生成即時天氣摘要。"""
    if not day_stops:
        return fallback
    if all(st.get("sourceType") == "pending" for st in day_stops):
        return fallback

    plain_temps: list[int] = []
    all_temps: list[int] = []
    rain_stops: list[str] = []
    fog_stops: list[str] = []
    wind_stops: list[str] = []
    cold_high: list[tuple[int, str]] = []
    sunny_cnt = 0
    partly_cnt = 0
    cloudy_cnt = 0

    for st in day_stops:
        if st.get("sourceType") == "pending":
            continue
        sname = _short_stop_name(st["name"])
        wx = st.get("wx") or ""
        pop = st.get("pop")
        rh = st.get("rh")
        t_vals = _extract_temps(st.get("temp"))

        if not st.get("altitudeWarning"):
            all_temps.extend(t_vals)
            if not st.get("highAltitude"):
                plain_temps.extend(t_vals)
            elif t_vals and min(t_vals) <= 12:
                cold_high.append((min(t_vals), sname))

        if (pop is not None and pop >= 30) or any(k in wx for k in ("雨", "陣雨", "雷")):
            rain_stops.append(sname)
        elif "陰" in wx:
            cloudy_cnt += 1
        elif "晴" in wx and "多雲" not in wx:
            sunny_cnt += 1
        elif "晴" in wx:
            partly_cnt += 1
        else:
            cloudy_cnt += 1

        if st.get("fogProne") and ((rh is not None and rh >= 90) or (pop is not None and pop >= 40)):
            fog_stops.append(sname)

        comp = st.get("comparison") or {}
        winds = [
            w for w in (
                st.get("windKmh"),
                (comp.get("cwa") or {}).get("windKmh"),
                (comp.get("openMeteo") or {}).get("windKmh"),
                (comp.get("google") or {}).get("windKmh"),
            )
            if w is not None
        ]
        max_w = max(winds) if winds else 0
        if (st.get("windKmh") is not None and st["windKmh"] >= 22) or (st.get("windProne") and max_w >= 25):
            wind_stops.append(sname)

    parts: list[str] = []

    t_pool = plain_temps or all_temps
    if not t_pool and not rain_stops:
        return fallback
    if t_pool:
        lo, hi = min(t_pool), max(t_pool)
        temp_range = f"{lo}°C" if lo == hi else f"{lo}–{hi}°C"
    else:
        temp_range = ""
    is_cool = bool(t_pool) and (max(t_pool) <= 19 or min(t_pool) <= 12)

    if len(rain_stops) >= max(2, (len(day_stops) + 1) // 2):
        sky = "濕涼有雨" if is_cool else "局部短暫雨"
    elif sunny_cnt >= cloudy_cnt + partly_cnt and sunny_cnt > 0:
        sky = "晴朗偏涼" if is_cool else "晴朗"
    elif sunny_cnt + partly_cnt > cloudy_cnt:
        sky = "晴時多雲偏涼" if is_cool else "晴時多雲"
    else:
        sky = "多雲時陰偏涼" if is_cool else "多雲時陰"

    parts.append(f"{sky} {temp_range}".strip())

    if rain_stops:
        names = "、".join(rain_stops[:2]) + ("等" if len(rain_stops) > 2 else "")
        parts.append(f"{names}有雨")

    if cold_high:
        cold_high.sort(key=lambda x: x[0])
        low_v, low_n = cold_high[0]
        parts.append(f"{low_n}低溫 {low_v}°C")

    if wind_stops:
        wnames = "、".join(wind_stops[:2]) + ("等" if len(wind_stops) > 2 else "")
        parts.append(f"{wnames}強風")
    if fog_stops:
        fnames = "、".join(fog_stops[:2]) + ("等" if len(fog_stops) > 2 else "")
        parts.append(f"{fnames}易霧")

    return "｜".join(parts) if parts else fallback


def extract_cwa_value(ev_list: Any, preferred_keys: tuple[str, ...]) -> str | None:
    items = _as_list(ev_list)
    for item in items:
        if not isinstance(item, dict):
            continue
        for key in preferred_keys:
            val = item.get(key)
            if val not in (None, "", "-"):
                return str(val).strip()
        if item.get("value") not in (None, "", "-"):
            return str(item["value"]).strip()
    for item in items:
        if isinstance(item, dict):
            for k, v in item.items():
                if "Code" not in k and "measures" not in k and v not in (None, "", "-"):
                    return str(v).strip()
    return None


def normalize_cwa_locations(payload: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []

    records = payload.get("records")
    if isinstance(records, dict):
        loc_groups = _as_list(records.get("Locations") or records.get("locations"))
        for group in loc_groups:
            if isinstance(group, dict):
                result.extend(_as_list(group.get("Location") or group.get("location")))

    root = payload.get("cwaopendata") or payload.get("cwbopendata")
    if isinstance(root, dict):
        ds = root.get("Dataset") or root.get("dataset") or {}
        if isinstance(ds, dict):
            loc_groups = _as_list(ds.get("Locations") or ds.get("locations"))
            for group in loc_groups:
                if isinstance(group, dict):
                    result.extend(_as_list(group.get("Location") or group.get("location")))

    return result


def parse_cwa_xml_locations(xml_text: str) -> list[dict[str, Any]]:
    def strip_ns(tag: str) -> str:
        return tag.split("}", 1)[-1] if "}" in tag else tag

    root = ET.fromstring(xml_text)
    locations: list[dict[str, Any]] = []
    for elem in root.iter():
        if strip_ns(elem.tag).lower() != "location":
            continue
        loc_name = ""
        weather_elements: list[dict[str, Any]] = []
        for child in elem:
            ctag = strip_ns(child.tag).lower()
            if ctag == "locationname":
                loc_name = (child.text or "").strip()
            elif ctag == "weatherelement":
                ename = ""
                times: list[dict[str, Any]] = []
                for wchild in child:
                    wtag = strip_ns(wchild.tag).lower()
                    if wtag == "elementname":
                        ename = (wchild.text or "").strip()
                    elif wtag == "time":
                        t_obj: dict[str, Any] = {}
                        ev_list: list[dict[str, Any]] = []
                        for tchild in wchild:
                            ttag = strip_ns(tchild.tag)
                            ttag_l = ttag.lower()
                            if ttag_l in ("starttime", "endtime", "datatime"):
                                t_obj[ttag] = (tchild.text or "").strip()
                            elif ttag_l == "elementvalue":
                                ev_dict: dict[str, Any] = {}
                                for vchild in tchild:
                                    vtag = strip_ns(vchild.tag)
                                    ev_dict[vtag] = (vchild.text or "").strip()
                                if ev_dict:
                                    ev_list.append(ev_dict)
                        t_obj["ElementValue"] = ev_list
                        times.append(t_obj)
                weather_elements.append({"ElementName": ename, "Time": times})
        if loc_name and weather_elements:
            locations.append({"LocationName": loc_name, "WeatherElement": weather_elements})
    return locations


def parse_cwa_location_record(
    loc_obj: dict[str, Any], target_dt: dt.datetime, granularity: str
) -> dict[str, Any] | None:
    elements = _as_list(loc_obj.get("WeatherElement") or loc_obj.get("weatherElement"))
    if not elements:
        return None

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
            if not isinstance(t, dict):
                continue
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
            elif data_s:
                d_dt = parse_iso(data_s)
                if not d_dt:
                    continue
                diff = abs((d_dt - target_dt).total_seconds())
                max_gap = 2 * 3600 if granularity == "3d" else 3 * 3600
                if diff <= max_gap and (best_diff is None or diff < best_diff):
                    best_diff = diff
                    best_slot = t
        return best_slot

    for elem in elements:
        if not isinstance(elem, dict):
            continue
        ename = elem.get("ElementName") or elem.get("elementName") or ""
        times = _as_list(elem.get("Time") or elem.get("time"))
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
    if granularity == "3d" and not parsed["wx"]:
        return None
    return parsed


def fetch_cwa_fileapi_dataset(api_key: str, ds_id: str) -> tuple[list[dict[str, Any]], str | None]:
    url_json = f"{CWA_FILE_BASE}/{ds_id}?Authorization={urllib.parse.quote(api_key)}&format=JSON"
    raw, err, _ = http_get_text(url_json, timeout=35)
    if not err and raw:
        stripped = raw.lstrip()
        if stripped.startswith("{"):
            try:
                locs = normalize_cwa_locations(json.loads(stripped))
                if locs:
                    return locs, None
            except Exception:
                pass
        elif stripped.startswith("<"):
            try:
                locs = parse_cwa_xml_locations(stripped)
                if locs:
                    return locs, None
            except Exception:
                pass

    url_xml = f"{CWA_FILE_BASE}/{ds_id}?Authorization={urllib.parse.quote(api_key)}&format=XML"
    raw_xml, err_xml, _ = http_get_text(url_xml, timeout=35)
    if err_xml or not raw_xml:
        return [], f"{ds_id}: {err_xml or err}"
    try:
        return parse_cwa_xml_locations(raw_xml), None
    except Exception as exc:
        return [], f"{ds_id}: XML parse error: {exc}"


def fetch_cwa_all(
    api_key: str,
    active_counties: set[str],
    active_recreation_ids: set[str],
) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    cache: dict[str, list[dict[str, Any]]] = {}
    errors: list[str] = []

    for county, ds in COUNTY_DATASETS.items():
        if county not in active_counties:
            continue
        for ds_id in (ds["3d"], ds["7d"]):
            url = f"{CWA_REST_BASE}/{ds_id}?Authorization={urllib.parse.quote(api_key)}&format=JSON"
            data, err, _ = http_get_json(url)
            if err or not data:
                errors.append(f"{ds_id}: {err}")
                continue
            cache[ds_id] = normalize_cwa_locations(data)

    for ds_id in CWA_RECREATION_DATASETS:
        if ds_id not in active_recreation_ids:
            continue
        locs, err = fetch_cwa_fileapi_dataset(api_key, ds_id)
        if err:
            errors.append(err)
            continue
        cache[ds_id] = locs

    return cache, errors


def lookup_cwa_for_stop(
    cwa_cache: dict[str, list[dict[str, Any]]],
    stop: dict[str, Any],
    target_dt: dt.datetime,
) -> dict[str, Any] | None:
    for ds_id, keywords in stop.get("recreation_lookups") or []:
        meta = CWA_RECREATION_DATASETS.get(ds_id)
        if not meta:
            continue
        locs = cwa_cache.get(ds_id, [])
        for kw in keywords:
            for loc in locs:
                lname = loc.get("LocationName") or loc.get("locationName") or ""
                if kw in lname:
                    rec = parse_cwa_location_record(loc, target_dt, meta["gran"])
                    if rec:
                        rec["dataset_id"] = ds_id
                        rec["granularity"] = f"recreation_{meta['gran']}"
                        rec["source_label"] = meta["label"]
                        rec["location_matched"] = lname
                        rec["is_special_station"] = True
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
                        rec["source_label"] = "中央氣象署・鄉鎮逐3小時" if gran == "3d" else "中央氣象署・鄉鎮一週"
                        rec["location_matched"] = f"{stop['county']}{lname}"
                        rec["is_special_station"] = False
                        return rec
    return None


def fetch_google_weather_for_coords(
    api_key: str,
    lat: float,
    lon: float,
    needed_dates: set[dt.date],
    now_tw: dt.datetime,
) -> tuple[dict[str, Any], list[str], bool]:
    errors: list[str] = []
    days_by_date: dict[str, dict[str, Any]] = {}
    hours_by_key: dict[str, dict[str, Any]] = {}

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
        data, err, code = http_get_json(f"{GOOGLE_DAYS_URL}?{urllib.parse.urlencode(q_days)}")
        if code == 429:
            errors.append(f"HTTP 429 Quota exceeded at ({lat},{lon}); aborting remaining Google calls and keeping cached data.")
            return {"days": days_by_date, "hours": hours_by_key}, errors, True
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

    fetch_hourly = os.environ.get("GOOGLE_FETCH_HOURLY", "false").lower()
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
                hdata, herr, hcode = http_get_json(f"{GOOGLE_HOURS_URL}?{urllib.parse.urlencode(q)}")
                if hcode == 429:
                    errors.append(f"HTTP 429 Quota exceeded on hours({lat},{lon})")
                    return {"days": days_by_date, "hours": hours_by_key}, errors, True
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

    return {"days": days_by_date, "hours": hours_by_key}, errors, False


def lookup_google_for_stop(
    g_bundle: dict[str, Any] | None, target_dt: dt.datetime
) -> dict[str, Any] | None:
    if not g_bundle:
        return None
    date_str = target_dt.strftime("%Y-%m-%d")
    nearest_dt = round_to_nearest_hour_dt(target_dt)
    hour_key = nearest_dt.strftime("%Y-%m-%d %H:00")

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
            "matched_window": nearest_dt.strftime("%m/%d %H:00"),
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


def fetch_open_meteo_for_coords(
    lat: float,
    lon: float,
    elevation_m: int | None,
) -> tuple[dict[str, Any], str | None]:
    q: dict[str, Any] = {
        "latitude": f"{lat:.4f}",
        "longitude": f"{lon:.4f}",
        "hourly": "temperature_2m,relative_humidity_2m,precipitation_probability,weather_code,wind_speed_10m",
        "daily": "temperature_2m_min,temperature_2m_max,precipitation_probability_max,weather_code",
        "timezone": "Asia/Taipei",
        "forecast_days": 14,
    }
    if elevation_m is not None:
        q["elevation"] = str(elevation_m)

    data, err, _ = http_get_json(f"{OPEN_METEO_URL}?{urllib.parse.urlencode(q)}", timeout=25)
    if err or not data:
        return {"hours": {}, "days": {}, "elevation": elevation_m}, f"om({lat},{lon}): {err}"

    elev_used = _to_int(data.get("elevation")) if data.get("elevation") is not None else elevation_m
    hours_by_key: dict[str, dict[str, Any]] = {}
    h = data.get("hourly") or {}
    h_times = h.get("time") or []
    h_temps = h.get("temperature_2m") or []
    h_rhs = h.get("relative_humidity_2m") or []
    h_pops = h.get("precipitation_probability") or []
    h_codes = h.get("weather_code") or []
    h_winds = h.get("wind_speed_10m") or []

    for idx, t_str in enumerate(h_times):
        t_val = _to_float(h_temps[idx]) if idx < len(h_temps) else None
        if t_val is None:
            continue
        code_val = _to_int(h_codes[idx]) if idx < len(h_codes) else None
        hours_by_key[t_str] = {
            "temp": t_val,
            "rh": _to_int(h_rhs[idx]) if idx < len(h_rhs) else None,
            "pop": _to_int(h_pops[idx]) if idx < len(h_pops) else None,
            "wind_kmh": _to_float(h_winds[idx]) if idx < len(h_winds) else None,
            "wx": WMO_CODE_ZH.get(code_val, "多雲") if code_val is not None else "—",
            "wmo": code_val,
        }

    days_by_date: dict[str, dict[str, Any]] = {}
    d = data.get("daily") or {}
    d_times = d.get("time") or []
    d_mins = d.get("temperature_2m_min") or []
    d_maxs = d.get("temperature_2m_max") or []
    d_pops = d.get("precipitation_probability_max") or []
    d_codes = d.get("weather_code") or []

    for idx, d_str in enumerate(d_times):
        code_val = _to_int(d_codes[idx]) if idx < len(d_codes) else None
        days_by_date[d_str] = {
            "min_temp": _to_float(d_mins[idx]) if idx < len(d_mins) else None,
            "max_temp": _to_float(d_maxs[idx]) if idx < len(d_maxs) else None,
            "pop": _to_int(d_pops[idx]) if idx < len(d_pops) else None,
            "wx": WMO_CODE_ZH.get(code_val, "多雲") if code_val is not None else "—",
        }

    return {
        "hours": hours_by_key,
        "days": days_by_date,
        "elevation": elev_used,
        "calibrated": elevation_m is not None,
    }, None


def lookup_open_meteo_for_stop(
    om_bundle: dict[str, Any] | None, target_dt: dt.datetime
) -> dict[str, Any] | None:
    if not om_bundle:
        return None
    nearest_dt = round_to_nearest_hour_dt(target_dt)
    hour_key = nearest_dt.strftime("%Y-%m-%dT%H:00")
    h_rec = (om_bundle.get("hours") or {}).get(hour_key)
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
            "matched_window": nearest_dt.strftime("%m/%d %H:00"),
            "elevation_m": om_bundle.get("elevation"),
            "calibrated": bool(om_bundle.get("calibrated")),
        }

    date_str = target_dt.strftime("%Y-%m-%d")
    d_rec = (om_bundle.get("days") or {}).get(date_str)
    if d_rec and (d_rec.get("min_temp") is not None or d_rec.get("max_temp") is not None):
        return {
            "granularity": "daily",
            "temp": None,
            "min_temp": d_rec.get("min_temp"),
            "max_temp": d_rec.get("max_temp"),
            "pop": d_rec.get("pop"),
            "rh": None,
            "wind_kmh": None,
            "wx": d_rec.get("wx"),
            "matched_window": f"{target_dt.strftime('%m/%d')} 全日",
            "elevation_m": om_bundle.get("elevation"),
            "calibrated": bool(om_bundle.get("calibrated")),
        }
    return None


def fmt_temp_display(rec: dict[str, Any]) -> str:
    mn, mx = rec.get("min_temp"), rec.get("max_temp")
    if mn is not None and mx is not None:
        lo, hi = int(round(mn)), int(round(mx))
        return f"{lo}°C" if lo == hi else f"{lo}–{hi}°C"
    if rec.get("temp") is not None:
        return f"{int(round(rec['temp']))}°C"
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
    if any(k in text for k in ("短暫", "小雨", "零星", "毛毛雨")) or (pop is not None and pop >= 30):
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
    if altitude_warning:
        return "red", "無高海拔公開代碼／請參考專頁與海拔校正值"
    if not primary:
        return "red", "尚無即時預報資料"

    wx = primary.get("wx") or "多雲"
    pop = primary.get("pop")
    rh = primary.get("rh")
    low_t = primary.get("min_temp") if primary.get("min_temp") is not None else primary.get("temp")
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


def _parse_cached_temp_to_rec(cached_obj: dict[str, Any]) -> dict[str, Any]:
    t_str = (cached_obj.get("temp") or "").replace("°C", "").strip()
    mn = mx = single = None
    if "–" in t_str:
        parts = t_str.split("–", 1)
        mn, mx = _to_float(parts[0]), _to_float(parts[1])
    elif "-" in t_str and not t_str.startswith("-"):
        parts = t_str.split("-", 1)
        mn, mx = _to_float(parts[0]), _to_float(parts[1])
    else:
        single = _to_float(t_str)
    return {
        "granularity": cached_obj.get("granularity") or "daily",
        "temp": single,
        "min_temp": mn,
        "max_temp": mx,
        "pop": cached_obj.get("pop"),
        "rh": cached_obj.get("rh"),
        "wind_kmh": cached_obj.get("windKmh"),
        "wx": cached_obj.get("wx"),
        "matched_window": cached_obj.get("window"),
        "is_cached": True,
    }


def _parse_cached_cwa_to_rec(cached_obj: dict[str, Any]) -> dict[str, Any]:
    base = _parse_cached_temp_to_rec(cached_obj)
    wind_kmh = cached_obj.get("windKmh")
    base.update(
        {
            "wind_ms": (wind_kmh / 3.6) if wind_kmh is not None else None,
            "location_matched": cached_obj.get("location") or "",
            "dataset_id": cached_obj.get("dataset"),
            "is_special_station": bool(cached_obj.get("isSpecial")),
            "source_label": "中央氣象署 (已過時段保留)",
        }
    )
    return base


def _cwa_rec_to_public(cwa_rec: dict[str, Any]) -> dict[str, Any]:
    wind_kmh = round(cwa_rec["wind_ms"] * 3.6, 1) if cwa_rec.get("wind_ms") is not None else None
    return {
        "temp": fmt_temp_display(cwa_rec),
        "wx": cwa_rec.get("wx"),
        "pop": cwa_rec.get("pop"),
        "rh": cwa_rec.get("rh"),
        "windKmh": wind_kmh,
        "location": cwa_rec.get("location_matched"),
        "window": cwa_rec.get("matched_window"),
        "dataset": cwa_rec.get("dataset_id"),
        "isSpecial": bool(cwa_rec.get("is_special_station")),
    }


def _google_rec_to_public(g_rec: dict[str, Any], cached: bool = False) -> dict[str, Any]:
    return {
        "temp": fmt_temp_display(g_rec),
        "wx": g_rec.get("wx"),
        "pop": g_rec.get("pop"),
        "rh": g_rec.get("rh"),
        "windKmh": round(g_rec["wind_kmh"], 1) if g_rec.get("wind_kmh") is not None else None,
        "window": g_rec.get("matched_window"),
        "granularity": g_rec.get("granularity"),
        "cached": cached,
    }


def _om_rec_to_public(om_rec: dict[str, Any]) -> dict[str, Any]:
    return {
        "temp": fmt_temp_display(om_rec),
        "wx": om_rec.get("wx"),
        "pop": om_rec.get("pop"),
        "rh": om_rec.get("rh"),
        "windKmh": round(om_rec["wind_kmh"], 1) if om_rec.get("wind_kmh") is not None else None,
        "window": om_rec.get("matched_window"),
        "granularity": om_rec.get("granularity"),
        "elevationM": om_rec.get("elevation_m"),
        "calibrated": bool(om_rec.get("calibrated")),
    }


def build_stop_timeline(
    stop: dict[str, Any],
    d_obj: dt.date,
    cwa_key: str,
    cwa_cache: dict[str, list[dict[str, Any]]],
    google_bundle: dict[str, Any] | None,
    old_stop: dict[str, Any] | None,
    om_bundle: dict[str, Any] | None,
    today_tw: dt.date,
) -> dict[str, Any]:
    """為單一站點建立 00:00–23:00 全日時間軸，今日已過時段自動保留先前 CWA 快取。"""
    cwa_slots: list[dict[str, Any]] = []
    covered_cwa_hours: set[int] = set()
    if cwa_key and cwa_cache:
        slot_index: dict[tuple[Any, ...], dict[str, Any]] = {}
        for hr in range(24):
            t_dt = dt.datetime(d_obj.year, d_obj.month, d_obj.day, hr, 0, tzinfo=TZ_TW)
            rec = lookup_cwa_for_stop(cwa_cache, stop, t_dt)
            if not rec:
                continue
            covered_cwa_hours.add(hr)
            pub = _cwa_rec_to_public(rec)
            sig = (pub["dataset"], pub["window"], pub["temp"], pub["wx"], pub["pop"], pub["rh"], pub["windKmh"])
            if sig not in slot_index:
                entry = dict(pub)
                entry["hours"] = [hr]
                slot_index[sig] = entry
                cwa_slots.append(entry)
            else:
                slot_index[sig]["hours"].append(hr)

    if d_obj == today_tw and old_stop:
        old_cwa_tl = (old_stop.get("timeline") or {}).get("cwa") or []
        preserved_slots: list[dict[str, Any]] = []
        for old_slot in old_cwa_tl:
            missing_hrs = [h for h in (old_slot.get("hours") or []) if h not in covered_cwa_hours]
            if missing_hrs:
                cp = dict(old_slot)
                cp["hours"] = missing_hrs
                preserved_slots.append(cp)
                covered_cwa_hours.update(missing_hrs)
        if preserved_slots:
            cwa_slots = preserved_slots + cwa_slots
            cwa_slots.sort(key=lambda s: min(s.get("hours") or [99]))

    google_tl: dict[str, Any] = {"day": None, "night": None, "hours": {}}
    if google_bundle:
        day_dt = dt.datetime(d_obj.year, d_obj.month, d_obj.day, 12, 0, tzinfo=TZ_TW)
        night_dt = dt.datetime(d_obj.year, d_obj.month, d_obj.day, 21, 0, tzinfo=TZ_TW)
        d_rec = lookup_google_for_stop({"days": google_bundle.get("days") or {}, "hours": {}}, day_dt)
        n_rec = lookup_google_for_stop({"days": google_bundle.get("days") or {}, "hours": {}}, night_dt)
        if d_rec:
            google_tl["day"] = _google_rec_to_public(d_rec, cached=False)
        if n_rec:
            google_tl["night"] = _google_rec_to_public(n_rec, cached=False)
        for hr in range(24):
            h_dt = dt.datetime(d_obj.year, d_obj.month, d_obj.day, hr, 0, tzinfo=TZ_TW)
            h_key = h_dt.strftime("%Y-%m-%d %H:00")
            if h_key in (google_bundle.get("hours") or {}):
                h_rec = lookup_google_for_stop(google_bundle, h_dt)
                if h_rec:
                    google_tl["hours"][f"{hr:02d}"] = _google_rec_to_public(h_rec, cached=False)

    if not google_tl["day"] and not google_tl["night"] and old_stop:
        old_g_tl = (old_stop.get("timeline") or {}).get("google")
        if isinstance(old_g_tl, dict) and (old_g_tl.get("day") or old_g_tl.get("night") or old_g_tl.get("hours")):
            for part in ("day", "night"):
                if old_g_tl.get(part):
                    cp = dict(old_g_tl[part])
                    cp["cached"] = True
                    google_tl[part] = cp
            if isinstance(old_g_tl.get("hours"), dict):
                for hk, hv in old_g_tl["hours"].items():
                    cp = dict(hv)
                    cp["cached"] = True
                    google_tl["hours"][hk] = cp
        else:
            old_g = (old_stop.get("comparison") or {}).get("google")
            if old_g:
                cp = dict(old_g)
                cp["cached"] = True
                google_tl["day"] = cp
                google_tl["night"] = cp

    om_hours: dict[str, Any] = {}
    if om_bundle:
        for hr in range(24):
            t_dt = dt.datetime(d_obj.year, d_obj.month, d_obj.day, hr, 0, tzinfo=TZ_TW)
            om_rec = lookup_open_meteo_for_stop(om_bundle, t_dt)
            if om_rec:
                om_hours[f"{hr:02d}"] = _om_rec_to_public(om_rec)

    if not om_hours and old_stop:
        old_om_tl = (old_stop.get("timeline") or {}).get("openMeteo")
        if isinstance(old_om_tl, dict) and old_om_tl:
            om_hours = dict(old_om_tl)

    return {
        "cwa": cwa_slots,
        "openMeteo": om_hours,
        "google": google_tl,
    }


def build_data() -> dict[str, Any]:
    now_tw = dt.datetime.now(TZ_TW)
    today_tw = now_tw.date()
    now_str = now_tw.strftime("%Y-%m-%d %H:%M CST")
    cwa_key = os.environ.get("CWA_API_KEY", "").strip()
    google_key = os.environ.get("GOOGLE_WEATHER_API_KEY", "").strip()
    force_google = os.environ.get("FORCE_GOOGLE", "false").lower() == "true"
    cooldown_hours = float(os.environ.get("GOOGLE_COOLDOWN_HOURS", "10"))

    total_stops = sum(len(d["stops"]) for d in ITINERARY)
    current_trip_dates = [d["date"] for d in ITINERARY]
    baseline_by_id: dict[str, dict[str, Any]] = {}
    baseline_day_summary: dict[str, str] = {}
    old_days_payload: list[dict[str, Any]] | None = None
    prev_updated_at: str | None = None
    prev_cwa_updated_at: str | None = None
    prev_om_updated_at: str | None = None
    prev_google_updated_at: str | None = None
    prev_google_attempt_at: str | None = None
    prev_google_quota_hit = False
    same_itinerary_in_file = False

    if DATA_PATH.exists():
        try:
            old = json.loads(DATA_PATH.read_text(encoding="utf-8"))
            old_dates = [d.get("date") for d in old.get("days", [])]
            same_itinerary_in_file = old_dates == current_trip_dates
            if same_itinerary_in_file:
                old_days_payload = old.get("days")
                prev_updated_at = old.get("updatedAt")
                old_st = old.get("sourcesStatus") or {}
                prev_cwa_updated_at = old_st.get("cwaUpdatedAt")
                prev_om_updated_at = old_st.get("openMeteoUpdatedAt")
                prev_google_updated_at = old_st.get("googleUpdatedAt")
                prev_google_attempt_at = old_st.get("googleLastAttemptAt") or prev_google_updated_at
                prev_google_quota_hit = bool(old_st.get("googleQuotaHit"))
                for d in old.get("days", []):
                    if d.get("date") and d.get("summary"):
                        baseline_day_summary[d["date"]] = d["summary"]
                    for s in d.get("stops", []):
                        baseline_by_id[s["id"]] = s
        except Exception:
            pass

    # 依各氣象來源實際預報天數上限過濾有效抓取目標：
    # - CWA 一週：days_ahead <= 7（涵蓋發布緩衝）
    # - Google 10 天：days_ahead <= 9（0..9 共 10 天，修正原 <= 10 造成提早 1 天每小時空打的 Bug）
    # - Open-Meteo 14 天：days_ahead <= 13（0..13 共 14 天）
    cwa_active_counties: set[str] = set()
    cwa_active_rec_ids: set[str] = set()
    active_google_coord_dates: dict[tuple[float, float], set[dt.date]] = {}
    new_stop_google_coord_dates: dict[tuple[float, float], set[dt.date]] = {}
    active_om_keys: set[tuple[float, float, int | None]] = set()

    for day in ITINERARY:
        d_obj = dt.date.fromisoformat(day["date"])
        days_ahead = (d_obj - today_tw).days
        if days_ahead < 0:
            continue
        for stop in day["stops"]:
            if days_ahead <= 7:
                cwa_active_counties.add(stop["county"])
                for ds_id, _ in stop.get("recreation_lookups") or []:
                    cwa_active_rec_ids.add(ds_id)
            if days_ahead <= 9:
                coord = (round(stop["lat"], 4), round(stop["lon"], 4))
                active_google_coord_dates.setdefault(coord, set()).add(d_obj)
                old_stop = baseline_by_id.get(stop["id"])
                # 僅針對「剛新增的站點」或「剛跨進預報視窗的新日期」進行單點補抓
                if old_stop is None or (old_stop.get("sourceType") == "pending"):
                    new_stop_google_coord_dates.setdefault(coord, set()).add(d_obj)
            if days_ahead <= 13:
                active_om_keys.add((round(stop["lat"], 4), round(stop["lon"], 4), stop.get("elevation_m")))

    any_source_in_window = bool(cwa_active_counties or active_google_coord_dates or active_om_keys)

    # Google 冷卻與 HTTP 429 重置保護（避免每小時排程連撞 429）
    skip_google_cooldown = False
    google_target_coords: dict[tuple[float, float], set[dt.date]] = {}
    google_partial_fill = False

    if google_key and active_google_coord_dates:
        last_reset = last_google_reset_cst(now_tw)
        prev_attempt_dt = parse_cst_stamp(prev_google_attempt_at)
        prev_ok_dt = parse_cst_stamp(prev_google_updated_at)

        if force_google:
            google_target_coords = active_google_coord_dates
        elif prev_google_quota_hit and prev_attempt_dt and prev_attempt_dt >= last_reset:
            skip_google_cooldown = True
        elif prev_ok_dt and (now_tw - prev_ok_dt).total_seconds() < cooldown_hours * 3600:
            if new_stop_google_coord_dates:
                google_target_coords = new_stop_google_coord_dates
                google_partial_fill = True
            else:
                skip_google_cooldown = True
        else:
            google_target_coords = active_google_coord_dates
    elif google_key:
        skip_google_cooldown = True

    cwa_cache: dict[str, list[dict[str, Any]]] = {}
    cwa_errors: list[str] = []
    if cwa_key and cwa_active_counties:
        cwa_cache, cwa_errors = fetch_cwa_all(cwa_key, cwa_active_counties, cwa_active_rec_ids)

    google_cache: dict[tuple[float, float], dict[str, Any]] = {}
    google_errors: list[str] = []
    google_quota_hit = prev_google_quota_hit if skip_google_cooldown else False
    google_fetched_any = False
    google_attempted = False

    if google_key and google_target_coords:
        google_attempted = True
        for (lat, lon), dset in google_target_coords.items():
            bundle, errs, hit_429 = fetch_google_weather_for_coords(google_key, lat, lon, dset, now_tw)
            if bundle.get("days") or bundle.get("hours"):
                google_cache[(lat, lon)] = bundle
                google_fetched_any = True
            google_errors.extend(errs)
            if hit_429:
                google_quota_hit = True
                break

    google_last_attempt_at = now_str if google_attempted else prev_google_attempt_at
    if google_fetched_any and not google_quota_hit:
        google_updated_at = prev_google_updated_at if (google_partial_fill and prev_google_updated_at) else now_str
    else:
        google_updated_at = prev_google_updated_at

    om_cache: dict[tuple[float, float, int | None], dict[str, Any]] = {}
    om_errors: list[str] = []
    for lat, lon, elev_m in sorted(active_om_keys, key=lambda x: (x[0], x[1], x[2] or -1)):
        bundle, err = fetch_open_meteo_for_coords(lat, lon, elev_m)
        if err:
            om_errors.append(err)
        else:
            om_cache[(lat, lon, elev_m)] = bundle

    output_days: list[dict[str, Any]] = []
    cwa_used_count = 0
    cwa_special_count = 0
    cwa_live_hits = 0
    google_used_count = 0
    google_loaded_stops = 0
    om_primary_count = 0
    om_loaded_stops = 0
    om_live_hits = 0
    fallback_used_count = 0

    for day in ITINERARY:
        d_obj = dt.date.fromisoformat(day["date"])
        days_ahead = (d_obj - today_tw).days
        is_past_day = days_ahead < 0
        is_far_future = days_ahead > 13
        day_stops: list[dict[str, Any]] = []

        for stop in day["stops"]:
            old_stop = baseline_by_id.get(stop["id"])

            # 已過期日期：完整凍結保留舊紀錄
            if is_past_day and old_stop:
                preserved = dict(old_stop)
                day_stops.append(preserved)
                st_type = preserved.get("sourceType")
                comp = preserved.get("comparison") or {}
                if st_type == "cwa":
                    cwa_used_count += 1
                    if (comp.get("cwa") or {}).get("isSpecial"):
                        cwa_special_count += 1
                elif st_type == "openmeteo":
                    om_primary_count += 1
                elif st_type == "google":
                    google_used_count += 1
                elif st_type != "pending":
                    fallback_used_count += 1
                if comp.get("openMeteo"):
                    om_loaded_stops += 1
                if comp.get("google"):
                    google_loaded_stops += 1
                continue

            # 距離出發仍超過 14 天（尚未進入任何即時預報視窗）
            if is_far_future:
                open_date_str = (d_obj - dt.timedelta(days=13)).strftime("%m/%d")
                day_stops.append(
                    {
                        "id": stop["id"],
                        "time": stop["time"],
                        "name": stop["name"],
                        "elevation": stop["elevation"],
                        "county": stop["county"],
                        "highAltitude": bool(stop.get("high_altitude")),
                        "fogProne": bool(stop.get("fog_prone")),
                        "windProne": bool(stop.get("wind_prone")),
                        "temp": "尚未發布",
                        "emoji": "🗓️",
                        "risk": "green",
                        "status": f"尚未進入預報期（預計 {open_date_str} 起自動抓取）",
                        "wx": "尚未發布",
                        "pop": None,
                        "rh": None,
                        "windKmh": None,
                        "sourceType": "pending",
                        "sourceBadge": "🗓️ 待進入預報視窗",
                        "sourceRemark": (
                            f"Open-Meteo 最早於出發前 14 天（{(d_obj - dt.timedelta(days=13)).strftime('%m/%d')}）、"
                            f"Google 於前 10 天（{(d_obj - dt.timedelta(days=9)).strftime('%m/%d')}）、"
                            f"中央氣象署於前 7 天（{(d_obj - dt.timedelta(days=6)).strftime('%m/%d')}）起陸續發布預報。"
                        ),
                        "altitudeWarning": False,
                        "terrainNote": stop["terrain_note"],
                        "comparison": {"cwa": None, "openMeteo": None, "google": None},
                        "timeline": {"cwa": [], "openMeteo": {}, "google": {"day": None, "night": None, "hours": {}}},
                    }
                )
                continue

            hh, mm = map(int, stop["time"].split(":"))
            target_dt = dt.datetime(d_obj.year, d_obj.month, d_obj.day, hh, mm, tzinfo=TZ_TW)

            cwa_rec = lookup_cwa_for_stop(cwa_cache, stop, target_dt) if (cwa_key and cwa_cache) else None
            cwa_from_cache = False
            if cwa_rec is not None:
                cwa_live_hits += 1
            elif d_obj == today_tw and target_dt < now_tw and old_stop:
                old_cwa_comp = (old_stop.get("comparison") or {}).get("cwa")
                if old_cwa_comp:
                    cwa_rec = _parse_cached_cwa_to_rec(old_cwa_comp)
                    cwa_from_cache = True

            om_key = (round(stop["lat"], 4), round(stop["lon"], 4), stop.get("elevation_m"))
            om_bundle = om_cache.get(om_key)
            om_rec = lookup_open_meteo_for_stop(om_bundle, target_dt)
            if om_rec is not None:
                om_live_hits += 1
            elif old_stop:
                old_om_comp = (old_stop.get("comparison") or {}).get("openMeteo")
                if old_om_comp:
                    om_rec = _parse_cached_temp_to_rec(old_om_comp)
                    om_rec["elevation_m"] = old_om_comp.get("elevationM")
                    om_rec["calibrated"] = bool(old_om_comp.get("calibrated"))

            coord = (round(stop["lat"], 4), round(stop["lon"], 4))
            g_bundle = google_cache.get(coord)
            google_rec = lookup_google_for_stop(g_bundle, target_dt) if g_bundle else None

            old_google_comp = (old_stop.get("comparison") or {}).get("google") if old_stop else None
            google_from_cache = False
            if google_rec is None and old_google_comp:
                google_rec = _parse_cached_temp_to_rec(old_google_comp)
                google_from_cache = True

            if om_rec is not None:
                om_loaded_stops += 1
            if google_rec is not None:
                google_loaded_stops += 1

            timeline = build_stop_timeline(
                stop, d_obj, cwa_key, cwa_cache, g_bundle, old_stop, om_bundle, today_tw
            )

            altitude_warning = False
            source_type = "baseline"
            source_badge = "📦 基準備份"
            source_remark = "尚無即時預報資料"
            primary_rec: dict[str, Any] | None = None

            if cwa_rec:
                is_special = bool(cwa_rec.get("is_special_station"))
                if is_special:
                    cwa_special_count += 1
                if stop.get("high_altitude") and not is_special:
                    altitude_warning = True
                primary_rec = cwa_rec
                source_type = "cwa"
                cwa_used_count += 1
                source_badge = f"🏛️ {cwa_rec.get('source_label') or '中央氣象署'}"
                extra_parts: list[str] = []
                if om_rec:
                    extra_parts.append(f"Open-Meteo 整點 {fmt_temp_display(om_rec)}（{om_rec.get('matched_window')}）")
                if google_rec:
                    extra_parts.append(f"Google {fmt_temp_display(google_rec)}{'・快取' if google_from_cache else ''}")
                suffix = f"；同步比對：{'／'.join(extra_parts)}" if extra_parts else ""
                cache_tag = "・已過時段保留" if cwa_from_cache else ""
                source_remark = (
                    f"以中央氣象署為主（站點：{cwa_rec['location_matched']}，"
                    f"資料集：{cwa_rec.get('dataset_id')}，時段：{cwa_rec.get('matched_window') or '當日'}{cache_tag}）{suffix}"
                )
                if altitude_warning:
                    source_remark += " ⚠️ 注意：CWA 僅抓到鄉鎮平均網格，請點左側 CWA 專頁或參考 Open-Meteo 實測地形／海拔校正溫度"
            elif om_rec:
                primary_rec = om_rec
                source_type = "openmeteo"
                om_primary_count += 1
                source_badge = "🌍 Open-Meteo・逐時"
                g_txt = f"；Google 參考 {fmt_temp_display(google_rec)}{'・快取' if google_from_cache else ''}" if google_rec else ""
                source_remark = (
                    f"中央氣象署尚未發布該時段，暫以 Open-Meteo 整點預報呈現（時段：{om_rec.get('matched_window')}）{g_txt}"
                )
            elif google_rec:
                if stop.get("high_altitude"):
                    altitude_warning = True
                primary_rec = google_rec
                source_type = "google"
                google_used_count += 1
                g_label = "Google 天氣・逐時" if google_rec["granularity"] == "hourly" else "Google 天氣・每日"
                if google_from_cache:
                    g_label += " (快取)"
                source_badge = f"📍 {g_label}"
                source_remark = (
                    f"中央氣象署與 Open-Meteo 均無該時段即時數據，暫以 Google 天氣呈現（時段：{google_rec.get('matched_window') or '當日'}）"
                )
            else:
                fallback_used_count += 1
                if old_stop:
                    old_copy = dict(old_stop)
                    old_copy["timeline"] = timeline
                    day_stops.append(old_copy)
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
                "cwa": _cwa_rec_to_public(cwa_rec) if cwa_rec else None,
                "openMeteo": _om_rec_to_public(om_rec) if om_rec else None,
                "google": _google_rec_to_public(google_rec, cached=google_from_cache) if google_rec else None,
            }

            day_stops.append(
                {
                    "id": stop["id"],
                    "time": stop["time"],
                    "name": stop["name"],
                    "elevation": stop["elevation"],
                    "county": stop["county"],
                    "highAltitude": bool(stop.get("high_altitude")),
                    "fogProne": bool(stop.get("fog_prone")),
                    "windProne": bool(stop.get("wind_prone")),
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
                    "timeline": timeline,
                }
            )

        if is_past_day and day["date"] in baseline_day_summary:
            day_summary = baseline_day_summary[day["date"]]
        else:
            day_summary = build_day_summary(day_stops, day["summary"])

        output_days.append(
            {
                "date": day["date"],
                "label": day["label"],
                "summary": day_summary,
                "stops": day_stops,
            }
        )

    rec_loaded = {k: len(cwa_cache.get(k, [])) for k in CWA_RECREATION_DATASETS}
    cwa_updated_at = now_str if (cwa_key and cwa_live_hits > 0) else prev_cwa_updated_at
    om_updated_at = now_str if om_live_hits > 0 else prev_om_updated_at

    # 若尚未進入預報期或行程已結束，且站點內容完全沒變動，凍結 updatedAt 以避免無意義空提交
    days_unchanged = (old_days_payload == output_days)
    if not any_source_in_window and same_itinerary_in_file and prev_updated_at and days_unchanged:
        effective_updated_at = prev_updated_at
    else:
        effective_updated_at = now_str

    return {
        "updatedAt": effective_updated_at,
        "priorityRule": "左側一律以中央氣象署（CWA）為主；預設搭配 Open-Meteo（整點＋海拔校正），螢幕打橫自動切換三來源並列（CWA｜Open-Meteo｜Google）。",
        "sourcesStatus": {
            "cwaConfigured": bool(cwa_key),
            "googleConfigured": bool(google_key),
            "cwaUpdatedAt": cwa_updated_at,
            "openMeteoUpdatedAt": om_updated_at,
            "googleUpdatedAt": google_updated_at,
            "googleLastAttemptAt": google_last_attempt_at,
            "googleSkippedByCooldown": skip_google_cooldown,
            "googleQuotaHit": google_quota_hit,
            "cwaRecreationLoaded": rec_loaded,
            "totalStopsCount": total_stops,
            "cwaStopsCount": cwa_used_count,
            "cwaSpecialStopsCount": cwa_special_count,
            "openMeteoStopsCount": om_loaded_stops,
            "openMeteoPrimaryCount": om_primary_count,
            "googleStopsCount": google_used_count,
            "googleLoadedStopsCount": google_loaded_stops,
            "baselineStopsCount": fallback_used_count,
            "cwaErrors": cwa_errors[:5],
            "googleErrors": google_errors[:5],
            "openMeteoErrors": om_errors[:5],
        },
        "days": output_days,
    }


def main() -> int:
    result = build_data()
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATA_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    st = result["sourcesStatus"]
    total = st["totalStopsCount"]
    g_mode = "COOLDOWN_SKIP" if st["googleSkippedByCooldown"] else ("HTTP_429_CACHED" if st["googleQuotaHit"] else "LIVE")
    print(
        f"[update_weather] Keys(CWA={st['cwaConfigured']}, Google={st['googleConfigured']}, GoogleMode={g_mode}) | "
        f"OpenMeteo={st['openMeteoStopsCount']}/{total} | GoogleLoaded={st['googleLoadedStopsCount']}/{total} | "
        f"RecreationLoaded={st['cwaRecreationLoaded']}"
    )
    print(
        f"[update_weather] Updated {DATA_PATH} at {result['updatedAt']} | "
        f"Primary: CWA={st['cwaStopsCount']} (Special={st['cwaSpecialStopsCount']}) "
        f"OpenMeteo={st['openMeteoPrimaryCount']} Google={st['googleStopsCount']} Baseline={st['baselineStopsCount']}"
    )
    if st["cwaErrors"]:
        print(f"[update_weather] CWA warnings: {st['cwaErrors']}", file=sys.stderr)
    if st["googleErrors"]:
        print(f"[update_weather] Google warnings: {st['googleErrors']}", file=sys.stderr)
    if st["openMeteoErrors"]:
        print(f"[update_weather] Open-Meteo warnings: {st['openMeteoErrors']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
