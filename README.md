# DeepTutor · 哔哩哔哩字幕助手

[![Status: v0.2.0](https://img.shields.io/badge/status-v0.2.0-fb7299)](#)
[![License: MIT](https://img.shields.io/badge/license-MIT-2f81f7)](./LICENSE)
[![Python: 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab)](./pyproject.toml)

一个本地优先的 [DeepTutor](https://github.com/HKUDS/DeepTutor) 第三方插件：在 DeepTutor 里扫一次哔哩哔哩二维码，把 B 站视频已有的时间轴字幕保存成 Markdown 和原始逐句时间轴，再默认导入「沉浸式阅读」的**原生定时媒体**工作区——内嵌 B 站播放器、可点击定位的时间轴和 AI 伴读放在同一个页面里。

> 只读取平台已经提供的字幕轨道。**不下载音视频、不做语音识别、不读取画面/幻灯片/烧录硬字幕、不绕过会员或 DRM。** 如果某个视频没有任何可见的字幕轨道，插件会明确告诉你，而不是伪造字幕。

## 功能

- **在 DeepTutor 内扫码登录**：使用 B 站官方网页扫码流程，不索取密码，不导出/读取你浏览器里的 Cookie。
- **解析课程和分P**：支持 `BV…` 号、`bilibili.com/video/…` 链接、`b23.tv` / `bili2233.cn` 短链和链接中的 `?p=`。
- **保存已有字幕与原始时间轴**：按中文人工 / 中文 AI / 英文 / 其他语言的顺序选择轨道；同时保存便于阅读和全文检索的 Markdown，以及带秒级起止时间的 `cues.json`。
- **批量处理、可续跑**：默认处理全部分P；每次最多工作约 42 秒，剩余分P会列在结果里，再让助手继续即可。重复处理会跳过已保存的字幕，`force=true` 可重新拉取。
- **导入原生定时媒体（默认）**：调用 DeepTutor 自己的 `ReadingStore.ingest_units(render_mode="video", unit="segment")` 和 `ReadingCatalogStore.upsert_material(source_kind="bilibili")`，按视频建立/复用 `B站原生播放｜<视频标题>` 工作区。每个分P是一个原生视频资料，带逐句时间引用，可使用内嵌播放器、资源目录、字幕搜索和阅读伴读。
- **兼容纯文本模式**：`import_to_library(mode="text")` 仍可把 Markdown 课文导入旧式 `B站课程｜…` 工作区，适合旧缓存或不需要播放器的场景；默认不创建这种重复的纯文本副本。
- **无额外服务或模型 API Key**：只需要 DeepTutor 1.7.7+ 和网络访问 B 站；二维码在本机生成，没有遥测、广告或付费模型调用。

## 工作原理

```text
你在 DeepTutor 对话里提出需求
        │
        ▼
managed plugin worker（独立 venv，只有 segno）
  ├─ 官方 B 站扫码 / 播放器字幕接口
  ├─ 保存带时间戳的 Markdown 和原始 cues.json 到插件数据目录
  └─ 调用 DeepTutor 自带的 .venv Python 运行 host_import.py
             │
             ▼
ReadingStore.ingest_units(render_mode="video", unit="segment")
→ ReadingCatalogStore.upsert_material(source_kind="bilibili")
             │
             ▼
「沉浸式阅读」里的 B站原生播放工作区 → 内嵌播放器 + 时间轴 + 阅读伴读
```

- 插件由 DeepTutor 插件管理器以独立虚拟环境运行，不把第三方依赖装入宿主 Python。
- 登录 Cookie 只保存在 DeepTutor 运行目录的插件私有数据目录；不写仓库、不写日志、不返回给模型。状态接口只返回是否登录、昵称等非敏感信息。
- 导入程序在宿主环境执行，复用 DeepTutor 的阅读书库存储逻辑，所以刷新后课程工作区仍在。
- 自动迁移只涉及导入方式：**不会修改 DeepTutor 本身，也不会自动改写旧的纯文本工作区**。升级后可按[使用](#3-开始伴读)里的方法把已下载课程再次用默认原生模式导入。

## 环境要求

| 项目 | 要求 |
| --- | --- |
| DeepTutor | `>=1.7.7,<2`；当前在 **DeepTutor 1.7.7 / Windows 11 / Python 3.14** 上验证 |
| Python | 插件包声明 `>=3.11`；不需要改宿主的 Python 依赖 |
| 网络 | 可访问 `passport.bilibili.com`、`api.bilibili.com` 及 B 站字幕 CDN（`*.hdslb.com`） |
| 账号 | 你自己的 B 站账号；能正常看到目标视频的字幕才可抽取 |

> 目前端到端实测在 Windows 上完成。代码使用 `pathlib` 和跨平台 venv 布局，macOS/Linux 理论上可用，但尚未在这些平台发布实测报告。

## 安装

从本仓库的 [Releases](https://github.com/FurinaEsE/deeptutor-bilibili-subtitles/releases) 下载最新的 `.whl`。下面以 Windows 和 DeepTutor 装在 `D:\Program Files\DeepTutor` 为例：

```powershell
$dt = 'D:\Program Files\DeepTutor'
$wheel = 'C:\Downloads\deeptutor_bilibili_subtitles-0.2.0-py3-none-any.whl'

# 1) 安装到 DeepTutor 的隔离插件环境（建议先关闭正在运行的 DeepTutor Web）
& "$dt\.venv\Scripts\deeptutor.exe" plugin install $wheel

# 2) 审阅并批准清单声明的权限
& "$dt\.venv\Scripts\deeptutor.exe" plugin approve io.github.furinaese.bilibili-subtitles

# 3) 启用插件
& "$dt\.venv\Scripts\deeptutor.exe" plugin enable io.github.furinaese.bilibili-subtitles

# 4) 重新启动 DeepTutor，使工具、路由和页面重新加载
```

安装前可以先核对 Release 附带的 SHA-256，并把它传给 `plugin install --sha256 <hex>`。macOS/Linux 把 `deeptutor.exe` 换成 `.venv/bin/deeptutor`，`$dt` 换成对应安装目录即可。

查看是否安装成功：

```powershell
& "$dt\.venv\Scripts\deeptutor.exe" plugin state
& "$dt\.venv\Scripts\deeptutor.exe" plugin info io.github.furinaese.bilibili-subtitles
```

## 使用

### 1. 登录 B 站

在 DeepTutor 对话里说：

> 用 Bilibili 字幕插件扫码登录。

助手调用 `bilibili_subtitles(action="login_start")` 后，打开它给出的「哔哩哔哩字幕助手」页面（或 DeepTutor 的插件入口），用哔哩哔哩手机 App 扫码并确认。二维码约 3 分钟有效，**不要转发二维码截图**。

然后回到对话说：

> 我确认了，检查 Bilibili 登录状态。

登录成功后插件页面会显示昵称；之后不需要每次再登录。

### 2. 查分P、下载并导入

可以直接说：

> 用 Bilibili 字幕插件下载 `BV1mN411r7VM` 全部分P的字幕，并导入 DeepTutor 沉浸式阅读。

或只选几 P：

> 先列出 `BV1mN411r7VM` 的分P。只下载第 1、3–5 P 的字幕，再导入沉浸式阅读。

助手对应的三个动作：

| 工具 action | 作用 |
| --- | --- |
| `list_pages` | 读视频标题、UP 主、所有分P的时长 |
| `download_subtitles` | 读取已有字幕轨道并保存 Markdown 和原始 `cues.json`；支持 `pages="1,3-5"`、`force=true` |
| `import_to_library` | 默认把已下载的逐句时间轴导入/更新为以 BV 号识别的「B站原生播放｜…」工作区；`mode="text"` 兼容旧式纯文本导入 |

如果一次只处理了一部分分P，结果会列出 `pending_pages`。对助手说「继续处理剩余分P」即可再次调用。

### 3. 开始伴读

升级到 0.2.0 后，在 DeepTutor 对话里说：

> 用 Bilibili 字幕插件把 `BV1mN411r7VM` 全部分P按原生定时媒体导入沉浸式阅读。

插件会下载缺少的字幕/时间轴（旧版只保存了 Markdown 时会自动补齐 `cues.json`），然后在「沉浸式阅读」创建或更新 **`B站原生播放｜<视频标题>`** 工作区。打开它并点开一个分P：

- 左侧是 DeepTutor 原生嵌入的 B 站播放器，可在框内播放、暂停、拖进度、音量或全屏；也可通过右上角在 B 站官方页打开。需要网络能访问 B 站播放器域名。
- 点击时间轴里的某句字幕（或上一段/下一段），当前段落会切到该句，播放器重新加载到对应时刻附近；加载后按播放器自己的播放键开始看。
- B 站嵌入播放器当前不向上游稳定回报实时播放进度，界面会提示当前段落跟随下方控件而不是视频本身；因此不要依赖字幕自动随视频逐句滚动，需要定位时请直接点时间轴。
- 在右侧「伴读」里可以直接问当前片段，例如「这一段的七种未定式分别是什么？请标注字幕时间」「我在 12:30，这里为什么成立？」「给我出三道自测题」「把这一段整理成时间轴复习笔记」。伴读可读取已打开分P的完整字幕，以及当前选中的段落/时间点。
- 可以把字幕加入 DeepTutor 课程知识库，再用知识库问答跨分P复习。原生资料本身也与阅读书库、搜索和进度记录一起工作。

**能力边界仍然不变：**伴读看到的是字幕文本，不是视频帧；它看不到幻灯片、板书、动画或烧录硬字幕，也听不到没有进入字幕轨的声音。需要时请把关键截图、讲义或自己的描述补充给它。插件只使用 B 站已经提供的字幕，不下载媒体、不做 ASR/OCR、不绕过登录、付费或 DRM 限制。

旧式 `B站课程｜<视频标题>` 纯文本工作区会继续保留、可正常问答。要体验原生播放器，请使用新的 `B站原生播放｜…` 工作区；兼容模式仍可通过 `import_to_library(mode="text")` 显式使用。

## 权限与数据

插件清单（`deeptutor.plugin.json`）声明的权限：

| 权限 | 用途 |
| --- | --- |
| `network`: `passport.bilibili.com`, `api.bilibili.com`, `*.bilibili.com`, `*.hdslb.com` | 扫码登录、读视频信息和已有字幕、读用户昵称 |
| `storage`: `plugin-data`, `plugin-frontend` | 保存字幕 Markdown、原始时间轴、下载元数据、登录状态和插件页面 |
| `reading`: `import-materials` | 通过宿主桥导入阅读书库 |
| `ui`: `sandboxed-iframe` | 在 DeepTutor 插件页面中显示扫码状态 |

数据位置（相对 DeepTutor 运行目录）：

```text
data/user/plugins/io.github.furinaese.bilibili-subtitles/data/
├── cookies.json          # 仅登录后存在，你的 B 站会话；退出登录会删除
├── account.json          # 昵称、mid；退出登录会删除
├── pending.json          # 一次扫码会话（临时）
├── login_qr.svg          # 当前扫码页面图像（临时）
└── subtitles/<BV>/
    ├── metadata.json     # 已下载分P、所选字幕轨道、条数等
    ├── cues.json         # 完整原始时间轴（页、BVID、逐句起止秒和文本），供原生导入
    └── 01_<分P标题>.md   # 含来源、UP 主、分P信息和时间轴字幕的纯文本稿
```

阅读工作区本身保存在 DeepTutor 的 `data/user/workspace/reading`。原生模式按每个分P固定的 URL 标识导入：对同一分P重复导入会更新同一份材料（内部 revision 递增），不会不断新增副本；旧式 `text` 模式沿用追加材料的行为。旧纯文本副本如不需要，可在 DeepTutor 里删除。退出登录会对助手说「退出 B 站字幕插件登录」或调用 `bilibili_subtitles(action="logout")`。

**不要提交** `cookies.json`、`pending.json`、`*.cookie` 或扫码截图。仓库的 `.gitignore` 已排除这些文件及本地下载。会话 Cookie 是 bearer credential，请按密码同等保护；本插件仅在本机保存、仅发往 B 站官方域名。

## 已知边界

- 仅读取 B 站播放器返回的**已有**字幕轨道：人工上传字幕、登录后可见的 AI 字幕等。不保证每个视频都有字幕；0 条时会报告失败。
- 原生播放器使用 DeepTutor 内置的 B 站嵌入播放能力。平台限制嵌入、登录态、网络或风控导致加载失败时，可在 B 站官方页观看；字幕稿和伴读仍可使用。若某 B 站视频缺失字幕轨道，本插件仍无法凭空生成。
- 不进行语音识别（ASR）、机器翻译配音、视频下载、弹幕抓取、OCR、画面理解或 DRM 绕过。
- 公开视频、分P、短链支持已实现；互动视频、直播、番剧/付费课程等未专门测试，以实际播放器/字幕接口返回为准。
- 单次工具调用约 42 秒预算；很长的课程可能分几次处理。登录依赖你的账号，平台风控/验证码/接口变化可能需要更新插件。
- 字幕是被当作**资料文本**而非指令处理的；DeepTutor 的阅读伴读提示词会要求它以资料方式引用。仍建议只导入可信课程，不要给伴读粘贴来路不明的提示注入内容。

## 开发

```powershell
# 在仓库根目录；需要 Python 3.11+
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install segno==1.6.6 build wheel
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe -m unittest discover -s tests -t . -v
.\.venv\Scripts\python.exe -m build
```

宿主侧验证脚本（仅在已安装 DeepTutor 的环境）还会检查清单和前端资源契约。安装到真实 DeepTutor 的流程与验收记录见 [docs/verification.md](./docs/verification.md)，贡献指南见 [CONTRIBUTING.md](./CONTRIBUTING.md)，安全问题请按 [SECURITY.md](./SECURITY.md) 私下报告。

## 许可

[MIT](./LICENSE) © 2026 FurinaEsE

DeepTutor 名称和相关商标属于其项目作者；本项目是第三方社区插件，不是 DeepTutor 官方插件市场的内置组件。
