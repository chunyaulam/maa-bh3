# maa-bh3

[English](README.md) | [繁體中文](README.zh-TW.md) | 简体中文

基于 **MaaFramework (Python SDK)** 与 **ADB** 的《崩坏3》（国服，`com.miHoYo.enterprise.NGHSoD`）非战斗日常与每周任务自动化工具，专为 `redroid` Android 容器设计（支持 `linux/arm64` 及 `linux/amd64`）。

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
| **Pipeline** | `claim` 与 `exit` | ✅ 已完成 | 领取作战任务、`600` 活跃度宝箱、先锋凭证奖励并 `force-stop` 退出（已实机验证） |
| **Pipeline** | `lite` 与 `home`（远征） | 🚧 进行中 | 已实现（模拟作战室、每周答题、万象虚境 `×5`、远征＋体力药水补充）；需补齐“当日已清”快速跳过判定 |
| **测试** | 0% → 100% 冷启动实测 | ⬜ 未完成 | 待每日 04:00 刷新后进行完整全自动实机验证 |
| **Web UI** | FastAPI Dashboard 与排程 | ⬜ 未完成 | 任务勾选与状态徽章、Start/Stop、SSE 实时日志、APScheduler 定时排程 |
| **Web UI** | 网页画面串流与遥控 | ⬜ 未完成 | 内置 MJPEG 串流（默认开启，支持暂停／继续）＋ 网页点击／滑动遥控 |
| **部署** | Docker 多架构支持 | ⬜ 未完成 | 支持 `linux/arm64` 与 `linux/amd64` 的 `Dockerfile` 与 `docker-compose.yml` |

---

## 功能清单

- **启动与弹窗处理**：启动游戏、领取登录与每日签到奖励、自动关闭公告与活动宣传弹窗。
- **一键减负**：模拟作战室（`3/3`）、每周答题（`2/2`）、万象虚境（`×5`）。
- **家园**：金币采集、领取打工奖励并一键打工、领取远征奖励并沿用上次设置一键远征（体力不足时自动使用体力药水补充），同时完成“剧情关卡 `3/3`”。
- **材料活动**：执行日常“一键减负”。
- **舰团**：自动申请新委托、循环提交全部 `8/8` 次委托回收，并领取舰团奖池。
- **结算领奖与退出**：一键领取作战任务、每日 `600` 活跃度宝箱、已解锁的先锋凭证作战奖励，完成后自动关闭游戏进程。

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

### 4. 运行
```bash
# 测试 ADB 连接与截图
uv run python -m src.test_connection

# 运行全套任务流程
uv run python -m src.runner --all

# 仅运行指定模块
uv run python -m src.runner --module startup
uv run python -m src.runner --modules lite home armada claim
```

可用模块：`startup`、`lite`、`home`、`material`、`armada`、`claim`、`exit`。
