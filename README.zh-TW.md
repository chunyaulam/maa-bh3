# maa-bh3

[English](README.md) | 繁體中文 | [简体中文](README.zh-CN.md)

基於 **MaaFramework (Python SDK)** 與 **ADB** 的《崩壞3》（國服，`com.miHoYo.enterprise.NGHSoD`）非戰鬥日常與每週任務自動化工具，專為 `redroid` Android 容器設計（支援 `linux/arm64` 及 `linux/amd64`）。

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
| **Pipeline** | `claim` 與 `exit` | ✅ 已完成 | 領取作戰任務、`600` 活躍度寶箱、先鋒憑證獎勵並 `force-stop` 退出（已實機驗證） |
| **Pipeline** | `lite` 與 `home`（遠征） | 🚧 進行中 | 已實作（模擬作戰室、每週答題、萬象虛境 `×5`、遠征＋體力藥水補充）；需補齊「當日已清」快速跳過判定 |
| **測試** | 0% → 100% 冷啟動實測 | ⬜ 未完成 | 待每日 04:00 刷新後進行完整全自動實機驗證 |
| **Web UI** | FastAPI Dashboard 與排程 | ⬜ 未完成 | 任務勾選與狀態徽章、Start/Stop、SSE 即時日誌、APScheduler 定時排程 |
| **Web UI** | 網頁畫面串流與遙控 | ⬜ 未完成 | 內置 MJPEG 串流（預設開啟，支援暫停／繼續）＋ 網頁點擊／滑動遙控 |
| **部署** | Docker 多架構支援 | ⬜ 未完成 | 支援 `linux/arm64` 與 `linux/amd64` 的 `Dockerfile` 與 `docker-compose.yml` |

---

## 功能清單

- **啟動與彈窗處理**：啟動遊戲、領取登入與每日簽到獎勵、自動關閉公告與活動宣傳彈窗。
- **一鍵減負**：模擬作戰室（`3/3`）、每週答題（`2/2`）、萬象虛境（`×5`）。
- **家園**：金幣採集、領取打工獎勵並一鍵打工、領取遠征獎勵並沿用上次設定一鍵遠征（體力不足時自動使用體力藥水補充），同時完成「劇情關卡 `3/3`」。
- **材料活動**：執行日常「一鍵減負」。
- **艦團**：自動申請新委託、循環提交全部 `8/8` 次委託回收，並領取艦團獎池。
- **結算領獎與退出**：一鍵領取作戰任務、每日 `600` 活躍度寶箱、已解鎖的先鋒憑證作戰獎勵，完成後自動關閉遊戲進程。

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

### 4. 執行
```bash
# 測試 ADB 連線與截圖
uv run python -m src.test_connection

# 執行全套任務流程
uv run python -m src.runner --all

# 僅執行指定模組
uv run python -m src.runner --module startup
uv run python -m src.runner --modules lite home armada claim
```

可用模組：`startup`、`lite`、`home`、`material`、`armada`、`claim`、`exit`。
