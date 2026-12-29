# DeepTutor · 哔哩哔哩字幕助手

[![Status: v0.7.10](https://img.shields.io/badge/status-v0.7.10-fb7299)](#)
[![License: MIT](https://img.shields.io/badge/license-MIT-2f81f7)](./LICENSE)
[![Python: 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab)](./pyproject.toml)

一个本地优先的 [DeepTutor](https://github.com/HKUDS/DeepTutor) 第三方插件：扫码登录哔哩哔哩，读取视频已有的时间轴字幕和弹幕，导入 DeepTutor 的「沉浸式阅读」，一边看课，一边点击字幕或在右侧向伴读提问。

## 一键部署（交给 Agent）

下面这一整段可以直接复制给有终端权限的编码 Agent，在本机部署或升级 **DeepTutor 1.7.7 + Bilibili 字幕助手 0.7.10**。模型密钥与 B站扫码登录由用户本人完成；Agent 不应读取、打印或提交任何凭据，也不要为了升级而卸载已有插件或删除它的数据目录。

```text
请先阅读 https://github.com/FurinaEsE/deeptutor-bilibili-subtitles/blob/main/README.md 的「一键部署（交给 Agent）」章节，在本机为 DeepTutor 安装或升级 Bilibili 字幕助手 0.7.10，并按该章节手动步骤实际验收：**先确认本机是否已经安装 DeepTutor；如果没有安装，必须先按官方说明 https://github.com/HKUDS/DeepTutor 安装并初始化 DeepTutor 1.7.7**（Windows 需 Python 3.11–3.14、Node.js 20.9+、Git；在独立的虚拟环境执行 `python -m pip install -U "deeptutor[full]==1.7.7"`，再执行 `deeptutor init` 初始化，需要模型密钥时让我本人填写），确认 DeepTutor 能启动之后才继续安装本插件，绝不能跳过宿主直接装插件；如果本机已有可用的 DeepTutor 1.7.7 就直接复用，不要重复安装或卸载。定位真正在用的 runtime，把 DEEPTUTOR_HOME 指向它，再用 `plugin info` 核对插件 venv 必须位于该 runtime 的 `data\user\plugins\` 下，不要另建 data 目录；关闭 DeepTutor 和控制台但保留现有模型配置、插件、登录态、字幕缓存和原生课程，不要用 `plugin uninstall` 升级或删除 data，必要时先备份；从 https://github.com/FurinaEsE/deeptutor-bilibili-subtitles/releases/tag/v0.7.10 下载 wheel，从同一 Release 下载 `SHA256SUMS.txt` 并核对 wheel 的 SHA-256，完成后依次 install、approve、enable，并用 v0.7.10 标签源码对 DeepTutor 虚拟环境的 site-packages 执行 `tools/patch_deeptutor_embed.py --apply` 和 `--status`；安装随 DeepTutor 启动的字幕操作台钩子（在仓库目录运行 tools/install_deeptutor_autostart.ps1 -DeepTutorRoot $dt；它不会创建 Windows 登录自启项），之后正常双击 Start-DeepTutor.cmd 会同时启动当前启用版本的字幕操作台，需要 B站登录时让我本人扫码、需要模型密钥时让我本人填写，不要打印、复制到仓库或发送任何凭据。最后确认版本为 0.7.10、插件 enabled、主要端点正常，并在真实课程页检查五个“显示模块”开关、滚轮滚到笔记和字幕搜索底部不重叠、白色实时字幕卡、贴底悬浮字幕、资料名 ▾/▴ 展开、伴读分栏、播放与提问；不要用卸载做升级，遇到错误先诊断修复，最后只汇报实际通过的项目、证据和仍需我操作的事项。
```

### 手动步骤（Agent 照此执行）

以下以 Windows、示例安装目录 `D:\Program Files\DeepTutor` 为例；其他位置请替换 `$dt`，但 **`DEEPTUTOR_HOME` 必须指向实际正在使用的 runtime**。只设置 DeepTutor 自己的环境变量，不要把本插件的源码仓库当作 DeepTutor 数据目录。

1. **先确认是否安装 DeepTutor；没有就先装宿主。** 需要 Windows、Python 3.11–3.14、Node.js 20.9+ 和 Git。若已有可用的 DeepTutor 1.7.7，直接复用它，不要再装一份；若尚未安装，必须先从 [HKUDS/DeepTutor](https://github.com/HKUDS/DeepTutor) 的官方说明安装并初始化宿主：准备上述环境，新建并激活一个独立虚拟环境，执行 `python -m pip install -U "deeptutor[full]==1.7.7"`，再运行 `deeptutor init`；模型密钥由用户本人在初始化或 DeepTutor 设置中填写，本插件不需要模型 Key。确认 DeepTutor 可以启动后，再做后面的 runtime 核对和插件安装。然后先执行：

   ```powershell
   $dt = 'D:\Program Files\DeepTutor'       # 改成你的安装目录
   $runtime = Join-Path $dt 'runtime'       # 本机正在使用的数据根
   $env:DEEPTUTOR_HOME = $runtime
   $dtd = Join-Path $dt '.venv\Scripts\deeptutor.exe'
   & $dtd plugin info io.github.furinaese.bilibili-subtitles
   ```

   升级时应能读到旧版本及其 `venv` 路径；该 `venv` 必须位于 `$runtime\data\user\plugins\...` 下（全新安装暂时没有输出，继续下一步即可）。之后每条 `deeptutor plugin ...` 命令都在已设置 `DEEPTUTOR_HOME` 的同一终端中执行。

2. **先停服务并保留现状。** 关闭 DeepTutor、字幕操作台及浏览器中的旧页面。不要执行 `plugin uninstall`：它可能一并清除登录态、字幕缓存与原生导入记录。正常升级是保留旧版本并安装新版本；如需额外保险，可把 `$runtime\data\user\plugins\io.github.furinaese.bilibili-subtitles\data` 备份到临时目录，不要把凭据复制到仓库或发给模型。
3. **下载并校验 wheel。** 从 [v0.7.10 Release](https://github.com/FurinaEsE/deeptutor-bilibili-subtitles/releases/tag/v0.7.10) 下载 `deeptutor_bilibili_subtitles-0.7.10-py3-none-any.whl`，再下载同一 Release 的 `SHA256SUMS.txt`，在本地用 `Get-FileHash $wheel -Algorithm SHA256` 核对一致。
4. **安装、批准并启用插件。** 在 DeepTutor 所在虚拟环境中依次执行：

   ```powershell
   $wheel = 'C:\Downloads\deeptutor_bilibili_subtitles-0.7.10-py3-none-any.whl'
   $sha = (Get-FileHash -LiteralPath $wheel -Algorithm SHA256).Hash.ToLowerInvariant()
   & $dtd plugin install $wheel --sha256 $sha
   & $dtd plugin approve io.github.furinaese.bilibili-subtitles
   & $dtd plugin enable io.github.furinaese.bilibili-subtitles
   & $dtd plugin info io.github.furinaese.bilibili-subtitles
   ```

   最后一条应显示版本 `0.7.10`、状态 `enabled`，且 `venv` 的路径以 **`$runtime\data\user\plugins\`** 开头。若路径含 `$dt\data` 或插件仓库目录，说明数据根找错了；先停止并纠正 `DEEPTUTOR_HOME`，不要继续在错误目录上发布或启动。
5. **应用可逆的前端界面增强。** 在 `v0.7.10` 标签获取与本插件版本一致的源码（全新目录可 `git clone --branch v0.7.10 --depth 1 https://github.com/FurinaEsE/deeptutor-bilibili-subtitles.git`；升级已有目录则切换到该标签并确认工作区）。从仓库目录用 DeepTutor 虚拟环境的 Python 执行：

   ```powershell
   $repo = Join-Path $dt 'community-plugins\deeptutor-bilibili-subtitles'  # 改成你的源码目录
   & "$dt\.venv\Scripts\python.exe" "$repo\tools\patch_deeptutor_embed.py" --site-packages "$dt\.venv\Lib\site-packages" --apply
   & "$dt\.venv\Scripts\python.exe" "$repo\tools\patch_deeptutor_embed.py" --site-packages "$dt\.venv\Lib\site-packages" --status
   ```

   将示例路径替换为实际路径。该工具针对 DeepTutor 1.7.7 的编译产物，可重复执行，保留备份并支持 `--status` 与 `--restore`；它还会更新内容寻址文件名与清单，避免浏览器继续运行旧脚本。不应用补丁时，DeepTutor 仍使用官方 iframe，但不具备自建播放器、伴读分栏、贴底悬浮字幕、下方实时字幕、段落选择、笔记/搜索模块和「显示模块」开关等界面能力。**升级 DeepTutor 本身后，需要重新运行 `--apply` 并检查 `--status`。**
6. **让字幕操作台随 DeepTutor 一起启动。** 正常双击 `Start-DeepTutor.cmd`。v0.7.10 的配套启动集成会在 DeepTutor 主服务启动后运行 `scripts\bilibili-panel-control.ps1 -Action start`，通过 `plugin info` 动态定位当前已启用插件的隔离环境，并启动监听 `127.0.0.1:8768` 的字幕操作台；`Stop-DeepTutor.cmd` 也会同时停止它。在仓库目录执行一次（升级或重装后可重复执行以修复钩子）：

   ```powershell
   & "$repo\tools\install_deeptutor_autostart.ps1" -DeepTutorRoot $dt
   ```

   该脚本幂等：复制 `tools\autostart\bilibili-panel-control.ps1` 到 `$dt\scripts`，先备份再给 `Start-DeepTutor.cmd` / `Stop-DeepTutor.cmd` 添加控制台生命周期钩子。**它不会创建 Windows 登录自启项，不写 Startup 快捷方式，也不注册计划任务；Windows 登录后不会自动启动 DeepTutor。** 只有打开 DeepTutor（通过 `Start-DeepTutor.cmd`）时才一并启动操作台。重跑 v0.7.10 安装器还会清理 v0.7.9 误装的 `Startup\DeepTutor.lnk` 和旧 VBS 启动器（仅当它们确为本插件所建）。若直接运行 `deeptutor start` 绕过了脚本，启动钩子不会执行；此时可手动从 `plugin info` 给出的 `0.7.10` 隔离环境启动：

   ```powershell
   $pyw = Join-Path $runtime 'data\user\plugins\io.github.furinaese.bilibili-subtitles\versions\0.7.10\venv\Scripts\pythonw.exe'
   Start-Process $pyw -ArgumentList '-m','deeptutor_bili_subtitles.panel','--port','8768','--no-browser' -WindowStyle Hidden
   ```

   操作台只监听 `127.0.0.1:8768`。它需要保持运行，视频播放时不要关闭；若页面提示 `127.0.0.1 拒绝连接`，先检查 8768 状态。`scripts\bilibili-panel-control.ps1 -Action status` 应报告 `running version=0.7.10 logged_in=True`（或 False，取决于是否已扫码）。
7. **验收。** 确认 `http://localhost:3782`、`http://127.0.0.1:8001/health`、`http://127.0.0.1:8768/api/state` 正常；`/api/state` 应为 `version: "0.7.10"` 且显示已有登录账号（新机为未登录，需要用户本人扫码；页面拿不到 Cookie，不要把凭据写入对话或日志）。打开已导入的课程，逐项确认：
   - 顶部「显示模块」含 **视频 / 实时字幕 / 选择段落 / 笔记 / 字幕搜索** 五个开关，默认全选；可单独取消并恢复。
   - 阅读列可用滚轮一直滚到底；展开「新笔记」并搜索字幕得到结果后，模块不重叠、不被裁切。
   - 视频下方保留独立的白色逐句「实时字幕」卡；画面内悬浮字幕可单独开关，出现时贴住视频窗口下边界，控件自动上移避让，播放时控件可自动隐藏。
   - 长资料名默认单行省略，可通过 **▾/▴** 展开与收起而不切换当前资料；打开伴读时左右并排，不压暗画面。
   - 当前账号、已缓存的 12 个分P字幕/弹幕与原生课程仍可播放和向伴读提问。最后如实汇报已通过的项目、仍需用户操作的事项及任何未验证边界。

## DeepTutor 社区投稿

本项目已在 DeepTutor 官方仓库提交社区目录收录申请：[HKUDS/DeepTutor#3972](https://github.com/HKUDS/DeepTutor/pull/3972)，并在官方社区发布了介绍帖：[Show and tell · Bilibili course subtitles + synchronized danmaku](https://github.com/HKUDS/DeepTutor/discussions/3967)。目录 PR 目前是**待维护者审核**状态，不代表已被官方收录或背书；审核与发布信息见 [docs/community-submission.md](docs/community-submission.md)。

## 主要功能

- **显示模块开关**：阅读器顶部可分别显示/隐藏视频、实时字幕、选择段落、笔记、字幕搜索，默认全开，所有模块按顺序排列并可独立滚动。
- **扫码登录**：使用 B站官方二维码流程，不索取密码，不读取浏览器 Cookie；登录凭据保存在本机插件数据目录。
- **链接导入，按需选择范围**：在操作台粘贴 BV 号、视频链接或短链，选择导入**全部P**或链接中的**此P**（没有 `?p=` 时即第1P）；也可以直接对助手说“把这个链接的此P导入 DeepTutor”。通过对话调用新入口 `import_source` 时，如果用户没说明范围，助手应先询问。
- **自建内嵌播放器**：DeepTutor 的沉浸式阅读工作区中，按播放器实际 `video.currentTime` 播放视频、同步实时字幕和弹幕。播放器支持播放/暂停、拖动、倍速、音量、全屏；不用受官方 iframe 不回报进度、清晰度受限的问题影响。
- **弹幕基础能力与设置**：保留弹幕文字、时间和原始颜色，顶部/底部保留，其余模式按滚动显示；字体大小全局可调。播放器「弹幕」设置面板还提供不透明度、显示区域、速度、每秒上限、同屏上限、重复合并、最低权重和关键词屏蔽；设置保存在本机浏览器中。
- **双时间轴实时字幕**：视频下方保留一块独立的「实时字幕」栏，按播放器实际进度逐句显示 B站原字幕的当前句并自动换行，不截断（P1 的细粒度轨道共 1,305 句）。播放器画面内的字幕叠层由底部「字幕」按钮单独打开或关闭，**字幕框下沿贴住视频窗口底边**，控件出现时自动排在字幕上方；播放时控件与底部遮罩自动隐藏，字幕仍保留。**该按钮只控制画面悬浮字幕，不会隐藏或暂停视频下方始终更新的实时字幕**。DeepTutor 原有的两行压缩段落列表对 B站资料隐藏，段落内容改由下方完整长文与段落选择器承载。
- **段落选择与完整长文**：DeepTutor 底部原来只有上一段/下一段时间文字的卡片，改为可选择任意原段落的下拉菜单；选项带时间和内容预览，选择后播放器跳到该段起点，右侧伴读上下文同步切换。当前段落的完整文字在下方多行显示，不再被单行省略号截断；旁边仍可为该段添加笔记。资料选择菜单中的长名称默认保持单行省略，末尾提供 **▾**；点击后仅展开该条完整名称并变为 **▴**，不会切换课程，短名称不出现按钮。
- **播放控件自动隐藏**：视频播放且鼠标空闲约 3 秒后，底部控制栏淡出并隐藏光标，让网课画面更干净；移动鼠标、触摸、按键、滚轮或打开设置会立即恢复。暂停、播放结束、拖动进度或打开设置时控制栏保持可见。
- **原生定时资料**：每个分P是一个 `render_mode="video"` 的原生阅读资料，带逐句时间引用、字幕搜索和上下文，伴读知道当前播放时间附近的字幕内容。
- **本地可视化操作台**：用系统 Python 启动轻量网页（默认 `http://127.0.0.1:8768/`），可点击完成扫码/退出登录、粘贴链接并选择全部P/此P导入。只监听回环地址，页面写入请求有会话级随机校验令牌，凭据不会发给页面。操作台不提供分P浏览、单独下载或旧式纯文本导入入口；这些由对话工具保留用于兼容。
- **伴读分栏显示**：打开伴读后与阅读区左右并排，不覆盖视频正文，也不压暗页面背景；拖动分隔条可调整宽度。
- **无遥测、无广告、无模型 API Key**：不需要额外服务或付费模型调用；只需要 DeepTutor、网络与自己的 B站账号。

## 工作原理

```text
扫码登录 B站 → 保存本机登录凭据
        │
粘贴视频链接 → 询问或明确选择：全部P / 此P
        │
插件 worker 获取已有字幕的时间轴和弹幕，保存到本机插件数据目录
        │
调用 DeepTutor 宿主 Python 的导入桥
        │
ReadingStore.ingest_units(render_mode="video", unit="segment")
        │
DeepTutor 沉浸式阅读 → 自建内嵌播放器（视频 + 弹幕）
                         ├─ 视频下方：逐句实时字幕（跟随「字幕」控件）
                         ├─ 原生时间轴：可选择并完整显示的当前段落（隐藏旧两行摘要）
                         └─ 右侧伴读
```

- 插件 worker 在独立虚拟环境中运行，运行时依赖只有 `segno==1.6.6`。
- 视频与弹幕经插件本机路由提供，视频由 B站播放接口返回的媒体流播放；不保存完整视频到课程缓存目录。
- `tools/patch_deeptutor_embed.py` 对当前 DeepTutor 1.7.7 编译产物里的 B 站视频适配器和当前段落卡片做小范围、可逆替换，让原生阅读区把视频框指向本插件的播放器，并提供段落选择与完整长文显示；同时只为 B站来源隐藏原来的两行压缩摘要列表，其他资料类型不受影响。它会保留原始备份并提供 `--status`、`--apply`、`--restore`；应用时为修复后的脚本生成内容寻址的新文件名并更新清单，避免旧的长缓存脚本继续运行。升级 DeepTutor 后需要重新检查/应用补丁。
- 轨道字幕、弹幕来自 B站视频现有数据；不下载完整视频文件、不做语音识别、不 OCR 画面或烧录硬字幕、不绕过会员或 DRM。

## 安装与升级

完整命令、目录核对、界面补丁、启动与验收步骤见上面的 [一键部署（交给 Agent）](#一键部署交给-agent)。

升级时请记住三点：

1. **先设置 `DEEPTUTOR_HOME`**，确认 `plugin info` 显示的 `venv` 在当前正在使用的 `runtime` 下，避免把新版本装进另一个数据根。
2. **用新版本覆盖安装，不要先卸载。** 关闭 DeepTutor 与操作台后安装新 wheel；`plugin uninstall` 可能一并清除登录态、缓存与导入记录。需要回退时也优先安装旧版 wheel，并保留 `data` 目录。
3. **插件与界面补丁都要更新。** 安装新 wheel 后，用新版本源码重新运行 `patch_deeptutor_embed.py --apply`，确认 `--status`，再启动 DeepTutor 和该版本隔离环境中的字幕操作台；最后刷新页面验证。

## 使用

### 内置导入 Skill

仓库的 [`skills/bilibili-course-import/SKILL.md`](./skills/bilibili-course-import/SKILL.md) 把「导入 B站网课到 DeepTutor」整理成了可复用的 Agent Skill。它规定了先确认插件与登录、再明确范围（全部P／链接指定的此P／任意第 N P）、调用原生导入、最后核对 `metadata.complete` 和失败分P的完整流程；同时写明了扫码边界、禁止打印凭据、只读取已有字幕、不要卸载升级等约束。

本机已把同一份技能安装到两个位置：

- DeepSeek Harness 工作区技能：`.dsh\skills\bilibili-course-import\SKILL.md`；
- DeepTutor 自己的用户技能库：可通过 `deeptutor skill list` 看到 `bilibili-course-import`（来源 `user`）。

可以对助手说“把这个 B站网课导入 DeepTutor”，技能会在范围、登录或失败状态不明确时先询问，不会把“部分成功”当成全部成功。

### 可视化操作台

打开 `http://127.0.0.1:8768/`。如果未启动，按上面的部署步骤从已安装版本的隔离环境启动独立操作台；它不是 DeepTutor 网页内嵌页面，而是本机回环网页。页面可以：

1. 显示当前登录账号；未登录时按提示扫码。
2. 粘贴 B站视频链接或 BV 号。
3. 点击后选择「导入全部P」或「只导入此P」；页面会显示当前进度和结果。
4. 点击「打开 DeepTutor」进入伴读，或直接打开本机自建播放器预览。

### 在 DeepTutor 中观看与提问

1. 打开已导入的「沉浸式阅读」资料。
2. 视频由自建播放器加载：可以正常播放、暂停、拖动；弹幕由同一播放时钟驱动。嵌入 DeepTutor 时不显示播放器顶部标题或「实时字幕 · 弹幕」徽标。视频画面内可显示悬浮字幕，点击播放器底部「字幕」按钮只打开或关闭这个悬浮层；视频下方的独立「实时字幕」始终逐句跟随当前字幕并自动换行显示完整句子。旧的两行压缩段落摘要对 B站资料不再显示，其下方是「选择段落」和完整长文。播放时控制栏会在鼠标空闲约 3 秒后自动隐藏，移动鼠标或按键即可唤回。
3. 在「当前段落」完整长文中选中文字，可在右侧「伴读」就选中内容提问；也可直接问“刚才这一段是什么意思”“结合当前字幕解释一下”。
4. 点击播放器底部「弹幕」打开设置：调整弹幕显示区域、字体大小、速度、不透明度、同屏/频率限制、屏蔽词等；点击「字幕」只打开或关闭视频画面内的悬浮字幕，视频下方实时字幕不受影响。
5. 在「当前段落」卡片的下拉框中选择任意原文段落：选项显示“时间 · 内容预览”，当前段完整文字在下方自动换行显示。切换段落会同步让播放器定位到该段起点，右侧伴读也会切到对应上下文；卡片右侧仍可添加该段笔记。

嵌入 DeepTutor 后有两条并行的时间轴：**实时字幕**来自 B站细粒度字幕轨，逐句跟随 `video.currentTime`，显示在视频下方的独立字幕栏，始终可见；播放器的「字幕」按钮只开关画面底部的悬浮字幕。**DeepTutor 原生时间轴**保留导入时的压缩段落用于检索、段落选择和伴读上下文，不参与逐句高亮，也不再以旧的两行摘要列表出现在视频下面。直接打开 `/embed` 独立预览时，同一「字幕」按钮同样只开关悬浮字幕。

### 对话工具

| 工具/动作 | 用途 |
| --- | --- |
| `bilibili_subtitles(action="login_start")` / `login_status` / `logout` | 开始扫码、查看登录状态、退出 |
| `import_source(source, scope)` | 一步下载并导入：`scope="all"` 全部P，`scope="current"` 当前P（缺省第1P）；助手在用户未指明范围时应先询问 |
| `import_to_library(source, pages, mode)` | 将已缓存字幕导入；默认 `mode="native"`，`text` 仅旧式纯文本兼容 |
| `download_subtitles(source, pages)` | 兼容入口：只缓存字幕，不自动导入 |
| `list_pages(source)` | 兼容入口：查询分P元数据 |

## 权限与数据

- Cookie 仅保存在 DeepTutor 运行数据目录的插件私有目录，不写入仓库、日志或工具返回给模型的内容。
- 操作台只监听 `127.0.0.1`，静态资源由系统 Python 标准库提供，不引用远程脚本或字体。
- 播放器与弹幕设置保存在当前浏览器的 `localStorage`；清除站点数据会恢复默认设置。
- 插件需要访问官方 `passport.bilibili.com`、`api.bilibili.com`、B站字幕/弹幕 CDN 和视频流 CDN；不会将登录凭据发送到非 B站域名。

## 已知边界

- 只读取 B站已有轨道字幕；没有字幕轨道时无法从音频生成字幕。
- B站视频流的画质、可用编码和链接时效由官方接口与账号权限决定，本插件不保证所有视频都能获得 720P 或相同封装；不能绕过会员、付费、登录或地区限制。
- 弹幕为轻量本地实现，不移植完整第三方弹幕引擎，不包含 VIP 彩色/特殊动画或UP主识别。画面内字幕和弹幕位置以播放器布局为准，不同窗口大小可调整。
- `tools/patch_deeptutor_embed.py` 针对 DeepTutor 1.7.7 的编译产物；升级 DeepTutor 后可能需要更新钩子并重新应用。未应用补丁时，DeepTutor 会继续使用原来的官方 iframe。
- 请通过 `tools/patch_deeptutor_embed.py --apply` 更新播放器桥接，不要只手工替换同名 JS；该命令会生成新的内容哈希文件名并更新清单，重启 DeepTutor 后生效。若仍停在旧页面，关闭标签页后重新打开即可。

## 开发

```powershell
$env:PYTHONPATH = (Get-Location).Path
python -m unittest discover -s tests -t .
node --check deeptutor_bili_subtitles/embed_assets/danmaku-policy.js
node --check deeptutor_bili_subtitles/embed_assets/player.js
node --check deeptutor_bili_subtitles/panel_assets/panel.js
python -m build
```

测试覆盖：链接/分P解析、字幕轨道与缓存、导入桥、精简操作台与令牌校验、弹幕模式/字体/权重过滤与限流、播放器嵌入、双时间轴实时字幕与进度桥、阅读区模块布局与缓存失效、以及托管版操作台优先使用活动 `runtime` 数据根的回归测试。当前为 **77 项 Python 测试**，另有弹幕策略和进度桥的 Node 回归测试。真实安装与浏览器验证记录见 [docs/verification.md](docs/verification.md)。

## 许可

本项目自身以 MIT 许可证发布。它是第三方插件，与哔哩哔哩官方或 DeepTutor 官方没有隶属关系；不得用于侵犯版权、绕过访问控制或违反平台规则。

## 第三方与致谢

- [DeepTutor](https://github.com/HKUDS/DeepTutor)（Apache-2.0）：本项目是其第三方插件，使用其公开的插件、阅读资料和导入接口；`tools/patch_deeptutor_embed.py` 为本项目编写，仅在本机对已安装的 DeepTutor 编译前端做可逆适配补丁，不修改或再分发上游源码。DeepTutor 的许可证继续适用于宿主及其代码。
- [BiliSail](https://github.com/CKopoer/BiliSail)（GPL-3.0）：弹幕设置项和显示策略参考了它的观看体验；本项目中的 `danmaku-policy.js` 是为现有纯时间轴数据独立编写的实现，没有复制、链接或再分发 BiliSail 源代码，也不包含 BiliSail 桌面客户端。此处保留明确的思路来源和许可致谢。
- [Segno](https://github.com/heuer/segno) 1.6.6（BSD-3-Clause）：用于在本机生成 B 站扫码登录二维码，由安装器作为独立依赖获取，未复制进本仓库。
- 视频和音节字幕、弹幕均来自哔哩哔哩服务的现有数据或用户账号可访问的媒体流；本项目不包含第三方视频、字幕、弹幕素材，也不包含官方 SDK 或未公开接口源码。

完整说明见 [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md)。
