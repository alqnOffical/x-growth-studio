# X-Growth Studio

<div align="center">

[![Version](https://img.shields.io/badge/Version-v1.5.1-1d9bf0?style=flat-square)](https://github.com/alqnOffical/x-growth-studio/releases/tag/v1.5.1)
[![Website](https://img.shields.io/badge/Website-alqn.cc.cd-00ba7c?style=flat-square)](https://alqn.cc.cd/)
[![Python Version](https://img.shields.io/badge/Python-3.10%2B-blue?style=flat-square&logo=python)](https://www.python.org/)
[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-red?style=flat-square)](LICENSE)
[![Security](https://img.shields.io/badge/Security-Local%20CDP%20%7C%20Zero%20Telemetry-1d9bf0?style=flat-square)](SECURITY.md)

**装在自己电脑里的 X 增长工作台 · 当前文档对应版本：`v1.5.1`**  
*Local-First X (Twitter) Growth Workbench · Documentation Version: **`v1.5.1`***

[官网 / Website](https://alqn.cc.cd/) · [中文说明](#中文说明) · [English](#english) · [下载 v1.5.1 / Downloads](#官方发行版下载--downloads) · [反馈 / Feedback](mailto:public@alqn.cc.cd)

</div>

---

<a name="中文说明"></a>
## 🇨🇳 中文说明（v1.5.1）

### 什么是 X-Growth Studio？

**X-Growth Studio** 是一款 100% 运行在你自己电脑本地（`127.0.0.1`）的开源 X 增长工作台。  
不交账号密码、不上传 Cookie，直接通过 **本地浏览器 CDP** 接管你常用的 **Chrome / Edge**（免 AdsPower，零月费）或 **AdsPower** 多账号环境，完成时间线抢评、26 套赛道原创发帖、评论区承接、KOL 前排狙击与离线配图 OCR 识别。

---

### 核心功能亮点

1. **免 AdsPower，一键直连本机 Chrome / Edge（v1.4.0+ / v1.5.1 修复增强）**：
   - 个人单号直接复用本机浏览器调试端口（默认 `9222`），自动附带 `--remote-allow-origins=*`，支持已有端口复用与 `127.0.0.1` / `localhost` 双地址探测；
   - 多账号运营可随时切换为 **AdsPower** 指纹浏览器模式，网页端与桌面端设置实时同步。
2. **离线 RapidOCR + 上下文理解**：
   - 内置 `rapidocr_onnxruntime` 与 3 个本地 ONNX 识别模型（延迟加载，不拖慢启动），配图里的文字、截图对话无需额外付费识图 API 即可本地提取，并结合原帖与热评生成回复。
3. **时间线抢评 + 26 套高流量原创发帖赛道**：
   - 覆盖带结果的 AI 实测、真实搞钱复盘、强观点时事评论、反差段子、清单合集等 26 套赛道模板，支持定时队列与拟人打字节奏。
4. **Growth Lab 增长实验室（PRO）**：
   - **KOL 前排狙击**：盯住目标大 V 最新动态，黄金时间窗口快速抢占高赞前排评论位；
   - **主帖评论承接 & 通知互动**：自动巡检自己发出推文的评论区并及时回复；
   - **限流自动降频**：检测到 X 异常或限流提示立即暂停冷却，优先保护账号权重。
5. **SQLite WAL 并发防重 + 本地加密金库**：
   - 开启 `PRAGMA journal_mode = WAL` 与 30s 锁超时，多任务并发也不会重复回复同一条推文；
   - 大模型 API Key（OpenAI / DeepSeek / Claude / Gemini / 兼容中转）经主密码 PBKDF2 + AES-256 本地加密存储。

---

<a name="english"></a>
## 🌐 English (v1.5.1)

### What is X-Growth Studio?

**X-Growth Studio** is a privacy-first, open-source X (Twitter) growth workbench that runs 100% locally on `127.0.0.1`.  
Zero cloud cookies and zero third-party relays. Connect directly to your local **Chrome / Edge** via CDP (no AdsPower required) or switch to **AdsPower** multi-profile mode for context-aware timeline replies, 26 content tracks, offline RapidOCR image reading, thread reply catching, and KOL early sniping.

### Key Capabilities

- **Direct Local Chrome / Edge CDP (No AdsPower Required)**: One-click debug browser launch with `--remote-allow-origins=*`, active port reuse, and `127.0.0.1` / `localhost` probing; seamless switching to AdsPower profiles anytime.
- **Zero-Dependency Windows Portable Build (`v1.5.0+`)**: Bundles `X-Growth-Studio.exe` with an in-process server, offline `rapidocr_onnxruntime` ONNX models, and High-DPI desktop controller—no Python installation needed.
- **26 Curated Post Tracks & Growth Lab**: Built-in templates for real benchmarks, build logs, strong takes, lists, KOL sniper monitoring, and auto-cooldown protection.
- **SQLite WAL Concurrency & AES-256 Vault**: Concurrent tasks never double-reply to the same post; LLM API keys are encrypted locally with your master password.

---

<a name="官方发行版下载--downloads"></a>
## 📦 官方发行版下载 / Downloads (`v1.5.1`)

| 版本 / Version | 适用环境 / Platform | 下载方式 / Link | 说明 / Notes |
| :--- | :--- | :--- | :--- |
| **v1.5.1 Portable x64** | Windows 10/11 64-bit（免 Python） | [官网直下](https://alqn.cc.cd/download) · [GitHub Release](https://github.com/alqnOffical/x-growth-studio/releases/tag/v1.5.1) | 整合 `X-Growth-Studio.exe`、`_internal/`、`core/`、`ui/` 与源码文档 |
| **From Source** | Windows / macOS / Linux | `git clone` | Python 3.10+ |

---

<a name="快速上手--quick-start"></a>
## 🚀 快速上手 / Quick Start

### 方式 1：Windows 免依赖绿色版（推荐 / No Python Required）

1. 前往 [官网下载](https://alqn.cc.cd/download) 或 [GitHub Release v1.5.1](https://github.com/alqnOffical/x-growth-studio/releases/tag/v1.5.1) 下载 `X-Growth-Studio-v1.5.1-windows-x64.zip`。
2. 解压到任意英文路径，文件夹内已整合好 `X-Growth-Studio.exe`、`_internal/`、`core/`、`ui/` 与完整文档。
3. 双击根目录 **`X-Growth-Studio.exe`**：
   - 自动拉起本地引擎（默认 `http://127.0.0.1:8899`，端口冲突时自动顺延）；
   - 自动以独立桌面窗口打开控制台，也可在桌面控制中心直接修改端口、切换直连 Chrome / AdsPower 或点击「启动调试 Chrome」。

### 方式 2：从源码运行（开发者 / Cross-Platform）

```bash
# 1. 克隆仓库
git clone https://github.com/alqnOffical/x-growth-studio.git
cd x-growth-studio

# 2. 安装依赖（已包含 playwright 与 rapidocr-onnxruntime）
pip install -r requirements.txt

# 3. 启动网页控制台 (默认端口 8899) 或桌面控制中心
python app.py
# 或运行桌面控制中心:
python launcher.py
```

在浏览器打开 **`http://127.0.0.1:8899`** 即可使用（若仅直连本机 Chrome / Edge / AdsPower，无需额外执行 `playwright install chromium`）。

---

<a name="安全与隐私承诺--security--privacy"></a>
## 🛡️ 安全与隐私承诺 / Security & Privacy

1. **零账号数据上传**：没有任何远端遥测或授权服务器，Cookie、代理配置与账号会话完全留在你自己的电脑中。
2. **纯本地回环运行**：所有请求与浏览器控制只在 `127.0.0.1` 本地执行；调用大模型时仅发送公开推文文本给你自选的 API 服务商。
3. **开源可审计**：完整安全说明请参阅 [SECURITY.md](SECURITY.md)。

---

## 🏗️ 目录架构 / Project Structure (`v1.5.1`)

```
x-growth-studio/
├── core/
│   ├── browser_connector.py  # 统一浏览器接入 (直连 Chrome CDP / AdsPower)
│   ├── vision.py             # 离线 RapidOCR + 多模态视觉融合
│   ├── db.py                 # SQLite WAL 并发防重存储层
│   ├── security.py           # PBKDF2 + AES-256 本地密钥加密
│   ├── thinker.py            # 本地启发式 + LLM API 双引擎推理
│   ├── worker.py             # 时间线抢评引擎
│   ├── post_worker.py        # 原创推文撰写与队列发布引擎
│   ├── profile_worker.py     # 主帖评论承接引擎
│   ├── notification_worker.py# 艾特与互动通知响应引擎
│   ├── schedule_manager.py   # 定时排程管理器
│   ├── limitation_detector.py# 限流与风控探测器
│   └── config.py             # 打包资源路径与数据路径适配 (默认端口 8899)
├── ui/
│   ├── index.html            # 本地控制台单页前端
│   └── assets/               # 图标与静态资源
├── app.py                    # RESTful API 与本地 Web 服务
├── launcher.py               # High-DPI 桌面控制中心 (支持直接改端口/接入模式)
├── requirements.txt          # Python 依赖列表
├── LICENSE                   # MITNC-1.1 (MIT + No Capture) 开源协议
└── README.md                 # 项目说明 (v1.5.1)
```

---

## 📜 授权与联系 / License & Feedback

- **License**: [MITNC-1.1 (MIT + No Capture License)](LICENSE)
- **Website**: [https://alqn.cc.cd/](https://alqn.cc.cd/)
- **Feedback**: [public@alqn.cc.cd](mailto:public@alqn.cc.cd) / [GitHub Issues](https://github.com/alqnOffical/x-growth-studio/issues)
- **Disclaimer**: 本项目仅供技术研究、个人账号效率管理与学习交流使用，请遵守所在平台的服务条款及相关法律法规。
