# DeepTutor · 哔哩哔哩字幕助手

[![Status: v0.4.1](https://img.shields.io/badge/status-v0.4.1-fb7299)](#)
[![License: MIT](https://img.shields.io/badge/license-MIT-2f81f7)](./LICENSE)
[![Python: 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab)](./pyproject.toml)

一个本地优先的 [DeepTutor](https://github.com/HKUDS/DeepTutor) 第三方插件：在 DeepTutor 里扫一次哔哩哔哩二维码，把 B 站视频已有的时间轴字幕保存成 Markdown 和原始逐句时间轴，再默认导入「沉浸式阅读」的**原生定时媒体**工作区——内嵌 B 站播放器、可点击定位的时间轴和 AI 伴读放在同一个页面里。

从 **v0.3.0** 起，DeepTutor 还能在对话里**打开已安装的 [BiliSail](https://github.com/CKopoer/BiliSail) 桌面原生窗口**，让你把它与 DeepTutor 并排观看；插件同时**只读**它的本地续播进度。你在 BiliSail 看课时问“刚才这句什么意思”，助手能按最近保存的播放时间找到对应字幕和上下文，再结合课程讲解。BiliSail 窗口不在 DeepTutor 网页内部，也不会把它的原生播放器嵌入网页。

从 **v0.4.1** 起，以上流程有了一个真正的**可视化操作台**：在浏览器打开 `http://127.0.0.1:8768/`（Windows 可直接点击桌面「B站字幕操作台」快捷方式），扫码登录、查分P、勾选与下载字幕、导入原生伴读、打开 BiliSail 和查看当前字幕都可以用鼠标完成。

> 只读取平台已经提供的字幕轨道。**不下载音视频、不做语音识别、不读取画面/幻灯片/烧录硬字幕、不绕过会员或 DRM。** 如果某个视频没有任何可见的字幕轨道，插件会明确告诉你，而不是伪造字幕。

## 功能

- **在 DeepTutor 内扫码登录**：使用 B 站官方网页扫码流程，不索取密码，不导出/读取你浏览器里的 Cookie。
- **解析课程和分P**：支持 `BV…` 号、`bilibili.com/video/…` 链接、`b23.tv` / `bili2233.cn` 短链和链接中的 `?p=`。
- **保存已有字幕与原始时间轴**：按中文人工 / 中文 AI / 英文 / 其他语言的顺序选择轨道；同时保存便于阅读和全文检索的 Markdown，以及带秒级起止时间的 `cues.json`。
- **批量处理、可续跑**：默认处理全部分P；每次最多工作约 42 秒，剩余分P会列在结果里，再让助手继续即可。重复处理会跳过已保存的字幕，`force=true` 可重新拉取。
- **导入原生定时媒体（默认）**：调用 DeepTutor 自己的 `ReadingStore.ingest_units(render_mode="video", unit="segment")` 和 `ReadingCatalogStore.upsert_material(source_kind="bilibili")`，按视频建立/复用 `B站原生播放｜<视频标题>` 工作区。每个分P是一个原生视频资料，带逐句时间引用，可使用内嵌播放器、资源目录、字幕搜索和阅读伴读。
- **兼容纯文本模式**：`import_to_library(mode="text")` 仍可把 Markdown 课文导入旧式 `B站课程｜…` 工作区，适合旧缓存或不需要播放器的场景；默认不创建这种重复的纯文本副本。
- **打开 BiliSail 原生窗口并联动（可选）**：`bilisail_open` 启动已安装的 BiliSail（通过 Windows 卸载注册信息或 `BILISAIL_EXE` 定位，已运行时不重复启动）；`bilisail_current` 只读 BiliSail 自己的 `playback_progress` 表，按 BV 号匹配最近观看的分P、CID 与保存位置，返回当前/上一句/下一句字幕。不读取 BiliSail 的 Cookie、设置或账号令牌，也不写入它的数据库；不同时安装 BiliSail 也能正常使用其他功能。
- **可视化操作台**：本地网页版「B站字幕操作台」用按钮完成登录、课程查询、分P多选、下载、导入、打开 BiliSail、读取进度与查看当前字幕/上下文。它是插件自带的轻量本地界面，不需要另装前端依赖、Node 或账号；只监听 `127.0.0.1`，不依赖云端服务。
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

（可选）对话调用 bilisail_open → BiliSail 原生窗口与 DeepTutor 并排
        │
BiliSail 播放课 → 本地 bilisail.sqlite 续播检查点
        │  只读 playback_progress + 插件已缓存的 cues.json
        ▼
DeepTutor 对话调用 bilisail_current → 当前字幕与上下文 → 按时间讲解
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
| BiliSail（可选） | 仅原生窗口与进度联动需要：从 [BiliSail Releases](https://github.com/CKopoer/BiliSail/releases) 安装；Windows 上已验证自动定位和启动，macOS/Linux 的启动路径未实测 |
| 可视化操作台 | 插件自带，用系统 Python 的本地 HTTP 服务；使用时无需启动 DeepTutor 也能查已缓存课程，下载/导入/伴读仍由已安装的 DeepTutor 与插件环境完成 |

> 目前端到端实测在 Windows 上完成。代码使用 `pathlib` 和跨平台 venv 布局，macOS/Linux 理论上可用，但尚未在这些平台发布实测报告。

## 安装

从本仓库的 [Releases](https://github.com/FurinaEsE/deeptutor-bilibili-subtitles/releases) 下载最新的 `.whl`。下面以 Windows 和 DeepTutor 装在 `D:\Program Files\DeepTutor` 为例：

```powershell
$dt = 'D:\Program Files\DeepTutor'
$wheel = 'C:\Downloads\deeptutor_bili_subtitles-0.4.1-py3-none-any.whl'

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

### 0. 用鼠标打开可视化操作台（推荐）

启动方式任选其一：

- **Windows 桌面或开始菜单**：点「B站字幕操作台」。0.4.1 的本机安装会创建桌面快捷方式和开始菜单快捷方式；启动项使用同一套隐藏启动方式，不会弹黑框。若快捷方式被删，可在已安装插件的隔离环境执行 `python -m deeptutor_bili_subtitles.panel --install-shortcut` 重建。
- **任意浏览器手动打开**：先启动操作台 `python -m deeptutor_bili_subtitles.panel --port 8768`，再访问 `http://127.0.0.1:8768/`。首次可加 `--no-browser`；如果不想每次手动启动服务，可以保留快捷方式。
- **DeepTutor 插件页**：打开「哔哩哔哩字幕助手」页面，蓝色提示卡上有「打开本地字幕操作台」链接。先按前两种方式启动服务；提示卡本身不会自动拉起本地程序。

打开后，从上到下、从左到右：

1. **连接 B站账号**：显示是否已登录与昵称；未登录时点「扫码登录」会直接弹二维码并自动轮询状态，确认后页面自行切换为已登录。已登录时可点「退出登录」。
2. **挑一门课**：输入 BV 号、B站视频链接或 b23.tv 短链，点「查看分P」。页面列出标题、UP 主、总时长、全部分P、已有/缺少字幕及条数；勾选想要的P，再点「下载所选字幕」。已缓存的分P会复用；一次没跑完的会留下「待处理」标记，可再次点下载继续，或取消勾选已完成的。下载只取现有字幕轨道，不做 ASR/OCR。
3. **导入伴读**：下载后可直接点「导入 DeepTutor 原生伴读」，或选纯文本模式。成功后点「打开伴读」跳到该课程的原生工作区。下载缓存与导入关系都留在本机。
4. **已经下载的课程**：列出本地缓存，并标出保存了多少P、时间轴句数等。点课程卡片可把 BV 号带回到上面的输入框。
5. **BiliSail 当前字幕**：点「打开 BiliSail」启动原生播放器；在 BiliSail 看课并播放几秒后回到本页点「读取当前进度」。也可以在上方输入框限定仅看某门课；留空则读取 BiliSail 最近观看。页面显示保存位置、总时长、当前句、上一/下一句和若干上下文。它是续播检查点，不是实时屏幕；没有字幕缓存或没有进度时会提示下一步。

操作台只在本机 `127.0.0.1:8768` 监听，不会请求外部 CDN、不会把登录 Cookie 或令牌写进页面。首次打开的短时令牌只保存在页面内存和本机服务进程里；任何 POST 动作还要求同源浏览器请求。不要把端口转发到公网，也不要让不可信网页读取这个地址。

> 对话和界面共用同一套插件数据：在可视界面下载的字幕，回到 DeepTutor 问「结合 `BV…` 的当前字幕解释」也能读到；在对话里下载的课程，也会出现在这里的「已经下载的课程」里。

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

助手对应的动作：

| 工具 action | 作用 |
| --- | --- |
| `list_pages` | 读视频标题、UP 主、所有分P的时长 |
| `download_subtitles` | 读取已有字幕轨道并保存 Markdown 和原始 `cues.json`；支持 `pages="1,3-5"`、`force=true` |
| `import_to_library` | 默认把已下载的逐句时间轴导入/更新为以 BV 号识别的「B站原生播放｜…」工作区；`mode="text"` 兼容旧式纯文本导入 |
| `bilisail_open` | 打开已安装的 BiliSail 原生窗口（已运行则返回现有 PID）；不自动定位视频，也不传猜测的深链参数 |
| `bilisail_current` | 只读 BiliSail 最近保存的播放时间，并按 CID 对照已缓存字幕，返回当前位置与附近句子；可选 `source` 只匹配某个 BV |

如果一次只处理了一部分分P，结果会列出 `pending_pages`。对助手说「继续处理剩余分P」即可再次调用。

### 3. 开始伴读

使用 0.2.0 起提供的原生导入后，在 DeepTutor 对话里说：

> 用 Bilibili 字幕插件把 `BV1mN411r7VM` 全部分P按原生定时媒体导入沉浸式阅读。

插件会下载缺少的字幕/时间轴（旧版只保存了 Markdown 时会自动补齐 `cues.json`），然后在「沉浸式阅读」创建或更新 **`B站原生播放｜<视频标题>`** 工作区。打开它并点开一个分P：

- 左侧是 DeepTutor 原生嵌入的 B 站播放器，可在框内播放、暂停、拖进度、音量或全屏；也可通过右上角在 B 站官方页打开。需要网络能访问 B 站播放器域名。
- 点击时间轴里的某句字幕（或上一段/下一段），当前段落会切到该句，播放器重新加载到对应时刻附近；加载后按播放器自己的播放键开始看。
- B 站嵌入播放器当前不向上游稳定回报实时播放进度，界面会提示当前段落跟随下方控件而不是视频本身；因此不要依赖字幕自动随视频逐句滚动，需要定位时请直接点时间轴。
- 在右侧「伴读」里可以直接问当前片段，例如「这一段的七种未定式分别是什么？请标注字幕时间」「我在 12:30，这里为什么成立？」「给我出三道自测题」「把这一段整理成时间轴复习笔记」。伴读可读取已打开分P的完整字幕，以及当前选中的段落/时间点。
- 可以把字幕加入 DeepTutor 课程知识库，再用知识库问答跨分P复习。原生资料本身也与阅读书库、搜索和进度记录一起工作。

**能力边界仍然不变：**伴读看到的是字幕文本，不是视频帧；它看不到幻灯片、板书、动画或烧录硬字幕，也听不到没有进入字幕轨的声音。需要时请把关键截图、讲义或自己的描述补充给它。插件只使用 B 站已经提供的字幕，不下载媒体、不做 ASR/OCR、不绕过登录、付费或 DRM 限制。

### 4. 可选：用 BiliSail 看课，让 DeepTutor 知道播到哪里

[BiliSail](https://github.com/CKopoer/BiliSail) 是另一个独立的跨平台 B 站第三方客户端。本插件不打包、不修改、也不内嵌它的原生播放器；它负责实际播放，DeepTutor 负责字幕、时间戳和伴读。请先到 [BiliSail Releases](https://github.com/CKopoer/BiliSail/releases) 安装。插件也不需要你登录 BiliSail 的开发者工具。

1. 确认当前 DeepTutor 字幕缓存包含你要看的视频；例如先在对话里让助手下载 `BV1mN411r7VM` 的字幕。原生工作区不是此功能的前置条件，已缓存 `cues.json` 即可。
2. 在 DeepTutor 对话里说「用 BiliSail 打开课程，我要并排看」，助手会调用 `bilibili_subtitles(action="bilisail_open")` 启动原生窗口。自己从开始菜单打开也可以。把两个窗口并排（Windows 可用 `Win+←` / `Win+→`）。
3. 在 BiliSail 中打开同一课程并播放到想理解的位置，例如停在 `01:30` 左右。由于尚未发现可靠的 Windows 命令行深链入口，`bilisail_open` 只打开应用，不猜测或伪造“定位到某个 BV”的参数。
4. 回到 DeepTutor 对话里问：

   > 我正在用 BiliSail 看 `BV1mN411r7VM` 第一讲，现在讲到哪里？解释一下当前这句。
   >
   > 我 BiliSail 开头那句 `x→0` 的等价无穷小是怎么来的？请按字幕时间解释。

助手会调用 `bilibili_subtitles(action="bilisail_current")`。如果不指定 `source`，读取 BiliSail 最近观看的视频；指定 BV 号/视频链接时只匹配该视频。工具结果包含 BV、分P、CID、已保存时间与总时长，以及按 `cues.json` 找到的当前字幕、上一句、下一句和数句上下文。若这个视频还没有缓存字幕，会让助手先调用 `download_subtitles`。

**正确理解时间精度：**BiliSail 大约每 5 秒把一个检查点写入本地数据库，暂停时也会保存，但不会向插件广播“现在暂停/缓冲/已经关闭”。因此 `bilisail_current` 返回的是**最近保存的续播位置**，可能比播放器画面落后几秒，也可能在你暂停后保持不变；它是上下文提示，不是隐藏播放器实时内存的句级时钟。若你要精确定位某一句，仍可直接在 DeepTutor 原生工作区点击字幕时间点。

旧式 `B站课程｜<视频标题>` 纯文本工作区会继续保留、可正常问答。要体验原生播放器，请使用新的 `B站原生播放｜…` 工作区；兼容模式仍可通过 `import_to_library(mode="text")` 显式使用。

## 权限与数据

插件清单（`deeptutor.plugin.json`）声明的权限：

| 权限 | 用途 |
| --- | --- |
| `network`: `passport.bilibili.com`, `api.bilibili.com`, `*.bilibili.com`, `*.hdslb.com` | 扫码登录、读视频信息和已有字幕、读用户昵称 |
| `storage`: `plugin-data`, `plugin-frontend` | 保存字幕 Markdown、原始时间轴、下载元数据、登录状态和插件页面 |
| `reading`: `import-materials` | 通过宿主桥导入阅读书库 |
| `ui`: `sandboxed-iframe` | 在 DeepTutor 插件页面中显示扫码状态 |

**没有新增网络请求或账号权限。** `bilisail_current` 通过本机文件接口只读打开 BiliSail 的进度库，不访问 BiliSail 的账号、Cookie、设置、收藏或其它表。该库通常位于 `%APPDATA%\dev.bilisail\BiliSail\bilisail.sqlite`（以实际 BiliSail 安装为准）。便携版或特殊安装位置可用环境变量 `BILISAIL_DB` 指向准确的 `bilisail.sqlite`。这是读取你在本机另一个应用保存的播放历史，和读取普通文件一样，需要当前系统用户对该文件有读权限。

可视化操作台只监听回环地址 `127.0.0.1:8768`，使用标准库本地 HTTP 服务；端口绑定失败会明确报错，不会退到 `0.0.0.0`。它复用同一份插件私有存储，所有修改接口需要页面持有的随机 `X-Panel-Token` 且拒绝同站以外的 Origin；返回给页面的工具结果经过脱敏，绝不下发 Cookie、密码、令牌或完整后端 traceback。平台只能看到普通的 B站官方请求，不因操作台额外增加上传端或遥测。

**本地程序启动说明：** `bilisail_open` 只会在用户明确要求时，启动已安装的 `bilisail.exe`（Windows 上从卸载注册表的安装目录定位，也可用 `BILISAIL_EXE` 显式指定），不会下载、安装、修改或结束 BiliSail 进程，也不会传递视频链接。DeepTutor 插件清单 v1 没有单独的“启动本机程序”权限项，因此这是工具调用自身的行为，代码与[验证记录](./docs/verification.md)中明确披露；请只在可信的本机环境使用。`bilisail_current` 仍是只读。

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
- BiliSail 的**原生播放体验是独立桌面窗口**，不是 DeepTutor 网页内嵌播放器；DeepTutor 的内嵌原生播放器仍由上游提供。`bilisail_open` 只负责打开窗口，不改变 BiliSail 界面或播放内核。
- BiliSail 联动只表示“最近保存的续播检查点”约每 5 秒一更，不保证与当前帧逐句同步；找不到 BiliSail 数据库或字幕缓存时工具会给出可操作提示，不会自动下载/安装 BiliSail，也不会修改它的数据。只有用户明确调用 `bilisail_open` 才会启动本机已安装的 BiliSail。
- 可视化操作台是随插件一起提供的本机界面，不是 DeepTutor 网页里内嵌的官方插件市场页面，也不能代替 DeepTutor 自己的对话界面；导入后的字幕讲解仍在 DeepTutor 原生「沉浸式阅读」/伴读里进行，BiliSail 原生播放器仍是独立桌面窗口。操作台默认只在本机可用，需要浏览器能访问回环地址，且要在本机启动服务；离开本机或关闭服务后链接不可用。
- 操作台下载沿用插件的 42 秒工作预算，页面会自动继续几轮，但很长的课程未必能一次全部处理完，需要再点一次；未设置远程/跨设备访问、账号体系或多用户隔离，请只在个人可信 Windows 账户下使用。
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

[BiliSail](https://github.com/CKopoer/BiliSail) 由 CKopoer 等作者独立开发并以 GPL-3.0 发布；本项目不包含或派生其源代码/二进制，只通过文档公开的本地 SQLite 续播数据实现可选的互操作。两个项目没有隶属或官方背书关系。
