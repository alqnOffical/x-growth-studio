# 𝕏 Growth Studio (X-Growth Studio)

<div align="center">

[![Release](https://img.shields.io/github/v/release/alqnOffical/x-growth-studio?color=1d9bf0&label=Release&style=flat-square)](https://github.com/alqnOffical/x-growth-studio/releases)
[![Python Version](https://img.shields.io/badge/Python-3.9%2B-blue?style=flat-square&logo=python)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-00ba7c?style=flat-square)](LICENSE)
[![Security Audited](https://img.shields.io/badge/Security-Local%20CDP%20%7C%20Zero%20Telemetry-1d9bf0?style=flat-square)](SECURITY.md)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey?style=flat-square)]()

**下一代 𝕏 (Twitter) 创作者自动化增长工作台与 AI 社交智能引擎**  
*Next-Generation Creator Growth Automation Studio & Cognitive Engagement Engine for 𝕏 (Twitter)*

[English](#english) | [中文说明](#中文说明) | [快速上手 / Quick Start](#快速上手--quick-start) | [安全架构 / Security](#安全与隐私承诺--security--privacy) | [下载 / Downloads](#官方发行版下载--downloads)

</div>

---

<a name="中文说明"></a>
## 🇨🇳 中文说明

### 什么是 𝕏 Growth Studio？

**𝕏 Growth Studio** 是一款专为 𝕏 (Twitter) 内容创作者、独立开发者、跨境品牌及出海创业者打造的开源增长中台。它完美复刻 𝕏 官方原生深色（Lights Out）美学，通过 **本地浏览器 CDP (Chrome DevTools Protocol) 驱动** 与 **双引擎智能推理（本地离线启发式 + 顶尖 LLM API 混合加权）**，实现高情商时间线抢评、爆款原创排程、主帖评论深度承接、KOL 前排狙击以及病毒式钩子库生成。

不同于市面上常见的盗号机器人或网页爬虫，𝕏 Growth Studio 严格遵循**零远端账户外发原则**，所有的 CDP 会话均只在你的本机 `127.0.0.1` 环回接口通信，你的 Cookie、Token 和推特凭据永不接触任何第三方服务器。

---

### 核心核心功能亮点

1. **⚡ 实时时间线抢评 (Timeline Engagement)**：
   - 自动扫描主页为你推荐时间线，深入原帖研判网友评论风向与共识，自动生成符合语境且自然高情商的接话回复。
   - 毫秒级防重过滤（内置去重数据库与指纹索引），杜绝重复回复同一条推文。
2. **🎯 增长实验室 PRO (Growth Lab PRO)**：
   - **KOL 前排狙击手**：锁定赛道顶级大 V，在发帖黄金 30 秒内秒级研判并抢占高赞前排评论席，持续被动收割千万级曝光。
   - **爆款钩子库 (Viral Hook Vault)**：精选 6 大高转化内容架构（反常识反直觉、0到1复盘、神级工具清单、认知突破等），一键激活灵感。
   - **语气人设克隆 (Voice Persona Cloner)**：随心切换“极客架构师”、“商业出海者”、“幽默毒舌观察家”、“温暖成长同路人”等专属行文风格。
   - **爆款追评漏斗 (Auto-Plug Funnel)**：主帖点赞/阅读突破阈值时，自动追加转化评论引流至个人主页或产品 Landing Page。
3. **✍️ 原创发帖工作台 (Post Studio)**：
   - 拟人化自然打字流模拟（随机打字节奏与标点停顿），彻底规避传统机器人粘帖特征。
   - 支持多任务并发队列，智能消费草稿与 AI 自动构思混合推进。
4. **💬 主帖与通知评论双向承接 (Profile & Mentions Engagement)**：
   - 专攻博主自己发表的原创主帖，自动深度回复每位粉丝与路人的互动，大幅提升推文互动率（Engagement Rate）与算法推流权重。
5. **⏰ 智能防冲突排程中心 (Automated Scheduler)**：
   - 支持每天固定时刻（如 09:15 早高峰、20:00 晚间黄金档）与周期性循环执行，独占互斥锁保障任务平稳交替。
6. **🔒 企业级安全金库 (AES-256 Vault)**：
   - 支持 DeepSeek 官方、OpenAI、Claude、通义千问 (Qwen)、硅基流动 (SiliconFlow)、Google Gemini 等主流 API，所有密钥经 PBKDF2 + AES-256-GCM 高度本地加密存储。
   - 默认开启高并发 WAL 模式（`PRAGMA journal_mode = WAL`），支持十万级历史记录秒级检索无锁冲突。

---

<a name="english"></a>
## 🌐 English

### What is 𝕏 Growth Studio?

**𝕏 Growth Studio** is a privacy-first, open-source automation studio and AI-powered growth stack built specifically for 𝕏 (Twitter) creators, indie hackers, and global businesses. Designed with an authentic 𝕏-native dark interface, it connects directly to your local browser via **Chrome DevTools Protocol (CDP)**, enabling automated timeline engagement, autonomous original posting, thread response management, viral hook generation, and KOL sniper tactics.

Unlike traditional suspicious cloud SaaS tools, 𝕏 Growth Studio adheres strictly to **Zero Account Telemetry**. Automation commands are executed locally on loopback `127.0.0.1`, guaranteeing that your account sessions, cookies, and tokens **never touch external servers**.

### Key Highlights

- **Local CDP Direct Automation**: Operates within your existing verified AdsPower / Chrome profile with human-like interactions, typing rhythms, and randomized micro-delays.
- **Dual Reasoning Engine**: Seamlessly combines ultra-fast local heuristic rules with state-of-the-art LLM APIs (DeepSeek-V3/R1, OpenAI GPT-4o, Claude 3.5 Sonnet, Qwen 2.5, Gemini 1.5).
- **Growth Lab PRO Suite**:
  - *KOL Front-Row Sniper*: Automatically detects new posts from targeted niche authorities and places high-value comments within seconds.
  - *Viral Hook Vault*: Pre-configured templates based on top-performing organic frameworks.
  - *Persona Cloner*: Customize tone, style, and persona to match your exact online voice.
  - *Auto-Plug Funnel*: Automatically appends conversion links or product pitches when a post achieves viral momentum.
- **Concurrency & High-Throughput**: Powered by SQLite in Write-Ahead Logging (WAL) mode with busy timeout handling, easily scaling beyond 100,000+ deduplicated tweets without database locks.
- **Master Password & Encrypted Vault**: Multi-provider API keys are protected locally using military-grade AES-256 and PBKDF2 password derivation.

---

<a name="官方发行版下载--downloads"></a>
## 📦 官方发行版下载 / Downloads

| 版本 / Version | 架构 / Arch | 下载方式 / Link | 校验信息 / Verification |
| :--- | :--- | :--- | :--- |
| **Windows Portable x64** | Windows 10/11 64-bit | [GitHub Releases](https://github.com/alqnOffical/x-growth-studio/releases) | 随 Release 附带 `SHA256SUMS.txt` |
| **Python Wheel / Source** | Cross-platform | `pip install x_growth_studio` | Python 3.9+ |

---

<a name="快速上手--quick-start"></a>
## 🚀 快速上手 / Quick Start

### 方式 1: 直接运行源码 (最透明、可审计 / Recommended)

```bash
# 1. 克隆仓库
git clone https://github.com/alqnOffical/x-growth-studio.git
cd x-growth-studio

# 2. 安装依赖
pip install -r requirements.txt
playwright install chromium

# 3. 配置环境变量 (可选，首次启动有可视化引导)
cp .env.example .env

# 4. 启动控制台 (默认端口: 8899，避免占用 8765)
python app.py
```

在任意浏览器中打开：**`http://127.0.0.1:8899`**

若希望使用原生桌面控制面板，可直接运行：
```bash
python launcher.py
```

---

### 方式 2: Windows 免安装绿色包 (Portable Release)

1. 前往 [Releases](https://github.com/alqnOffical/x-growth-studio/releases) 下载最新的 `x-growth-studio-windows-x64.zip`。
2. 解压到任意英文字符路径。
3. 双击运行 `Launch-Studio.bat` 即可一键拉起桌面控制器与本地后台服务。

---

## ⚙️ 环境变量与端口配置 / Configuration

可复制 `.env.example` 为 `.env` 并按需自定义：

```ini
# 服务端口 (默认 8899，支持通过 PORT 任意指定)
PORT=8899
HOST=127.0.0.1

# AdsPower 浏览器本地 API 设置 (在 AdsPower 设置中开启)
ADSPOWER_API_BASE=http://127.0.0.1:50325
ADSPOWER_API_KEY=
ADSPOWER_PROFILE_ID=

# 你的 𝕏 用户名 (用于跳过自身推文，防自我套娃)
X_SELF_HANDLE=@YourHandle

# 主控密码 (首次进入控制台防他人操作，建议修改)
MASTER_PASSWORD=YourSecurePassword123!
```

---

<a name="安全与隐私承诺--security--privacy"></a>
## 🛡️ 安全与隐私承诺 / Security & Privacy

我们深知社交账号对个人创作者和企业品牌的极高价值：
1. **绝无账号中继传输**：本软件不设任何远端收集服务器，账号 Cookie、代理 IP、会话 Token 仅存储在你的本机环境。
2. **纯本地 CDP 驱动**：仅连接本地已启动的指纹浏览器调试端口，完全模拟人工浏览和键鼠交互。
3. **开源透明，自由审计**：所有代码公开在 GitHub 上，不含任何加壳混淆、后门或恶意逻辑。完整安全威胁模型与披露政策请参阅 [SECURITY.md](SECURITY.md)。

---

## 🏗️ 目录架构 / Project Structure

```
x-growth-studio/
├── core/
│   ├── config.py             # 核心配置与服务常量 (默认端口: 8899)
│   ├── db.py                 # SQLite 高并发 WAL 存储层 (防锁库与秒级去重)
│   ├── security.py           # PBKDF2 + AES-256 金库加解密算法
│   ├── thinker.py            # 双引擎智能推理器 (本地启发式 + 顶尖 LLM API)
│   ├── worker.py             # 时间线自动巡航与高赞抢评引擎
│   ├── post_worker.py        # 原创推文撰写与自然打字排程引擎
│   ├── profile_worker.py     # 主帖评论承接与博主互动引擎
│   ├── notification_worker.py# 艾特提及与互动通知响应引擎
│   ├── schedule_manager.py   # 互斥排程管理系统 (防并发冲突)
│   └── limitation_detector.py# 智能风控与防限流探测器
├── ui/
│   ├── index.html            # 官方 𝕏 Lights Out 原生质感单页应用
│   └── assets/               # 矢量资源与高清图标
├── app.py                    # RESTful API 后台网关与路由
├── launcher.py               # Tkinter 原生跨平台桌面控制器
├── requirements.txt          # Python 运行时依赖列表
├── pyproject.toml            # 标准 PEP 621 打包构建元数据
├── LICENSE                   # MIT 开源授权协议
└── README.md                 # 项目中英官方全景说明
```

---

## 📜 授权与免责声明 / License & Disclaimer

- **License**: 本项目采用 [MIT License](LICENSE) 开源协议，欢迎 Star、Fork 与贡献代码。
- **Disclaimer**: 本项目仅供技术研究、个人账号效率管理及自动化学习交流使用。使用者应自行遵守各平台服务条款及相关法律法规。
