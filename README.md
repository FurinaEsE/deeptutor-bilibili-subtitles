# DeepTutor · 哔哩哔哩字幕助手

[![Status: v0.1.2](https://img.shields.io/badge/status-v0.1.2-fb7299)](#)
[![License: MIT](https://img.shields.io/badge/license-MIT-2f81f7)](./LICENSE)
[![Python: 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab)](./pyproject.toml)

一个本地优先的 [DeepTutor](https://github.com/HKUDS/DeepTutor) 第三方插件：在 DeepTutor 里扫一次哔哩哔哩二维码，把 B 站视频已有的时间轴字幕保存成 Markdown，再自动导入「沉浸式阅读」，变成一个可以按时间点向 AI 伴读追问的课程工作区。

> 只读取平台已经提供的字幕轨道。**不下载音视频、不做语音识别、不读取画面/幻灯片/烧录硬字幕、不绕过会员或 DRM。** 如果某个视频没有任何可见的字幕轨道，插件会明确告诉你，而不是伪造字幕。

## 功能

- **在 DeepTutor 内扫码登录**：使用 B 站官方网页扫码流程，不索取密码，不导出/读取你浏览器里的 Cookie。
- **解析课程和分P**：支持 `BV…` 号、`bilibili.com/video/…` 链接、`b23.tv` / `bili2233.cn` 短链和链接中的 `?p=`。
- **保存已有字幕**：按中文人工 / 中文 AI / 英文 / 其他语言的顺序选择轨道，保留每条的 `MM:SS` 或 `HH:MM:SS` 时间戳。
- **批量处理、可续跑**：默认处理全部分P；每次最多工作约 42 秒，剩余分P会列在结果里，再让助手继续即可。重复处理会跳过已保存的字幕，`force=true` 可重新拉取。
- **导入沉浸式阅读**：调用 DeepTutor 自己的 `ReadingStore`，按视频建立/复用一个课程工作区。之后可在阅读伴读里按时间点追问、让它解释片段、整理时间轴笔记、出题复习。
- **无额外服务或模型 API Key**：只需要 DeepTutor 1.7.7+ 和网络访问 B 站；二维码在本机生成，没有遥测、广告或付费模型调用。

## 工作原理

```text
你在 DeepTutor 对话里提出需求
        │
        ▼
managed plugin worker（独立 venv，只有 segno）
  ├─ 官方 B 站扫码 / 播放器字幕接口
  ├─ 保存带时间戳的 Markdown 到插件数据目录
  └─ 调用 DeepTutor 自带的 .venv Python 运行 host_import.py
             │
             ▼
ReadingStore.ingest → ReadingCatalogStore.register_manifest/add_material
             │
             ▼
「沉浸式阅读」里的 B站课程工作区 → 现有阅读伴读
```

- 插件由 DeepTutor 插件管理器以独立虚拟环境运行，不把第三方依赖装入宿主 Python。
- 登录 Cookie 只保存在 DeepTutor 运行目录的插件私有数据目录；不写仓库、不写日志、不返回给模型。状态接口只返回是否登录、昵称等非敏感信息。
- 导入程序在宿主环境执行，复用 DeepTutor 的阅读书库存储逻辑，所以刷新后课程工作区仍在。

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
$wheel = 'C:\Downloads\deeptutor_bilibili_subtitles-0.1.2-py3-none-any.whl'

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
| `download_subtitles` | 读取已有字幕轨道并保存 Markdown；支持 `pages="1,3-5"`、`force=true` |
| `import_to_library` | 把已下载的 Markdown 导入/追加到以 BV 号识别的「沉浸式阅读」工作区 |

如果一次只处理了一部分分P，结果会列出 `pending_pages`。对助手说「继续处理剩余分P」即可再次调用。

### 3. 开始伴读

在 DeepTutor 打开「沉浸式阅读」，进入 **`B站课程｜<视频标题>`** 工作区，点开一个分P。同时可以在 B 站网页或客户端打开原视频作为播放器：

- 每一行字幕都保留了 `MM:SS` / `HH:MM:SS` 时间戳，方便你定位原文，也方便在提问时描述自己看到哪里；
- 可以问伴读「我看到 12:30，这里为什么成立？」「用中文解释这一页在讲什么」「给我出三道自测题」「把这一段整理成复习笔记」；
- 可以让伴读把字幕加入课程知识库，再用知识库问答复习。

导入的是**纯文本 Markdown 课文**，不是内嵌播放器：插件不会把 B 站播放进度同步给伴读，也不能在阅读界面点某行字幕就直接跳转 B 站播放。请在 B 站自行对照时间播放，并在提问里带上时间点或字幕原文。伴读只能看到字幕文本，看不到视频画面、幻灯片、板书、动画或烧录硬字幕，也不会自动听到视频声音；需要时可以把关键截图或讲义补充给它。导入成功只表示 DeepTutor 阅读材料入库成功，不代表 B 站公开了不存在的字幕。

## 权限与数据

插件清单（`deeptutor.plugin.json`）声明的权限：

| 权限 | 用途 |
| --- | --- |
| `network`: `passport.bilibili.com`, `api.bilibili.com`, `*.bilibili.com`, `*.hdslb.com` | 扫码登录、读视频信息和已有字幕、读用户昵称 |
| `storage`: `plugin-data`, `plugin-frontend` | 保存字幕 Markdown、下载元数据、登录状态和插件页面 |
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
    └── 01_<分P标题>.md   # 含来源、UP 主、分P信息和时间轴字幕
```

阅读工作区本身保存在 DeepTutor 的 `data/user/workspace/reading`。重复导入同一分P会再新增一份同内容阅读材料；不需要的旧材料可在 DeepTutor 里删除。退出登录会对助手说「退出 B 站字幕插件登录」或调用 `bilibili_subtitles(action="logout")`。

**不要提交** `cookies.json`、`pending.json`、`*.cookie` 或扫码截图。仓库的 `.gitignore` 已排除这些文件及本地下载。会话 Cookie 是 bearer credential，请按密码同等保护；本插件仅在本机保存、仅发往 B 站官方域名。

## 已知边界

- 仅读取 B 站播放器返回的**已有**字幕轨道：人工上传字幕、登录后可见的 AI 字幕等。不保证每个视频都有字幕；0 条时会报告失败。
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
