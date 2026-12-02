# maa-bh3

English | [繁體中文](README.zh-TW.md) | [简体中文](README.zh-CN.md)

Honkai Impact 3rd (CN server, `com.miHoYo.enterprise.NGHSoD`) non-combat daily & weekly task automation tool powered by **MaaFramework (Python SDK)** and **ADB**, designed for `redroid` Android containers (supports both `linux/arm64` and `linux/amd64`).

---

## Development Progress

| Category | Task / Module | Status | Details |
| :--- | :--- | :--- | :--- |
| **Core** | Project & OCR Setup | ✅ Done | `uv` environment, `maafw`, `ppocr_v4` Chinese OCR models, `EncodeToFileAndPull` screencap |
| **Core** | Externalized Config | ✅ Done | `config.yaml.example`, `.gitignore`, no hardcoded device IP/Port |
| **Pipeline** | `startup` | ✅ Done | Launch game, claim login/check-in rewards, close announcements & event banners (verified) |
| **Pipeline** | `home` (Coins & Errands) | ✅ Done | Collect Home coins, claim & dispatch Home errands (verified) |
| **Pipeline** | `material` | ✅ Done | Material Events One-Click LITE (verified) |
| **Pipeline** | `armada` | ✅ Done | Auto-request & submit `8/8` Recycling Commissions + claim Armada Pool (verified) |
| **Pipeline** | `claim` & `exit` | ✅ Done | Claim BP tasks, `600` activity chests, unlocked Pioneer BP rewards, `force-stop` exit (verified) |
| **Pipeline** | `lite` & `home` (Expedition) | 🚧 In Progress | Implemented (`Sim Battle`, `Weekly Quiz`, `Universal Mirage ×5`, `Expedition + Stamina Refill`); needs fast-skip tuning when already cleared |
| **Testing** | 0% → 100% Cold-Start Run | ⬜ Planned | Full end-to-end verification after daily 04:00 reset |
| **Web UI** | FastAPI Dashboard & SSE | ⬜ Planned | Task checklist, live status badges, Start/Stop, real-time log stream, cron scheduler |
| **Web UI** | Live Screen & Remote Control | ⬜ Planned | Built-in MJPEG live stream (default ON, with pause/resume toggle) + web tap/swipe control |
| **Deploy** | Docker Multi-Arch | ⬜ Planned | `Dockerfile` & `docker-compose.yml` supporting `linux/arm64` and `linux/amd64` |

---

## Features

- **Startup & Popups**: Launches the game, claims login & daily check-in rewards, and closes announcements and event banners.
- **One-Click LITE (一键减负)**: Sim Battle (`3/3`), Weekly Quiz (`2/2`), and Universal Mirage (`×5`).
- **Home (家园)**: Collects Home coins, claims & dispatches errands, claims & re-dispatches expeditions (with automatic stamina potion refill), clearing Story Stages (`3/3`).
- **Material Events (材料活动)**: Runs daily LITE sweep.
- **Armada (舰团)**: Requests new commissions if needed, submits all `8/8` Recycling Commissions, and claims the Armada Pool.
- **Reward Claim & Exit**: Claims all completed Battle Pass tasks, daily `600` activity chests, unlocked Pioneer BP rewards, and force-stops the game.

---

## Requirements

- Python `>= 3.13`
- [`uv`](https://docs.astral.sh/uv/)
- `adb` (Android Debug Bridge)
- A `redroid` instance with Honkai Impact 3rd CN (`com.miHoYo.enterprise.NGHSoD`) installed and logged in

---

## Quick Start

### 1. Install dependencies
```bash
cd maa-bh3
uv sync
```

### 2. Download OCR models
```bash
mkdir -p assets/resource/model/ocr
curl -fsSL -o assets/resource/model/ocr/det.onnx https://raw.githubusercontent.com/MaaXYZ/MaaCommonAssets/main/OCR/ppocr_v4/zh_cn/det.onnx
curl -fsSL -o assets/resource/model/ocr/rec.onnx https://raw.githubusercontent.com/MaaXYZ/MaaCommonAssets/main/OCR/ppocr_v4/zh_cn/rec.onnx
curl -fsSL -o assets/resource/model/ocr/keys.txt https://raw.githubusercontent.com/MaaXYZ/MaaCommonAssets/main/OCR/ppocr_v4/zh_cn/keys.txt
```

### 3. Configure `config.yaml`
Copy the sample config and set your `redroid` address and `adb` path:
```bash
cp config.yaml.example config.yaml
```

### 4. Run
```bash
# Test ADB connection and screencap
uv run python -m src.test_connection

# Run the full pipeline sequence
uv run python -m src.runner --all

# Run specific modules
uv run python -m src.runner --module startup
uv run python -m src.runner --modules lite home armada claim
```

Available modules: `startup`, `lite`, `home`, `material`, `armada`, `claim`, `exit`.
