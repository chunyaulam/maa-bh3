# maa-bh3

[English](../README.md) | 繁體中文 | [简体中文](README.zh-CN.md)

基於 **MaaFramework (Python SDK)**、**scrcpy-server** 與 **FastAPI** 的《崩壞3》（國服，`com.miHoYo.enterprise.NGHSoD`）非戰鬥日常與每週任務自動化工具，專為 `redroid` Android 容器設計（支援 `linux/arm64` 及 `linux/amd64`）。

![maa-bh3 Web 控制台](dashboard.png)

---

## 開發進度

| 類別 | 任務 / 模組 | 狀態 | 細節說明 |
| :--- | :--- | :--- | :--- |
| **基礎** | 專案與 OCR 環境 | ✅ 已完成 | `uv` 環境、`maafw`、`ppocr_v4` 中文 OCR 模型、`EncodeToFileAndPull` 截圖 |
| **基礎** | 外置設定檔管理 | ✅ 已完成 | `config.yaml.example`、`.gitignore` 隔離本地設定，無 hardcode 裝置 IP/Port |
| **Pipeline** | `startup` | ✅ 已完成 | 啟動遊戲、領取登入／每日簽到、關閉公告與活動彈窗（已實機驗證） |
| **Pipeline** | `home`（金幣與打工） | ✅ 已完成 | 家園金幣採集、領取打工獎勵並一鍵打工（已實機驗證） |
| **Pipeline** | `material` | ✅ 已完成 | 材料活動一鍵減負（已實機驗證） |
| **Pipeline** | `armada` | ✅ 已完成 | 自動申請並循環提交 `8/8` 次委託回收 ＋ 領取艦團獎池（已實機驗證） |
| **Pipeline** | `claim` 與 `exit` | ✅ 已完成 | 領取作戰任務、`600` 活躍度寶箱、先鋒憑證獎勵、郵件一鍵領取並 `force-stop` 退出（已實機驗證） |
| **Pipeline** | `lite` 與 `home`（遠征） | ✅ 已完成 | 模擬作戰室、每週答題、萬象虛境 `×5`、遠征＋體力藥水補充，並含 `Common_Ensure_Bridge` 復原（已實機驗證） |
| **Pipeline** | `sync` | ✅ 已完成 | 雙模式帳號數據 OCR 同步（流程內 `sync` ＋ 獨立 `--module sync` / 網頁「同步」按鈕，自動切換作戰任務分頁讀取每日歷練與憑證經驗） |
| **測試** | 0% → 100% 冷啟動實測 | 🚧 進行中 | 已完成首次冷啟動實測，待多次穩定性重測與 Docker 容器內實測驗證 |
| **Web UI** | Pico CSS v2 與數據面板 | ✅ 已完成 | 本地離線 `Pico CSS v2` 深色介面、帳號數據面板（含憑證經驗與每日歷練進度條）、模組相對完成時間、Start/Stop、SSE 即時日誌 |
| **Web UI** | 設定、認證與推送通知 | ✅ 已完成 | 右上角語言下拉選單（`English`/`繁體中文`/`简体中文`）、`<dialog>` 設定視窗（位址、每日定時選擇器、Telegram/Bark 推送與後端密鑰遮罩／測試推送）、可選 `web.auth_token` 認證與 Pydantic 驗證 |
| **Web UI** | 網頁畫面串流與遙控 | ✅ 已完成 | 內置 `scrcpy-server 4.0` + `PyAV` MJPEG 串流（預設暫停，任務執行中自動開啟、失敗時保留畫面）、網頁點擊／滑動遙控、Android 返回／主畫面／多工圖示鍵 |
| **部署** | Docker 多架構支援 | ✅ 已完成 | `Dockerfile` 與 `docker-compose.yml`（支援 `linux/arm64` 及 `linux/amd64`），已於 RK3588 (`aarch64`) 實測通過 |

---

## 功能清單

- **啟動與彈窗處理**：啟動遊戲、領取登入與每日簽到獎勵、自動關閉公告與活動宣傳彈窗。
- **一鍵減負**：模擬作戰室（`3/3`）、每週答題（`2/2`）、萬象虛境（`×5`）。
- **家園**：金幣採集、領取打工獎勵並一鍵打工、領取遠征獎勵並沿用上次設定一鍵遠征（體力不足時自動使用體力藥水補充），同時完成「劇情關卡 `3/3`」。
- **材料活動**：執行日常「一鍵減負」。
- **艦團**：自動申請新委託、循環提交全部 `8/8` 次委託回收，並領取艦團獎池。
- **結算領獎與退出**：一鍵領取作戰任務、每日 `600` 活躍度寶箱、已解鎖的先鋒憑證作戰獎勵及郵件附件，完成後自動關閉遊戲進程。
- **帳號數據與同步 (`sync`)**：執行期間自動透過 OCR 擷取體力、水晶、金幣、每日歷練、憑證等級／經驗與本週憑證，亦可透過獨立 `sync` 模式（`--module sync` / 網頁「同步」按鈕）隨時刷新。
- **Telegram / Bark 推送通知**：任務完成或失敗時自動發送對應語言通知與 Emoji 狀態明細（`✅`/`❌`），可於設定視窗切換方式、測試推送（後端自動遮罩密鑰）。
- **離線 Pico CSS v2 Web 控制台**：右上角語言下拉選單（`English` / `繁體中文` / `简体中文`）、內置 `scrcpy-server` 即時串流（預設暫停，任務運行時自動串流、失敗時保留畫面）與 FPS 顯示、網頁點擊／滑動與 Android 導航鍵遙控、模組相對完成時間、SSE 即時日誌、可選 `web.auth_token` 認證及每日時間選擇器排程。

---

## 專案結構

```text
maa-bh3/
├── assets/
│   ├── scrcpy-server           # scrcpy-server v4.0，用於推送至 redroid 進行即時串流
│   └── resource/
│       ├── model/ocr/          # ppocr_v4 中文 OCR 模型 (det.onnx, rec.onnx, keys.txt)
│       └── pipeline/           # MaaFramework JSON 任務流程 (common, startup, lite, home, material, armada, claim, sync)
├── docs/
│   ├── dashboard.png           # Web 控制台截圖
│   ├── README.zh-TW.md         # 繁體中文說明文件
│   └── README.zh-CN.md         # 簡體中文說明文件
├── src/
│   ├── config.py               # YAML 設定檔讀寫
│   ├── notify.py               # Telegram 與 Bark 推送通知（多語言 + Emoji 狀態）
│   ├── stream.py               # scrcpy-server (H.264) + PyAV -> MJPEG 即時串流
│   ├── runner/                 # 自動化任務套件（編排器、設備工作階段、狀態持久化、數據 OCR、CLI）
│   └── web/                    # FastAPI 控制台套件（伺服器、Runtime/SSE、排程器、API 路由、Schema）
├── static/
│   ├── css/app.css             # 自訂儀表板與彈窗樣式
│   ├── js/                     # ES Modules (app.js, i18n.js, api.js, video.js)
│   ├── vendor/                 # 本地離線 Pico CSS v2 與 Alpine.js v3
│   └── index.html              # 宣告式 Alpine.js Web Dashboard（支援英／繁／簡切換）
├── tests/                      # 離線單元測試（unittest）
├── config.yaml.example         # 設定檔範本
├── Dockerfile                  # 多架構 Docker 映像檔（Debian Bookworm + uv + adb）
├── docker-compose.yml          # Docker Compose 服務設定（Port 18333, TZ=Asia/Hong_Kong）
├── LICENSE                     # MIT 授權條款
└── pyproject.toml              # 專案依賴設定（uv 管理）
```

---

## 環境需求

- Python `>= 3.13`
- [`uv`](https://docs.astral.sh/uv/)
- `adb`（Android Debug Bridge）
- 已安裝並登入《崩壞3》國服（`com.miHoYo.enterprise.NGHSoD`）的 `redroid` 實例

---

## 快速開始

### 1. 安裝依賴
```bash
cd maa-bh3
uv sync
```

### 2. 下載 OCR 模型
```bash
mkdir -p assets/resource/model/ocr
curl -fsSL -o assets/resource/model/ocr/det.onnx https://raw.githubusercontent.com/MaaXYZ/MaaCommonAssets/main/OCR/ppocr_v4/zh_cn/det.onnx
curl -fsSL -o assets/resource/model/ocr/rec.onnx https://raw.githubusercontent.com/MaaXYZ/MaaCommonAssets/main/OCR/ppocr_v4/zh_cn/rec.onnx
curl -fsSL -o assets/resource/model/ocr/keys.txt https://raw.githubusercontent.com/MaaXYZ/MaaCommonAssets/main/OCR/ppocr_v4/zh_cn/keys.txt
```

### 3. 設定 `config.yaml`
複製範本並填入你的 `redroid` 位址與 `adb` 路徑：
```bash
cp config.yaml.example config.yaml
```

### 4. 啟動 Web 控制台
```bash
uv run python -m src.web
```
於瀏覽器打開 `http://127.0.0.1:18333` 即可使用。

### 5. CLI 執行（可選）
```bash
# 測試 ADB 連線與截圖
uv run python -m src.test_connection

# 執行全套任務流程
uv run python -m src.runner --all

# 僅執行指定模組
uv run python -m src.runner --module startup
uv run python -m src.runner --modules lite home armada claim
```

可用模組：`startup`、`lite`、`home`、`material`、`armada`、`claim`、`sync`、`exit`。

### 6. Docker 部署（支援 `linux/arm64` 與 `linux/amd64`）
1. 確保已建立 `config.yaml`，並設定 `device.adb_path: "adb"` 及 `web.host: "0.0.0.0"`：
   ```bash
   cp config.yaml.example config.yaml
   ```
2. 建置並啟動容器：
   ```bash
   docker compose up -d --build
   ```
   於瀏覽器打開 `http://<HOST_IP>:18333` 即可使用。（`docker-compose.yml` 預設 `TZ=Asia/Hong_Kong`，配合每日 `0 6 * * *` 排程，並掛載 `./data:/app/data` 持久化狀態與數據。）

---

## 引用與鳴謝

- [Genymobile/scrcpy](https://github.com/Genymobile/scrcpy)（Apache-2.0）— 採用 `assets/scrcpy-server`（`v4.0`）提供低延遲 H.264 畫面串流
- [MaaXYZ/MaaFramework](https://github.com/MaaXYZ/MaaFramework) 與 [MaaXYZ/MaaCommonAssets](https://github.com/MaaXYZ/MaaCommonAssets) — 自動化引擎與 `ppocr_v4` OCR 模型
- [MaaXYZ/MAABH3](https://github.com/MaaXYZ/MAABH3) — 《崩壞3》自動化流程設計參考
- [PyAV](https://github.com/PyAV-Org/PyAV) 與 [FastAPI](https://github.com/fastapi/fastapi)

---

## 授權與免責聲明

- 本專案採用 [MIT License](../LICENSE) 授權。（`assets/scrcpy-server` 採用 Genymobile 之 Apache-2.0 授權。）
- **免責聲明**：本工具僅供個人學習與研究用途，《崩壞3》相關商標與遊戲內容版權均歸米哈遊（miHoYo / HoYoverse）所有。
