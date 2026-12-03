# maa-bh3

[English](../README.md) | [繁體中文](README.zh-TW.md) | 简体中文

基于 **MaaFramework (Python SDK)**、**scrcpy-server** 与 **FastAPI** 的《崩坏3》（国服，`com.miHoYo.enterprise.NGHSoD`）非战斗日常与每周任务自动化工具，专为 `redroid` Android 容器设计（支持 `linux/arm64` 及 `linux/amd64`）。

![maa-bh3 Web 控制台](dashboard.png)

---

## 开发进度

| 类别 | 任务 / 模块 | 状态 | 细节说明 |
| :--- | :--- | :--- | :--- |
| **基础** | 项目与 OCR 环境 | ✅ 已完成 | `uv` 环境、`maafw`、`ppocr_v4` 中文 OCR 模型、`EncodeToFileAndPull` 截图 |
| **基础** | 外置配置文件管理 | ✅ 已完成 | `config.yaml.example`、`.gitignore` 隔离本地配置，无 hardcode 设备 IP/Port |
| **Pipeline** | `startup` | ✅ 已完成 | 启动游戏、领取登录／每日签到、关闭公告与活动弹窗（已实机验证） |
| **Pipeline** | `home`（金币与打工） | ✅ 已完成 | 家园金币采集、领取打工奖励并一键打工（已实机验证） |
| **Pipeline** | `material` | ✅ 已完成 | 材料活动一键减负（已实机验证） |
| **Pipeline** | `armada` | ✅ 已完成 | 自动申请并循环提交 `8/8` 次委托回收 ＋ 领取舰团奖池（已实机验证） |
| **Pipeline** | `claim` 与 `exit` | ✅ 已完成 | 领取作战任务、`600` 活跃度宝箱、先锋凭证奖励、邮件一键领取并 `force-stop` 退出（已实机验证） |
| **Pipeline** | `lite` 与 `home`（远征） | ✅ 已完成 | 模拟作战室、每周答题、万象虚境 `×5`、远征＋体力药水补充，并含 `Common_Ensure_Bridge` 恢复（已实机验证） |
| **Pipeline** | `sync` | ✅ 已完成 | 双模式账号数据 OCR 同步（流程内 `sync` ＋ 独立 `--module sync` / 网页“同步”按钮，自动切换作战任务分页读取每日历练与凭证经验） |
| **测试** | 0% → 100% 冷启动实测 | 🚧 进行中 | 已完成首次冷启动实测，待多次稳定性重测与 Docker 容器内实测验证 |
| **Web UI** | Pico CSS v2 与数据面板 | ✅ 已完成 | 本地离线 `Pico CSS v2` 深色界面、账号数据面板（含凭证经验与每日历练进度条）、模块相对完成时间、Start/Stop、SSE 实时日志 |
| **Web UI** | 设置、认证与推送通知 | ✅ 已完成 | 右上角语言下拉菜单（`English`/`繁體中文`/`简体中文`）、`<dialog>` 设置弹窗（地址、每日定时选择器、Telegram/Bark 推送与后端密钥遮罩／测试推送）、可选 `web.auth_token` 认证与 Pydantic 校验 |
| **Web UI** | 网页画面串流与遥控 | ✅ 已完成 | 内置 `scrcpy-server 4.0` + `PyAV` MJPEG 串流（默认暂停，任务运行中自动开启、失败时保留画面）、网页点击／滑动遥控、Android 返回／主画面／多任务图标键 |
| **部署** | Docker 多架构支持 | ✅ 已完成 | `Dockerfile` 与 `docker-compose.yml`（支持 `linux/arm64` 及 `linux/amd64`），已于 RK3588 (`aarch64`) 实测通过 |

---

## 功能清单

- **启动与弹窗处理**：启动游戏、领取登录与每日签到奖励、自动关闭公告与活动宣传弹窗。
- **一键减负**：模拟作战室（`3/3`）、每周答题（`2/2`）、万象虚境（`×5`）。
- **家园**：金币采集、领取打工奖励并一键打工、领取远征奖励并沿用上次设置一键远征（体力不足时自动使用体力药水补充），同时完成“剧情关卡 `3/3`”。
- **材料活动**：执行日常“一键减负”。
- **舰团**：自动申请新委托、循环提交全部 `8/8` 次委托回收，并领取舰团奖池。
- **结算领奖与退出**：一键领取作战任务、每日 `600` 活跃度宝箱、已解锁的先锋凭证作战奖励及邮件附件，完成后自动关闭游戏进程。
- **账号数据与同步 (`sync`)**：执行期间自动通过 OCR 抓取体力、水晶、金币、每日历练、凭证等级／经验与本周凭证，也可通过独立 `sync` 模式（`--module sync` / 网页“同步”按钮）随时刷新。
- **Telegram / Bark 推送通知**：任务完成或失败时自动发送对应语言通知与 Emoji 状态明细（`✅`/`❌`），可在设置弹窗切换方式、测试推送（后端自动遮罩密钥）。
- **离线 Pico CSS v2 Web 控制台**：右上角语言下拉菜单（`English` / `繁體中文` / `简体中文`）、内置 `scrcpy-server` 实时串流（默认暂停，任务运行时自动串流、失败时保留画面）与 FPS 显示、网页点击／滑动与 Android 导航键遥控、模块相对完成时间、SSE 实时日志、可选 `web.auth_token` 认证及每日时间选择器排程。

---

## 项目结构

```text
maa-bh3/
├── assets/
│   ├── scrcpy-server           # scrcpy-server v4.0，用于推送至 redroid 进行实时串流
│   └── resource/
│       ├── model/ocr/          # ppocr_v4 中文 OCR 模型 (det.onnx, rec.onnx, keys.txt)
│       └── pipeline/           # MaaFramework JSON 任务流程 (common, startup, lite, home, material, armada, claim, sync)
├── docs/
│   ├── dashboard.png           # Web 控制台截图
│   ├── README.zh-TW.md         # 繁体中文说明文档
│   └── README.zh-CN.md         # 简体中文说明文档
├── src/
│   ├── config.py               # YAML 配置文件读写
│   ├── notify.py               # Telegram 与 Bark 推送通知（多语言 + Emoji 状态）
│   ├── stream.py               # scrcpy-server (H.264) + PyAV -> MJPEG 实时串流
│   ├── runner/                 # 自动化任务包（编排器、设备会话、状态持久化、数据 OCR、CLI）
│   └── web/                    # FastAPI 控制台包（服务器、Runtime/SSE、调度器、API 路由、Schema）
├── static/
│   ├── css/app.css             # 自定义仪表板与弹窗样式
│   ├── js/                     # ES Modules (app.js, i18n.js, api.js, video.js)
│   ├── vendor/                 # 本地离线 Pico CSS v2 与 Alpine.js v3
│   └── index.html              # 声明式 Alpine.js Web Dashboard（支持英／繁／简切换）
├── tests/                      # 离线单元测试（unittest）
├── config.yaml.example         # 配置文件模板
├── Dockerfile                  # 多架构 Docker 镜像（Debian Bookworm + uv + adb）
├── docker-compose.yml          # Docker Compose 服务配置（Port 18333, TZ=Asia/Hong_Kong）
├── LICENSE                     # MIT 授权条款
└── pyproject.toml              # 项目依赖配置（uv 管理）
```

---

## 环境需求

- Python `>= 3.13`
- [`uv`](https://docs.astral.sh/uv/)
- `adb`（Android Debug Bridge）
- 已安装并登录《崩坏3》国服（`com.miHoYo.enterprise.NGHSoD`）的 `redroid` 实例

---

## 快速开始

### 1. 安装依赖
```bash
cd maa-bh3
uv sync
```

### 2. 下载 OCR 模型
```bash
mkdir -p assets/resource/model/ocr
curl -fsSL -o assets/resource/model/ocr/det.onnx https://raw.githubusercontent.com/MaaXYZ/MaaCommonAssets/main/OCR/ppocr_v4/zh_cn/det.onnx
curl -fsSL -o assets/resource/model/ocr/rec.onnx https://raw.githubusercontent.com/MaaXYZ/MaaCommonAssets/main/OCR/ppocr_v4/zh_cn/rec.onnx
curl -fsSL -o assets/resource/model/ocr/keys.txt https://raw.githubusercontent.com/MaaXYZ/MaaCommonAssets/main/OCR/ppocr_v4/zh_cn/keys.txt
```

### 3. 配置 `config.yaml`
复制模板并填入你的 `redroid` 地址与 `adb` 路径：
```bash
cp config.yaml.example config.yaml
```

### 4. 启动 Web 控制台
```bash
uv run python -m src.web
```
在浏览器打开 `http://127.0.0.1:18333` 即可使用。

### 5. CLI 运行（可选）
```bash
# 测试 ADB 连接与截图
uv run python -m src.test_connection

# 运行全套任务流程
uv run python -m src.runner --all

# 仅运行指定模块
uv run python -m src.runner --module startup
uv run python -m src.runner --modules lite home armada claim
```

可用模块：`startup`、`lite`、`home`、`material`、`armada`、`claim`、`sync`、`exit`。

### 6. Docker 部署（支持 `linux/arm64` 与 `linux/amd64`）
1. 确保已创建 `config.yaml`，并设置 `device.adb_path: "adb"` 及 `web.host: "0.0.0.0"`：
   ```bash
   cp config.yaml.example config.yaml
   ```
2. 构建并启动容器：
   ```bash
   docker compose up -d --build
   ```
   在浏览器打开 `http://<HOST_IP>:18333` 即可使用。（`docker-compose.yml` 默认 `TZ=Asia/Hong_Kong`，配合每日 `0 6 * * *` 排程，并挂载 `./data:/app/data` 持久化状态与数据。）

---

## 引用与鸣谢

- [Genymobile/scrcpy](https://github.com/Genymobile/scrcpy)（Apache-2.0）— 采用 `assets/scrcpy-server`（`v4.0`）提供低延迟 H.264 画面串流
- [MaaXYZ/MaaFramework](https://github.com/MaaXYZ/MaaFramework) 与 [MaaXYZ/MaaCommonAssets](https://github.com/MaaXYZ/MaaCommonAssets) — 自动化引擎与 `ppocr_v4` OCR 模型
- [MaaXYZ/MAABH3](https://github.com/MaaXYZ/MAABH3) — 《崩坏3》自动化流程设计参考
- [PyAV](https://github.com/PyAV-Org/PyAV) 与 [FastAPI](https://github.com/fastapi/fastapi)

---

## 授权与免责声明

- 本项目采用 [MIT License](../LICENSE) 授权。（`assets/scrcpy-server` 采用 Genymobile 的 Apache-2.0 授权。）
- **免责声明**：本工具仅供个人学习与研究用途，《崩坏3》相关商标与游戏内容版权均归米哈游（miHoYo / HoYoverse）所有。
