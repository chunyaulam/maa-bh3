# maa-bh3

English | [繁體中文](docs/README.zh-TW.md) | [简体中文](docs/README.zh-CN.md)

Honkai Impact 3rd (CN server, `com.miHoYo.enterprise.NGHSoD`) non-combat daily & weekly task automation tool powered by **MaaFramework (Python SDK)**, **scrcpy-server**, and **FastAPI**, designed for `redroid` Android containers (supports both `linux/arm64` and `linux/amd64`).

![maa-bh3 Web Dashboard](docs/dashboard.png)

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
| **Pipeline** | `claim` & `exit` | ✅ Done | Claim BP tasks, `600` activity chests, unlocked Pioneer BP rewards, one-click Mail rewards, `force-stop` exit (verified) |
| **Pipeline** | `lite` & `home` (Expedition) | ✅ Done | `Sim Battle`, `Weekly Quiz`, `Universal Mirage ×5`, `Expedition + Stamina Refill` with `Common_Ensure_Bridge` recovery (verified) |
| **Pipeline** | `sync` | ✅ Done | Dual-mode account stats OCR sync (in-pipeline `sync` + standalone `--module sync` / UI Sync button; auto-selects Combat Tasks tab for Daily Activity & BP XP) |
| **Testing** | 0% → 100% Cold-Start Run | 🚧 In Progress | Initial cold-start pass verified; pending additional repeated runs and Docker container verification |
| **Web UI** | Pico CSS v2 & Account Stats | ✅ Done | Offline `Pico CSS v2` dark theme, Account Stats panel (with BP XP & Daily Activity bars), Module checklist with relative completion time, Start/Stop, SSE live logs |
| **Web UI** | Settings, Auth & Notifications | ✅ Done | Top-right language dropdown (`English`/`繁體中文`/`简体中文`), `<dialog>` Settings (device address, daily time picker, Telegram/Bark push with server-masked secrets & Test Push), optional `web.auth_token` & Pydantic validation |
| **Web UI** | Live Screen & Remote Control | ✅ Done | Built-in `scrcpy-server 4.0` + `PyAV` MJPEG live stream (paused by default; auto-resumes during runs and stays open on failure), web tap/swipe control, Android Back/Home/Recents icon keys |
| **Deploy** | Docker Multi-Arch | ✅ Done | `Dockerfile` & `docker-compose.yml` (`linux/arm64` & `linux/amd64`), verified on RK3588 (`aarch64`) |

---

## Features

- **Startup & Popups**: Launches the game, claims login & daily check-in rewards, and closes announcements and event banners.
- **One-Click LITE (一键减负)**: Sim Battle (`3/3`), Weekly Quiz (`2/2`), and Universal Mirage (`×5`).
- **Home (家园)**: Collects Home coins, claims & dispatches errands, claims & re-dispatches expeditions (with automatic stamina potion refill), clearing Story Stages (`3/3`).
- **Material Events (材料活动)**: Runs daily LITE sweep.
- **Armada (舰团)**: Requests new commissions if needed, submits all `8/8` Recycling Commissions, and claims the Armada Pool.
- **Reward Claim & Exit**: Claims all completed Battle Pass tasks, daily `600` activity chests, unlocked Pioneer BP rewards, and one-click Mail rewards, then force-stops the game.
- **Account Stats & Sync (`sync`)**: Automatically extracts Stamina, Crystals, Coins, Daily Activity, BP Level/XP, and Weekly BP via OCR during runs, or on-demand via the standalone `sync` mode (`--module sync` / Web UI Sync button).
- **Telegram / Bark Notifications**: Sends localized completion and failure summaries with emoji module statuses (`✅`/`❌`), configurable (with server-side secret masking) and testable from the Settings dialog.
- **Offline Pico CSS v2 Web Dashboard**: Top-right language dropdown (`English` / `繁體中文` / `简体中文`), `scrcpy-server` live screen stream (paused by default; auto-streams during tasks and stays open on failure), FPS counter, interactive click/swipe & Android navigation buttons, relative last-completed times per module, SSE live logs, optional `web.auth_token`, and daily time-picker scheduling.

---

## Project Structure

```text
maa-bh3/
├── assets/
│   ├── scrcpy-server           # scrcpy-server v4.0 binary pushed to redroid for live streaming
│   └── resource/
│       ├── model/ocr/          # ppocr_v4 Chinese OCR models (det.onnx, rec.onnx, keys.txt)
│       └── pipeline/           # MaaFramework JSON pipelines (common, startup, lite, home, material, armada, claim, sync)
├── docs/
│   ├── dashboard.png           # Web Dashboard screenshot
│   ├── README.zh-TW.md         # Traditional Chinese README
│   └── README.zh-CN.md         # Simplified Chinese README
├── src/
│   ├── config.py               # YAML config loader/saver
│   ├── notify.py               # Telegram & Bark push notifications (i18n + emoji status)
│   ├── stream.py               # scrcpy-server (H.264) + PyAV -> MJPEG live streamer
│   ├── runner/                 # Automation package (orchestrator, device session, state, stats OCR, CLI)
│   └── web/                    # FastAPI dashboard package (server, runtime/SSE, scheduler, routes, schemas)
├── static/
│   ├── css/app.css             # Custom dashboard & dialog styles
│   ├── js/                     # ES Modules (app.js, i18n.js, api.js, video.js)
│   ├── vendor/                 # Local offline Pico CSS v2 & Alpine.js v3
│   └── index.html              # Declarative Alpine.js Web Dashboard UI (en / zh-TW / zh-CN)
├── tests/                      # Offline unit tests (unittest)
├── config.yaml.example         # Sample configuration file
├── Dockerfile                  # Multi-arch Docker image (Debian Bookworm + uv + adb)
├── docker-compose.yml          # Docker Compose service (port 18333, TZ=Asia/Hong_Kong)
├── LICENSE                     # MIT License
└── pyproject.toml              # Project dependencies (managed by uv)
```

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

### 4. Run Web Dashboard
```bash
uv run python -m src.web
```
Open `http://127.0.0.1:18333` in your browser.

### 5. CLI Usage (Optional)
```bash
# Test ADB connection and screencap
uv run python -m src.test_connection

# Run the full pipeline sequence
uv run python -m src.runner --all

# Run specific modules
uv run python -m src.runner --module startup
uv run python -m src.runner --modules lite home armada claim
```

Available modules: `startup`, `lite`, `home`, `material`, `armada`, `claim`, `sync`, `exit`.

### 6. Docker Deployment (`linux/arm64` & `linux/amd64`)
1. Make sure `config.yaml` exists and sets `device.adb_path: "adb"` and `web.host: "0.0.0.0"`:
   ```bash
   cp config.yaml.example config.yaml
   ```
2. Build and start with Docker Compose:
   ```bash
   docker compose up -d --build
   ```
   Open `http://<HOST_IP>:18333` in your browser. (`TZ` in `docker-compose.yml` defaults to `Asia/Hong_Kong` for the `0 6 * * *` daily schedule, and `./data:/app/data` persists runtime stats & last-run timestamps.)

---

## Acknowledgements

- [Genymobile/scrcpy](https://github.com/Genymobile/scrcpy) (Apache-2.0) — `assets/scrcpy-server` (`v4.0`) used for low-latency H.264 screen streaming
- [MaaXYZ/MaaFramework](https://github.com/MaaXYZ/MaaFramework) & [MaaXYZ/MaaCommonAssets](https://github.com/MaaXYZ/MaaCommonAssets) — automation engine and `ppocr_v4` OCR models
- [MaaXYZ/MAABH3](https://github.com/MaaXYZ/MAABH3) — Honkai Impact 3rd pipeline design reference
- [PyAV](https://github.com/PyAV-Org/PyAV) & [FastAPI](https://github.com/fastapi/fastapi)

---

## License & Disclaimer

- This project is licensed under the [MIT License](LICENSE). (`assets/scrcpy-server` is distributed under the Apache-2.0 License by Genymobile.)
- **Disclaimer**: This tool is for personal and educational use only. *Honkai Impact 3rd* trademarks and game assets belong to miHoYo / HoYoverse.
