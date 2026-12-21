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
                "lat": 25
