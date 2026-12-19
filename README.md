# ⛰️ 切地瓜環島即時天氣看板（GitHub Pages 版）

專為手機直式螢幕設計的 2026/12/24–12/28 環島天氣看板，提供**永久固定分享網址**並由 **GitHub Actions 每 3 小時自動更新**。

## 資料優先順序與備註規則
1. **中央氣象署（CWA）官方預報優先**：
   - 高山路段（武嶺、塔塔加、阿里山）優先比對 CWA 登山預報（`F-B0053-035` 三天逐 3 小時、`F-B0053-033` 一週日夜）。
   - 一般路段優先比對 CWA 縣市鄉鎮三天逐 3 小時預報（`F-D0047-001/021/029/033/037/041/061/065/069/073`），次之為一週鄉鎮預報（`F-D0047-003/023/031/035/039/043/063/067/071/075`）。
   - 凡以 CWA 呈現之站點，卡片右上角會標註 `🏛️ 中央氣象署`，展開詳情可檢視「以中央氣象署為主」備註及 Google 天氣比對值。
2. **Google 天氣（Google Maps Platform Weather API）作為備援與先行來源**：
   - 當 CWA 尚未發布該日期／時段時，自動顯示 Google 天氣（`forecast/days:lookup` 及 72 小時內 `forecast/hours:lookup`），並標註 `📍 Google 天氣`。
   - 一旦時間進入 CWA 官方發布範圍（例如 12/21–12/22），排程會自動切換為以 CWA 為主。
3. **高海拔防誤導警語**：
   - 南山（1,200m）、梨山（1,950m）、武嶺（3,275m）、塔塔加（2,610m）若未比對到 CWA 官方登山站點，會強制保留 `⚠️` 與 🔴 警示，避免平地或偏高網格誤導。

## 快速部署步驟（GitHub 網頁版）
1. 建立新的公開 Repository（例如 `moto-weather-2026`）。
2. 上傳 `index.html`、`data/weather.json`、`scripts/update_weather.py`。
3. 透過網頁版「Add file → Create new file」建立 `.github/workflows/update-weather.yml` 並貼上排程檔案內容（GitHub 網頁拖曳上傳不直接允許 `.github/workflows/` 路徑）。
4. 至 `Settings → Secrets and variables → Actions → New repository secret` 新增兩組金鑰（皆不會暴露在前端網頁）：
   - `CWA_API_KEY`：至 [中央氣象署氣象資料開放平臺](https://opendata.cwa.gov.tw/) 免費註冊取得授權碼。
   - `GOOGLE_WEATHER_API_KEY`：至 Google Cloud Console 啟用 `Weather API`（每月 10,000 次免費額度；或使用免信用卡 Maps Demo Key）。
5. 至 `Settings → Pages`，將 Source 設為 `Deploy from a branch`，Branch 選 `main`、資料夾選 `/ (root)`，按 Save。
6. 約 1 分鐘後即可取得固定網址：`https://<你的帳號>.github.io/<倉庫名稱>/`。
7. 至 `Actions` 分頁點選 `Auto Update Taiwan Moto Weather` → `Run workflow`，即可立即測試首次自動更新。
