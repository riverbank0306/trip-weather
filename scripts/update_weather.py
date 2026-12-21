#!/usr/bin/env python3
"""
2026/12/24 - 12/28 環島天氣自動更新腳本（三來源＋全日24小時時間軸・修正版）
優先順序：
  1. 中央氣象署（CWA）官方預報（完全免費、每次排程皆更新）：
     - 高海拔站點優先比對 CWA 育樂 File API（72小時內優先登山逐3小時 F-B0053-035，再退回國家公園／風景區／森林遊樂區一週專區）
     - 一般鄉鎮比對 CWA 縣市鄉鎮 REST API（3天逐3小時 → 1週鄉鎮預報）
     - 嚴格比對時段區間（StartTime <= target < EndTime），避免跨日誤配前一夜資料
  2. Google 天氣（Google Maps Platform Weather API）：
     - 內建 10 小時冷卻保護與 HTTP 429 快取保留機制，同步輸出當日日間／夜間（及有抓到時的逐時）資料
  3. Open-Meteo（官方免費預報 API，免金鑰，每次排程皆更新）：
     - 輸出全數 24 小時（00:00–23:00）逐時預報，高海拔站點帶入 elevation 參數做海拔降尺度校正
     - 統一採最接近整點規則（分 >= 30 進位下一小時），與前端網頁完全一致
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

CWA_RECREATION_DATASETS = {
    "F-B0053-035": {"gran": "3d", "label": "中央氣象署・登山逐3小時"},
    "F-B0053-033": {"gran": "7d", "label": "中央氣象署・登山一週日夜"},
    "F-B0053-039": {"gran": "7d", "label": "中央氣象署・國家公園一週"},
    "F-B0053-045": {"gran": "7d", "label": "中央氣象署・國家風景區一週"},
    "F-B0053-057": {"gran": "7d", "label": "中央氣象署・森林遊樂區一週"},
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
                "time": "09:30",
                "name": "南山",
                "elevation": "1,200m",
                "elevation_m": 1200,
                "county": "宜蘭縣",
                "townships": ["大同鄉"],
                "lat": 24.4426,
                "lon": 121.3802,
                "high_altitude": True,
                "fog_prone": True,
                "terrain_note": "中海拔迎風山谷易起霧與低溫；CWA Open Data 無原鄉部落公開代碼，請點左側 CWA 專頁或參考 Open-Meteo 1,200m 海拔校正值",
            },
            {
                "id": "d1_lishan",
                "time": "11:00",
                "name": "梨山",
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
                "terrain_note": "高海拔山區；CWA 優先抓取「參山國家風景區(梨山遊客中心)」，Open-Meteo 已指定 1,950m 校正",
            },
            {
                "id": "d1_wuling",
                "time": "13:30",
                "name": "武嶺",
                "elevation": "3,275m",
                "elevation_m": 3275,
                "county": "南投縣",
                "townships": ["仁愛鄉"],
                "recreation_lookups": [
                    ("F-B0053-035", ["合歡山主峰", "合歡山東峰", "合歡山北峰", "合歡山"]),
                    ("F-B0053-033", ["合歡山主峰", "合歡山東峰", "合歡山北峰", "合歡山"]),
                    ("F-B0053-057", ["合歡山國家森林遊樂區", "合歡山"]),
                ],
                "lat": 24.1370,
                "lon": 121.2757,
                "high_altitude": True,
                "fog_prone": True,
                "terrain_note": "高山午後易起霧與強陣風；CWA 優先抓取登山逐3小時／合歡山專區，Open-Meteo 已指定 3,275m 海拔校正",
            },
            {
                "id": "d1_puli",
                "time": "16:30",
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
                "time": "09:00",
                "name": "塔塔加",
                "elevation": "2,610m",
                "elevation_m": 2610,
                "county": "南投縣",
                "townships": ["信義鄉"],
                "recreation_lookups": [
                    ("F-B0053-035", ["塔塔加", "麟趾山", "鹿林山"]),
                    ("F-B0053-039", ["塔塔加遊客中心", "塔塔加"]),
                    ("F-B0053-033", ["塔塔加", "麟趾山", "鹿林山"]),
                ],
                "lat": 23.4875,
                "lon": 120.8886,
                "high_altitude": True,
                "terrain_note": "高海拔鞍部；72小時內優先抓取 CWA 登山逐3小時，其餘時段採用「玉山國家公園塔塔加遊客中心」專區，Open-Meteo 已指定 2,610m 校正",
            },
            {
                "id": "d2_alishan",
                "time": "10:00",
                "name": "阿里山",
                "elevation": "2,200m",
                "elevation_m": 2200,
                "county": "嘉義縣",
                "townships": ["阿里山鄉"],
                "recreation_lookups": [
                    ("F-B0053-035", ["阿里山", "祝山", "大塔山"]),
                    ("F-B0053-057", ["阿里山國家森林遊樂區", "阿里山"]),
                    ("F-B0053-033", ["阿里山", "祝山", "大塔山"]),
                ],
                "lat": 23.5103,
                "lon": 120.8038,
                "high_altitude": True,
                "terrain_note": "72小時內優先抓取 CWA 登山逐3小時，其餘時段採用「阿里山國家森林遊樂區」專區，Open-Meteo 已指定 2,200m 校正",
            },
            {
                "id": "d2_namaxia",
                "time": "14:00",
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


def http_get_text(url: str, timeout: int = 30) -> tuple[str | None, str | None, int | None]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "TaiwanMotoWeatherBot/1.5 (+https://pages.github.com)",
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


def _as_list(val: Any) -> list[Any]:
    if val is None:
        return []
    return val if isinstance(val, list) else [val]


def _to_float(v: Any) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        # 處理 CWA 風速偶爾出現 ">= 11" 或 "<= 1" 等格式
        m = re.search(r"-?\d+(?:\.\d+)?", s)
        return float(m.group(0)) if m else None


def _to_int(v: Any) -> int | None:
    f = _to_float(v)
    return int(round(f)) if f is not None else None


def _nearest_hour_dt(target_dt: dt.datetime) -> dt.datetime:
    """與前端一致：分鐘 >= 30 進位至下一小時（最高 23:00），確保前後端整點完全同步。"""
    hr = min(23, target_dt.hour + 1) if target_dt.minute >= 30 else target_dt.hour
    return target_dt.replace(hour=hr, minute=0, second=0, microsecond=0)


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

    has_interval_element = False
    matched_interval_element = False

    def find_best_slot(time_list: list[dict[str, Any]]) -> dict[str, Any] | None:
        nonlocal has_interval_element, matched_interval_element
        best_slot = None
        best_diff = None
        for t in time_list:
            if not isinstance(t, dict):
                continue
            start_s = t.get("StartTime") or t.get("startTime")
            end_s = t.get("EndTime") or t.get("endTime")
            data_s = t.get("DataTime") or t.get("dataTime")

            if start_s and end_s:
                has_interval_element = True
                s_dt = parse_iso(start_s)
                e_dt = parse_iso(end_s)
                if not s_dt or not e_dt:
                    continue
                # 嚴格比對目標時間落在預報區間內，杜絕前一夜資料跨日誤配到隔天中午
                if s_dt <= target_dt < e_dt:
                    matched_interval_element = True
                    return t
            elif data_s:
                d_dt = parse_iso(data_s)
                if not d_dt:
                    continue
                diff = abs((d_dt - target_dt).total_seconds())
                if granularity == "3d":
                    max_gap = 5400  # 逐3小時最大半距 1.5 小時
                else:
                    if d_dt.date() != target_date:
                        continue
                    max_gap = 6 * 3600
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
        elif "降雨機率" in ename or ename in ("PoP", "PoP3h", "PoP6h", "PoP12h"):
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

    # 若此資料集含區間欄位（如天氣現象／降雨機率），但目標時間不在任何區間內，代表已超出該資料集預報範圍，不採用殘缺邊界值
    if has_interval_element and not matched_interval_element:
        return None
    if parsed["temp"] is None and parsed["min_temp"] is None and parsed["max_temp"] is None:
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


def fetch_cwa_all(api_key: str) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    cache: dict[str, list[dict[str, Any]]] = {}
    errors: list[str] = []

    for ds in COUNTY_DATASETS.values():
        for ds_id in (ds["3d"], ds["7d"]):
            url = f"{CWA_REST_BASE}/{ds_id}?Authorization={urllib.parse.quote(api_key)}&format=JSON"
            data, err, _ = http_get_json(url)
            if err or not data:
                errors.append(f"{ds_id}: {err}")
                continue
            cache[ds_id] = normalize_cwa_locations(data)

    for ds_id in CWA_RECREATION_DATASETS:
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
    nearest_dt = _nearest_hour_dt(target_dt)
    hour_key = nearest_dt.strftime("%Y-%m-%d %H:00")

    h_rec = (g_bundle.get("hours") or {}).get(hour_key) or (g_bundle.get("hours") or {}).get(target_dt.strftime("%Y-%m-%d %H:00"))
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
    nearest_dt = _nearest_hour_dt(target_dt)
    hour_key = nearest_dt.strftime("%Y-%m-%dT%H:00")
    floor_key = target_dt.strftime("%Y-%m-%dT%H:00")
    h_rec = (om_bundle.get("hours") or {}).get(hour_key)
    used_dt = nearest_dt
    if not (h_rec and h_rec.get("temp") is not None):
        h_rec = (om
