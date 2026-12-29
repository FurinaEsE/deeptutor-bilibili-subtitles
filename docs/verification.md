# 验收记录

本页记录实际执行过的验证。最新源码版本：**0.7.10（修正启动范围：仅随 DeepTutor 启动，不是 Windows 登录自启）**；验证日期：2026-12-29。0.7.7 及更早版本的界面与功能记录保留在下方作为基线；其中 BiliSail 能力已在 0.6.0 移除。

## 0.7.10 随 DeepTutor 启动，移除 Windows 登录自启

- **需求与更正**：用户明确“打开 DeepTutor 时候，这个插件一起启动，不是让你开机自启动”。因此正确生命周期是：`Start-DeepTutor.cmd` 启动 DeepTutor 时，一并启动当前启用版本插件的本机字幕操作台；`Stop-DeepTutor.cmd` 同时停止操作台。Windows 登录不应启动 DeepTutor 或插件。
- **清理真实登录项**：确认 v0.7.9 误建的 `Startup\DeepTutor.lnk` 指向 `wscript.exe //B //NoLogo D:\Program Files\DeepTutor\scripts\Start-DeepTutor-Autostart.vbs` 后，仅删除这个本插件自建快捷方式与 VBS；没有触碰同目录的 Rainmeter、v2rayN 等其它项目，`HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 无本插件匹配项。
- **代码修正**：移除 `tools/autostart/Start-DeepTutor-Autostart.vbs.template`。`tools/install_deeptutor_autostart.ps1` 只复制控制台生命周期助手并幂等补全 `Start-DeepTutor.cmd` / `Stop-DeepTutor.cmd` 钩子，不再创建登录快捷方式；若旧链接与启动器确为本插件所建则清理。`panel.py --install-shortcut` 只创建桌面与开始菜单快捷方式，不再创建 Startup 静默启动项。README、社区投稿记录、技能说明、版本与回归测试同步到 0.7.10；旧版本 CHANGELOG 仅作为历史记录保留。
- **自动化（2026-12-29）**：使用带运行依赖的开发环境执行 `python -m unittest discover -s tests -q`，**77 项通过**；`node --test tests\embed_bridge_test.js tests\danmaku_policy_test.js` 通过；两个随包 PowerShell 脚本均解析成功、无语法错误。
- **安装器实机验收**：在真实 `D:\Program Files\DeepTutor` 重跑修正版安装器，输出 `Startup script already includes the subtitle console hook.`、`Stop script already includes the subtitle console hook.`、`Integration scope: DeepTutor launcher only; no Windows sign-in shortcut was created.`。运行前后 Startup 目录只有 `desktop.ini`、`Rainmeter.lnk`、`v2rayN.exe.lnk`，没有 DeepTutor 项；旧 `scripts\Start-DeepTutor-Autostart.vbs` 不存在。
- **非卸载升级与重启实测**：最终候选 wheel 用 `deeptutor plugin install --sha256` 就地升级到 `runtime\data\user\plugins\io.github.furinaese.bilibili-subtitles\versions\0.7.10\venv`，随后 approve/enable；`plugin info` 为 `version=0.7.10, status=enabled`，没有清空用户数据。先运行 `Stop-DeepTutor.cmd`，返回 `DeepTutor stopped.` / `Local embedding service stopped`，四个端口均无监听。仅运行 `Start-DeepTutor.cmd`，不运行任何登录自启脚本：11500 于 3.98 秒、8768 于 11.24 秒、8001 于 11.78 秒、3782 于 13.87 秒就绪。`http://127.0.0.1:8768/api/state` 返回 HTTP 200，`version=0.7.10, logged_in=true, busy=false`，账号仍为“薄荷的逗猫棒”；8001/health、3782/chat、11500/health 均返回 200。8768 的实际监听进程命令行为 `...\versions\0.7.10\venv\Scripts\pythonw.exe -m deeptutor_bili_subtitles.panel --port 8768 --no-browser`。
- **最终产物（2026-12-29）**：`deeptutor_bilibili_subtitles-0.7.10-py3-none-any.whl` **89,900 字节**，SHA-256 `049936c487cb53ada235a16fa3b357f0f0a9b1134f49d3b5ae85fb258f77e4d5`；`deeptutor_bilibili_subtitles-0.7.10.tar.gz` **143,995 字节**，SHA-256 `bf7d3931b4a732a1f0b07f0ca7143d185f8c06be2105a971e059cd9980ebfb92`；`SHA256SUMS.txt` 230 字节。wheel 元数据版本为 0.7.10，确认包含修正后的 `panel.py` 与隔离运行依赖，安装后的代码文件与最终 wheel 一致（仅安装器生成的 RECORD 元数据随安装而异）；源码包含修正后的安装器、控制台助手、README/CHANGELOG、测试，且不包含旧 VBS 模板。`tools/install_deeptutor_autostart.ps1` 的备份文件仍保留为安装历史。
- **边界**：本轮修正仅涉及启动归属、安装方式与对应文档；界面实现（贴底悬浮字幕、独立白色逐字实时字幕卡、选择段落、可展开资料名、伴读并排、模块开关和滚动布局）沿用此前已验收版本，本页保留其真实历史记录。v0.7.9 Release 曾包含错误的 Windows 登录自启说明，v0.7.10 发布后以新版为准。本页后续不声称未经实测的额外浏览器项目。

## 0.7.7 贴底悬浮字幕、可展开资料名与伴读分栏

- **需求**：用户要求画面内悬浮字幕贴住视频窗口下边界，关闭控件后仍停留在底部；资料名称被截断时不再依赖原生 `title` 提示，而是提供可操作的展开控件；打开伴读时与视频并排而不是覆盖。随后用户明确要求视频下方白色“实时字幕”卡保持 0.7.4 的行为，其他两项不变。
- **实现**：`embed_assets/player.js` 用实际字幕元素的 `offsetHeight` 写入 `--subtitle-height`；`player.css` 将 `.subtitle-frame` 贴底、控制栏置于字幕上方、弹幕与设置面板使用同一预留高度。`embed_bridge.js` 保留 0.7.4 的细粒度 `caption` 状态与下方白卡。`tools/reading_ui.js` 限定在阅读器内：把伴读面板设为流式并排布局；对资料菜单中宽度超出一行的名称提供 `▾ 展开完整资料名` / `▴ 收起完整资料名` 按钮，只展开该条名称，不选择或切换课程，短名称不添加按钮。
- **缓存修复**：仅重写 DeepTutor 已加载的 `1241` 内容脚本不足以让浏览器重新读取；`tools/patch_deeptutor_embed.py` 同时为播放器适配器与 `7764` 阅读器生成内容寻址新文件名，并更新 webpack 运行时映射及清单。最终真实页面引用 `webpack-...` → 新的 `1241`、`7764` 文件，旧引用不再生效。
- **自动化**：开发环境 `python -m unittest discover -s tests -q` **71 项通过**；`node tests/embed_bridge_test.js`、`node tests/danmaku_policy_test.js` 通过；4 个 JS 文件语法检查、Python `compileall`、`git diff --check` 通过。测试覆盖贴底、字幕高度避让、白卡与悬浮层解耦、版本查询参数及资料名折叠。
- **真机验收**：认证 Edge 中实际打开 P2 课程。贴底字幕显示在播放器内部下沿，控制栏出现时上移避让，播放约4秒后控件和底部遮罩自动隐藏而字幕保留。资料菜单长名称右侧显示展开按钮，点击第一项后完整名称换行展开为多行、图标变为收起、当前 P2 勾选保持不变。恢复白卡后页面同时显示下方「实时字幕」白卡和画面底部悬浮字幕，文字逐句同步；打开伴读时右侧栏位于独立列，阅读区缩窄，没有遮罩压暗或覆盖。
- **边界**：折叠按钮只改变名称展示，不触发课程切换；视频下方的独立实时字幕由「字幕」按钮之外的状态持续更新，播放器的「字幕」按钮只控制画面内的悬浮层。重新打包前保留 0.7.4 的用户数据、登录态与界面基线。
- **安装态验收（2026-12-25）**：最终 wheel 经 DeepTutor `plugin install --sha256` 安装到新的隔离环境 `versions\0.7.7\venv`，随后批准并启用；`plugin info` 返回 `version=0.7.7, status=enabled`。用正式启停脚本重启后端口 3782/8001/11500 恢复，独立面板从新安装环境启动，`/api/state` 返回 `version=0.7.7, logged_in=true`，账号仍为“薄荷的逗猫棒”。没有卸载旧版本或清除字幕数据。
- **最终产物**：`deeptutor_bilibili_subtitles-0.7.7-py3-none-any.whl` **85,673 字节**，SHA-256 `06c34f936026cd00522782bca79390b4140c538faac6f9dd7baff2bc9b895067`；`deeptutor_bilibili_subtitles-0.7.7.tar.gz` **121,478 字节**，SHA-256 `2bb46040c9b2b2584e5ee3d819d7fa780db33c050ef55d1fed8c36a3cacf3522`。sdist 已核对包含 `tools/reading_ui.js`、`tools/patch_deeptutor_embed.py` 与其他源码/测试；wheel 元数据版本为 0.7.7。

## 0.7.4 恢复原布局，字幕开关与下方实时字幕解耦

- **需求与回滚**：用户要求恢复 DeepTutor 原布局，并明确播放器「字幕」按钮只负责打开或关闭视频画面内的悬浮字幕，视频下方实时字幕保持不变。v0.7.3 的全局快捷入口属于未发布的本地实验，已整体撤回并留在本机 stash；不随本版本发布，也未写入 DeepTutor 根布局。源码基线回到已发布的 v0.7.2，只保留本次字幕开关修正。
- **实现**：`deeptutor_bili_subtitles/embed_assets/player.js` 移除内嵌模式强制隐藏悬浮字幕的分支，`subtitleEl.hidden = !subtitlesVisible;`：默认显示，点「字幕」仅切换这一层；状态消息继续携带当前细粒度 `caption`。`tools/embed_bridge.js` 对正常播放状态始终执行 `showLive(String(m.caption||""),true,true)`，不再用 `captionsEnabled` 隐藏下方卡片。DeepTutor 原段落选择器和完整正文卡片保留。
- **自动化**：使用携带 `segno` 等依赖的插件运行环境执行 `python -m unittest discover -s tests`，**70 项全部通过**；`node --test tests/embed_bridge_test.js tests/danmaku_policy_test.js` **2 项通过**。新增回归断言确认 `captionsEnabled:false` 时下方卡片仍显示当前句。
- **真实浏览器验证**：使用独立认证的 Headless Edge 打开迁移后的 P6 课程页并等待播放器就绪；父页面有「实时字幕」「选择段落」，没有「B站字幕操作台」全局入口。直接检查内嵌播放器：初始 `overlayHidden=false`、字幕按钮 `aria-pressed=true`，当前句为“那你比方说这个这个就是极小值”；点击「字幕」后 `overlayHidden=true`、`aria-pressed=false`；再次点击恢复为 `overlayHidden=false`、`aria-pressed=true`。在集成页面里点击关闭悬浮字幕后，父页面仍保留可见的「实时字幕」与「选择段落」，且无 JavaScript 异常。用户亦独立确认：悬浮层与下方实时字幕相互独立，下方继续逐句同步。
- **边界**：自动化过程中多次启动的桌面 Edge 测试窗口曾出现白屏或渲染进程无响应；同一服务在干净认证浏览器中加载正常，不能把陈旧测试窗口的状态当作功能通过证据，亦没有据此判定补丁损坏。最终安装与发布校验见本节末尾补记。
- **最终安装验收（2026-12-25）**：最终 wheel 经 `deeptutor plugin install --sha256` 安装到新的隔离环境 `data\user\plugins\io.github.furinaese.bilibili-subtitles\versions\0.7.4\venv`，随后 `approve`、`enable`；旧版本目录保留，没有执行卸载，原账号和字幕数据继续可用。用 DeepTutor 根目录正式启停脚本重启，后端 `/health`、前端、嵌入服务 `/health` 均返回 200，字幕面板 `/api/state` 返回 `version=0.7.4`、`logged_in=true`；页面 HTML 只引用原布局，无实验布局或旧适配器引用。针对这一最终安装再次运行真实认证浏览器检查：父页面 `hasLive=true, hasSelector=true, hasShortcut=false`；内嵌播放器就绪 `ready=4`、初始 `overlayHidden=false, toggle=true`；点击后 `overlayHidden=true, toggle=false`，父页面仍 `hasLive=true, hasSelector=true`；重开后恢复显示，异常数 0。最终发布产物：wheel 85,763 字节，SHA-256 `b1363127481005bed85f050c727fe934748989fff4bf0fa483a7d1114e947dd9`；sdist 117,500 字节，SHA-256 `92b5035f7561b4e8c8a06e18d44fd4a8b05e9ccfe3c1d85e1b5f18906bfd9ced`。

## 0.7.2 更干净的视频区域

- **需求**：用户在实际观课时指出旧的两行压缩段落预览仍会截断，并且播放器左上课程抬头与右上「实时字幕 · 弹幕」徽标重复占位。用户要求保留上一版逐句实时字幕、完整当前段落和段落选择器，同时删除旧两行摘要，并隐藏视频顶部抬头。
- **实现**：`tools/patch_deeptutor_embed.py` 新增可逆/幂等的 `CAPTION_LIST_OLD → CAPTION_LIST_HIDDEN` 替换，只有 `source_kind == "bilibili"` 时才跳过旧的两行摘要列表，其他资料来源保持原样。`embed_assets/index.html`、`player.css`、`player.js` 删除 `.topbar`、`#title`、`.live-tag`、`.live-dot`、`.shade-top` 以及标题赋值；弹幕层从画面顶部开始排布。版本统一为 **0.7.2**，静态资源带 `?v=0.7.2`。
- **自动化**：隔离开发环境 `python -m unittest discover -s tests -q` **70 项全部通过**；`node --test tests/embed_bridge_test.js tests/danmaku_policy_test.js` 两项通过。新增测试覆盖旧摘要列表仅在 B站来源隐藏、重复应用补丁幂等、嵌入页不含旧标题/徽标/顶部遮罩；三个浏览器 JS 文件和补丁脚本通过 `node --check`。
- **安装态**：最终 wheel 安装到宿主 `data\user\plugins\io.github.furinaese.bilibili-subtitles\versions\0.7.2\venv`，批准并启用；安装环境 `__version__ == "0.7.2"`。重启后 3782/8001/11500/8768 正常；不设置 `DEEPTUTOR_HOME` 直接启动安装版操作台，`/api/state` 返回 `version=0.7.2`、`logged_in=true`、`username=薄荷的逗猫棒`。DeepTutor 首页实际引用的 `webpack-81950e668b12f6f9.js` 将模块 `1241` 映射到新的内容寻址文件 `1241.15999cfac7accffa.js`；服务返回的嵌入 HTML 引用 `?v=0.7.2`，其源码不再含标题、顶栏、徽标或顶部遮罩，CSS 也不含 `.topbar`、`.shade-top` 和旧的 `top: 38px` 偏移。
- **真机验收**：真实 Edge 强制刷新后，P6 课程页从上次的 26:35 恢复，视频左上课程抬头、右上「实时字幕 · 弹幕」徽标与顶部遮罩全部消失，画面内没有重复叠字。视频下方原先被截断的两行压缩摘要不再显示；仍保留完整「实时字幕」卡片、以时间＋内容预览显示的「选择段落」下拉列表，以及其下方自动换行的完整段落正文。播放中控件自动隐藏、实时字幕继续逐句更新；随后画面更新到 28:04，选择器/当前段同步到 28:04，卡片显示新当前句。验证结束时保留在课程页，未改动字幕或弹幕设置。
- **最终产物**：`deeptutor_bilibili_subtitles-0.7.2-py3-none-any.whl` **85,592 字节**，SHA-256 `a13acdf3323d084a2b3da78bf38b8f285bfef401cc419d89de989558c2177522`；`deeptutor_bilibili_subtitles-0.7.2.tar.gz` **116,594 字节**，SHA-256 `1586e131eb3f02ff9d32fd6846804435f4b93d04dd0169088921a0fade4bf9db`。安装态使用的是同版本候选包（SHA-256 `9cdcb9905f83e6db1a092acdd66cf417792c5cf297cfcb23a9a7c4564f70bb4e`），与最终包解包后的文件内容相同，仅归档时间戳不同。sdist 已核对包含 `tools/`、`tests/`、`MANIFEST.in`、`THIRD_PARTY_NOTICES.md` 和更新后的 CHANGELOG；wheel 元数据版本为 0.7.2，包含更新后的播放器与补丁工具。

## 0.7.1 段落选择器、完整长文与播放控件自动隐藏

- **需求与保留边界**：用户要求修复“当前段落”卡片只显示时间/长段被单行截断的问题，改为可选择段落、显示完整正文；播放时底部控件自动隐藏、鼠标移动再显示；同时清理无引用文件并明确第三方署名。保留 v0.6.1 的双时间轴实时字幕与原生压缩段落，不恢复 BiliSail、UP 主特判或彩色屏蔽。
- **实现**：`tools/patch_deeptutor_embed.py` 将完成的原始卡片替换为原生 `select`（选项显示时间＋内容预览）并保留片段笔记；切换选项调用阅读器原有的段落定位回调，因此视频跳到该段起点、活动段落和右侧伴读同步更新。当前段落正文用 `white-space: pre-wrap` 与 `overflow-wrap: anywhere` 完整显示。`embed_assets/player.js` 仅在正常播放、未拖动、未打开设置时，从最后活动起约 3 秒后加 `controls-hidden` 淡出控件并隐藏光标；暂停、结束、打开设置、指针/触摸/滚轮/按键恢复。版本统一为 `0.7.1`。
- **清理与声明**：核对 `library_import.py`（worker 宿主导入）、`host_import.py`（宿主导入子进程）、`store.py`（嵌入与持久化）等仍有调用，保留；BiliSail 相关实现已删。新增 `THIRD_PARTY_NOTICES.md` 纳入 wheel/sdist 许可文件，分别声明 DeepTutor（Apache-2.0 宿主/只对本地安装编译产物打可逆补丁）、BiliSail（GPL-3.0，只作早期体验研究，没有源码/二进制/runtime 依赖；当前弹幕策略为独立实现）、Segno（BSD-3-Clause，QR 依赖）以及 Bilibili 服务数据边界。该声明不构成法律意见。`MANIFEST.in` 明确把 `tools/`、测试、许可与说明纳入 sdist。
- **自动化**：源码隔离环境 `python -m unittest discover -s tests -t .` **70 项通过**；`node tests/embed_bridge_test.js`、`node tests/danmaku_policy_test.js`、三个浏览器 JS `node --check`、Python `compileall` 全部通过；补丁源码经 `node --check`。新增 `tests/test_store.py` 两项测试证明快捷方式从托管 venv 启动时优先解析安装目录旁的 `runtime` 活动数据根，而显式 `DEEPTUTOR_HOME` 仍优先。修正打包清单后 sdist 确认含 `tools/patch_deeptutor_embed.py`、`tools/embed_bridge.js`、第三方声明与 `MANIFEST.in`。
- **安装与数据保留**：v0.7.0 候选安装后发现快捷方式数据根选择问题，随即提升为 0.7.1 并新增回归测试；最终宿主隔离环境 `versions/0.7.1/venv` 中 `__version__ == "0.7.1"`、播放器含自动隐藏逻辑、嵌入 HTML 引用 `?v=0.7.1`。升级前后保留原登录与 12P 字幕缓存；最终**不设置** `DEEPTUTOR_HOME`、从安装环境启动独立操作台，`/api/state` 返回 `version=0.7.1`、`logged_in=true`、`username=薄荷的逗猫棒`。停止旧服务、重装并应用匹配补丁后，8001/3782/11500/8768 恢复监听，后端 ready、嵌入健康、前端页面均返回 200。
- **真机段落选择**：真实 Edge 打开工作区的第六讲资料（32:44，恢复到 20:39）。底部已出现下拉框「选择段落」，可见 23 个选项，格式为“时间 · 内容预览”；当前段正文在下方以多行完整显示（自动换行，无省略号）。在展开列表中实际选择 `10:22 · 极值拐点以及渐近线…` 后，播放器进度显示 10:22、页面 Bilibili 标题跳到 10:22、当前段卡片更新到 10:22，实时字幕变成该处当前句“凹凸区间”；再选回 `20:39` 时，播放器/标题/正文/实时字幕均同步恢复。也验证键盘在聚焦的下拉框内更改选项并确认后，视频与页面切到末尾段 `32:32`，控件显示 `32:32/32:44`。
- **真机自动隐藏与实时字幕**：在 20:39 处点击播放，等待约 5 秒后截图确认底部字幕/弹幕/设置/进度条整段控件已隐藏且视频继续前进；随后向视频区域发送鼠标移动，底部控件恢复显示，播放时间到 21:07，实时字幕也随实际播放由“同学就是我的X分之一”更新为“它无限的接近于某一个函数Y等于C”。再点击暂停后，时间停在 21:54，暂停图标、进度 21:54/32:44、底部控件保持可见；页面滚动到下方能看到选择器和 7 行完整长文。测试结束保持暂停。
- **最终产物**：`deeptutor_bilibili_subtitles-0.7.1-py3-none-any.whl` **85,717 字节**，SHA-256 `98b864af09f39a1bb5e2d460c3bf723caa762545d7d015e812e67a545e5fda60`；`deeptutor_bilibili_subtitles-0.7.1.tar.gz` **115,926 字节**，SHA-256 `35751d57c56ef5b89fb6162ff61202423f1135e290607076c7b723943c8acb9b`。wheel 含第三方声明，sdist 含 `tools/`、`MANIFEST.in` 和第三方声明。最终安装态使用的同版本候选包只比发布包少 README 测试计数这一项元数据；运行源码一致，以发布包的哈希为准。

## 0.6.1 双时间轴：视频下方实时字幕

- **需求**：用户指出原压缩段落的单行预览太长会被截断，且希望下方实时字幕跟随播放器「字幕」控件里的细粒度当前句；同时保留 DeepTutor 原本压缩段落的时间轴，不能把它切成细句而丢掉原有内容。最终坚持“两条时间轴并行”，未修改 `host_import.py` 的压缩导入，P1 原生资料保持 32 段/1,305 条原始 cues。
- **自动化**：源码隔离环境执行 `python -m unittest discover -s tests -v`，**66 项全部通过**；`node tests/embed_bridge_test.js` 返回 `embed_bridge_test: ok`，`node tests/danmaku_policy_test.js` 返回 `danmaku policy tests passed`。覆盖实时字幕默认开启、播放状态携带 `caption/captionsEnabled`、正常进度不触发回跳、字幕开关同步、非法来源忽略、父容器替换幂等与缺失报错、二次升级缓存失效。
- **真机验收（v0.6.1 安装态）**：升级到运行时实际使用的 `runtime` 数据根并重启后，8001/3782/11500/8768 正常，面板版本 0.6.1 且已登录。真实 Edge 打开课程 `BV1mN411r7VM` P1：视频下方出现原生页面之外的独立「实时字幕」卡片，画面内没有重复叠字。播放至 38:25→38:47→39:09→39:55→41:24→42:22→44:23 时，卡片文字分别变为当时播放器当前句（例如“是不是接近于常数常数”→“有上界又不能超过这个M”→“而要比较这两项的大小”→“是不是因为这个极限存在等于一个常数嘛”），未在原来每 80 多秒的大段边界才切换；卡片完整显示句子，视频下方原压缩两行和“当前段落”仍随原段落更新（如 38:25→39:55→41:24→42:54→44:23）。
- **控件联动实测**：点击播放器「字幕」关闭，UIA 可访问性树中“实时字幕”节点数由 1 变为 0，下方卡片消失而原压缩段落仍在；再次打开后卡片恢复并立即显示当时的当前句“是不是因为这个极限存在等于一个常数嘛”。测试结束已暂停播放。
- **缓存与补丁**：补丁将 DeepTutor 适配器原位升级至 31383 字节，为二次升级生成新模块映射 `1241 → 75db89ed8ec9b964` 和新 runtime 内容寻址文件名，默认 Edge 新页面加载后显示新版 UI。
- **最终产物**：最终文档定稿后重建 `deeptutor_bilibili_subtitles-0.6.1-py3-none-any.whl`（**82,125 字节**，SHA-256 `712874fa621c7f331e7e46a514eb3cf2538047c9a07f013c9c14d32fa28b2f23`）和 `deeptutor_bilibili_subtitles-0.6.1.tar.gz`（**94,306 字节**，SHA-256 `b24da6dce51af0cff287ea77530544ecce880813c329f466298395d6bedadd03`）。

## 0.6.0 精简操作台、导入范围询问与可配置弹幕

- 源码层面的自动化测试共 **64 项 Python 测试通过**（`python -m unittest discover -s tests`）；弹幕策略与播放进度桥另用 Node 测试验证，Python 编译和播放器/策略/操作台 JavaScript 语法检查通过。
- 精简后的操作台只保留登录/退出、粘贴链接、选择导入全部P或当前P。测试覆盖首页无旧分P浏览/下载/BiliSail 路由、会话令牌与同源校验、导入范围非法值拒绝、各范围传入的页码及新页面静态资源。真实安装后的浏览器点击验收在本节末尾补记。
- `import_source` 覆盖全部P、当前P（有/无 `?p=`）、显式范围、非法范围和不存在的分P；`import_to_library` 默认原生模式，BiliSail 动作、模块和相关测试已删除。
- 弹幕只做轻量显示增强：保留原始文字、时间和颜色，顶部/底部保留，其余模式按滚动显示；支持不透明度、显示区域、全局字号、速度、类型开关、每秒上限、同屏上限、重复合并、最低权重、关键词屏蔽等浏览器本地设置。按用户要求不提供彩色屏蔽，也不做完整第三方引擎或UP主特殊显示。
- 嵌入 DeepTutor 时，画面内重复悬浮字幕默认关闭，保留下方阅读区原生时间轴通过 `postMessage` 的真实播放时间自动跟随；字幕按钮仍可手动打开/关闭画面内层。直接打开 `/embed` 默认显示画面内字幕。
- **最终安装态**：v0.6.0 已由宿主 `deeptutor.exe plugin install --sha256 ...` 安装、启用；停止并重启后 8001/3782/11500/8768 均正常，登录态保留。完整重启后的真实浏览器操作台显示已登录；输入 `BV1mN411r7VM` 点导入→选“导入全部P”，实际返回 **12/12 分P成功**，课程工作区共12份原生材料。页面无旧分P浏览、单独下载或 BiliSail 入口。
- **真实浏览器与回退修复**：默认 Edge 曾因 `/_next/static/chunks` 的 immutable 同名脚本缓存继续运行旧桥。现在补丁会内容寻址重写 chunk 和 runtime 文件名并更新清单；重启后 HTTP 首页确认只引用新 runtime，默认 Edge 重开课程后画面为干净的新版，下方时间轴与当前段落正常显示，重复悬浮字幕默认关闭。独立干净实例直接检查运行副本及播放器：连续播放从 `1773s` 到 `1869s`，跨过 `29:33→31:02` 字幕边界，当前段正确切换、回退0次、子播放器收到的后续 `seek` 命令0次，无 `seeking`/重新缓冲循环。进度桥的 Node 回归测试覆盖“正常播放只推进、不重发定位；只有待确认跳转才重试”。默认 Edge 缓存失效后复测从32:31继续正常播放，画面和下方字幕区均已加载。
- 0.5.1 曾默认开启画面内悬浮字幕；该默认行为已被0.6.0取代。更早的0.3.0 BiliSail 与0.2.0原生定时导入记录仅作回归基线。

## 0.5.0 自托管内嵌播放器

- `deeptutor_bili_subtitles/embed.py` 与 `embed_assets/` 提供本机 `/embed` 页面与播放器 API；仅对已登录账号获取 B站既有视频流、字幕和弹幕。真实取流得到 `quality=64`（720P）的 MP4，视频流约 119 MB，字幕 1,305 句、弹幕 7,200 条。
- 隔离 Headless Edge 159 实测：视频加载完成且 readyState=4、duration≈2760.1 秒；播放后 `video.currentTime` 从 90 前进到 94.45，字幕从“我们用洛必达法则啊”变为“非常的嗯熟悉是吧”，弹幕真实上屏；开关、拖动到约 273 秒及暂停均生效，无运行时异常。
- `tools/patch_deeptutor_embed.py` 只替换 DeepTutor 1.7.7 编译产物里的 Bilibili 视频适配器函数，保留字节级原始备份并同时更新包内与 `runtime/data/user/runtime/web` 的运行时副本；本次实际核对服务返回 30130 字节且包含 `embedded:"1"` 桥接参数。
- 嵌入模式下隐藏播放器内的字幕叠层，保留 DeepTutor 原生的视频下方逐句字幕/当前段落与右侧伴读；`postMessage` 回传 `currentTime`、`duration`、`playbackRate` 并响应 `seek`、`play`、`pause`、`setRate`。
- 80 项自动化测试通过，覆盖取流响应、字幕/弹幕解析、嵌入页面、令牌校验、错误映射与版本。

## 环境

- Windows 11；DeepTutor 1.7.7 完整 wheel 安装；宿主 `.venv` 为 Python 3.14.6。
- 插件由 DeepTutor 插件管理器安装到自己的隔离环境，运行时依赖只有 `segno==1.6.6`。0.3.0 的 BiliSail 桥只使用 Python 标准库；BiliSail 是另行安装、独立运行的 Windows 桌面程序（本次为 1.3.4001）。
- 真实登录使用测试者本人的 B 站账号，在本机通过手机 App 扫码完成。本记录不包含 Cookie、设备标识或完整私有字幕。

## 自动化测试与构建

在仓库根目录运行：

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe -m unittest discover -s tests -t . -v
.\.venv\Scripts\python.exe -m build
```

- 结果：**57 项单元测试通过**（`Ran 57 tests in 0.366s ... OK`，0.3.0 源码候选）。
- 覆盖 BV/URL/短链解析、分P选择、字幕轨道优先级、字幕 CDN 主机校验、逐句时间清洗与 `cues.json` 缓存、默认原生导入、旧式纯文本兼容、导入桥、Markdown 安全、无脚本页面、前端资源契约，以及 BiliSail 可执行文件定位、进程去重、非阻塞启动参数、只读进度查询、字幕时间匹配、格式化与错误提示。
- 用 DeepTutor 1.7.7 的 `parse_manifest` 与 `parse_frontend_page_manifest`/`resolve_frontend_page_asset` 验证了真实安装清单和页面资产。
- 单元测试使用本地假数据和 mock，不代表对 B 站接口稳定性的保证。

## 0.4.1 可视化操作台

- **界面与边界**：DeepTutor 的插件 `frontend_page` 运行在 `CSP connect-src 'none'; frame-src 'none'` 的沙箱中，且其插件路由只返回 JSON；无法在该页面里直接驱动启动本机服务、B站登录、DeepTutor 导入或 BiliSail。因此 0.4.1 随插件提供一个独立的本机网页「B站字幕操作台」：标准库 `ThreadingHTTPServer` 仅监听 `127.0.0.1:8768`，静态资源打包在 wheel 里，无 Node 或外部 CDN。插件自己的 DeepTutor 页面只加一张指向该地址的提示卡，原有扫码流程仍保留。
- **自动化**：`node --check deeptutor_bili_subtitles/panel_assets/panel.js` 通过；`unittest discover -s tests -v` 在安装版 0.3.0 的隔离环境（Python 加载当前源码）运行 **71 项测试通过**（`Ran 71 tests in 0.611s ... OK`）。新增 14 项操作台测试覆盖首页/资产、CSP、状态脱敏、同源与会话级随机令牌校验、非法输入、分P选择、原生/纯文本导入路由、自动分批的剩余分P、无进展提示、不泄密错误以及 BiliSail 当前上下文路由。
- **源码预览在真实浏览器中的验收**：使用 `python -m deeptutor_bili_subtitles.panel --port 8768 --no-browser` 启动候选源码，在 Windows Edge 中打开 `http://127.0.0.1:8768/`。页面正确显示已登录账号昵称「薄荷的逗猫棒」、12 个已下载分P的课程卡片、扫码/退出入口、课程输入框、BiliSail 和读取进度按钮，布局在 2560×1392 桌面无溢出遮挡。
- **实际点击**：在可访问性树中把 `BV1mN411r7VM` 填入课程输入框并点击「查看分P」，界面成功列出 UP 主、标题、12/12 个分P、各P时长、字幕条数和已缓存标记；在「只看某门课」自动填入该 BV 后点击「读取当前进度」，得到针对性的“BiliSail 本地进度里还没有 BV1mN411r7VM”提示；清空该输入再次点击，界面成功读取到 BiliSail 最近的真实进度行（随机首页预览 BV、时长约 21 秒前保存、00:00 续播点），并按“这个视频没有字幕缓存”给出下载字幕的下一步提示。该 BiliSail 记录是应用首页预览的零位置记录，不是对真实课程播放逐句同步的证明。
- **未冒称完成的验收**：可交互点击验证先在候选源码服务器上完成，随后又用真实安装版的快捷方式启动并验证页面加载。可视界面没有对真实付费/直播等未支持内容、跨机访问或所有二维码过期分支进行新的端到端认证；这些由单元边界测试或上游状态机兜底。操作台只调用本机已经验证的插件动作，不新增解析算法、视频下载、ASR/OCR 或 BiliSail 修改。

### 0.4.1 最终安装态

- 最终打包前修正了操作台对令牌的说明文案（令牌是会话级随机值，不是一次性），将修正版定为 **0.4.1** 并重新生成带蓝色提示卡的插件页面。用开发环境的构建工具生成并校验 `deeptutor_bilibili_subtitles-0.4.1-py3-none-any.whl`（**91,269 字节**，SHA-256 `089993322600d854d6d1fafe031dc32f7e204c96ae9d779808cbd08d15de0130`）和 sdist（108,915 字节，SHA-256 `fc4236ef6e0c3670688389e442b0a430b4615b7db01e37b253f83e7748d749c8`）。构建输出列出的 wheel 文件包含 `panel.py`、`panel_assets/{index.html,panel.css,panel.js}` 以及更新后的 `frontend/index.html`。
- 停止预览服务、DeepTutor 和本地嵌入服务并确认 8768/3782/8001/11500 没有监听，然后用宿主 DeepTutor 1.7.7 的 `plugin install --sha256 <wheel hash>` 安装。安装返回 `action="installed"`、`version="0.4.1"`，随后 `plugin approve` 与 `plugin enable` 成功；`plugin info` 显示 `status="enabled"`、`distribution="managed"`，隔离环境是 `runtime\data\user\plugins\io.github.furinaese.bilibili-subtitles\versions\0.4.1\venv`。
- 重启 DeepTutor 与本地嵌入服务；实测 `http://localhost:3782/` 最终返回 200、`http://127.0.0.1:8001/health/ready` 返回 200、本地嵌入 `http://127.0.0.1:11500/health` 返回 200。用安装环境自己的 `python.exe` 导入确认路径在 `versions\0.4.1\venv\Lib\site-packages\deeptutor_bili_subtitles`、`__version__ == "0.4.1"`，且 wheel 的三份操作台静态资源与含蓝色提示卡的 `frontend/index.html` 确实存在。
- 用安装环境执行 `python -m deeptutor_bili_subtitles.panel --install-shortcut`，实际创建 `C:\Users\Cannee1\Desktop\B站字幕操作台.lnk`、开始菜单同名快捷方式和 Startup 目录的 `--no-browser` 静默启动快捷方式（目标均为安装的 `versions\0.4.1\venv\Scripts\pythonw.exe`）。通过真实桌面快捷方式启动后，`http://127.0.0.1:8768/api/state` 返回 200：`version=0.4.1`、`logged_in=true`、`username=薄荷的逗猫棒`、已缓存下载 1 项；监听进程为安装环境的 `pythonw.exe`。Edge 中实际显示安装版页脚「DeepTutor 插件 v0.4.1」和 12/12P 的原生课程缓存，非旧预览版本。DeepTutor 中已登录浏览器访问插件页面时继续由宿主鉴权，未在文档中记录任何会话凭据。
- 升级只替换插件与静态页面，原 B站登录态、字幕缓存、DeepTutor 原生工作区和 BiliSail 配置均保留。发布前**没有**用真实账号通过操作台执行退出登录、再下载课程或再导入 DeepTutor 等有外部副作用的操作；这些按钮到已持久化动作的衔接由 14 项操作台测试覆盖，底层登录、字幕下载、原生导入和伴读则由前序真实端到端验收覆盖。界面真机点击验收实际执行的是只读的「查看分P」「读取当前进度」与页面/资源加载。

## 0.3.0 BiliSail 原生窗口与进度桥

- **能力边界**：DeepTutor 1.7.7 的 reading extension 只能返回四类固定扩展卡片，插件 `frontend_page` 的资源 CSP 为 `connect-src 'none'; frame-src 'none'`。因此 0.3.0 不在 DeepTutor 网页内嵌 BiliSail，也不替换 DeepTutor 自己的阅读器；它提供原生桌面窗口的启动与最近字幕的伴读上下文。
- **启动实测**：本机 `D:\Program Files\BiliSail\bilisail.exe` 通过 Windows 卸载注册项（`DisplayVersion=1.3.4001`）自动发现。先确认运行中进程会被识别且同 PID 不重复启动；随后停止一个测试启动的进程，调用 BiliSail 桥的 `launch_bilisail()`，在独立进程中启动 `bilisail.exe`；系统报告该进程 `MainWindowTitle=BiliSail`、`Responding=True`。再次从工具 worker 调用 `bilisail_open` 返回 `already_running: true` 和同一个 PID。
- **本地化编码**：在中文 Windows 上，`tasklist` 的空结果包含系统代码页字节（不是 UTF-8）。启动器以 bytes 捕获后用 `locale.getpreferredencoding(False)` 解码，再按 CSV 解析；修复后真实进程列表返回具体 PID，未出现解码异常。
- **真实数据库**：BiliSail 首次实际启动后创建 `C:\Users\Cannee1\AppData\Roaming\dev.bilisail\BiliSail\bilisail.sqlite`。桥梁先确认 `playback_progress` 表存在；当应用自动记录一条首页预览记录后，真实 worker 的 `bilisail_current` 成功返回该行的 BV、CID、标题、`position_seconds=0.0`、`duration_seconds=1637.474`、保存年龄与 freshness，并正确报告 `transcript.reason="MISSING_CUES"`，提示只下载对应分P。此路径使用 SQLite `mode=ro` 与 `PRAGMA query_only=ON`，没有向 BiliSail 的库写入任何内容。
- **未冒称实时或已完成真实播放匹配**：上述真实记录来自应用首页预览（位置 00:00），不是测试者完整播放并在非零位置对照缓存字幕的记录。非零位置的分P/CID 匹配、当前句/上下句与缺缓存提示由临时 SQLite 的模拟记录和真实字幕缓存的自动化测试验证；本次不把“已在真实 BiliSail 中逐句跟随”宣称为已验收。启动器也不传未经证实的命令行深链参数。

### 0.3.0 最终安装态

- 完整测试为 **57 项通过**；构建得到 `deeptutor_bilibili_subtitles-0.3.0-py3-none-any.whl`（55,873 字节，SHA-256 `e2489f13ef4554b19f4d81974e8aef06d1ceb95dbc58146cce602468c4e53368`）与对应 sdist。wheel 文件清单确认包含新增的 `deeptutor_bili_subtitles/bilisail.py`，以及更新后的 worker、清单和页面。
- 停止 DeepTutor 与本地嵌入服务、确认相关监听端口关闭后，以宿主 DeepTutor 1.7.7 的插件管理器安装该 wheel，校验 SHA-256 后返回 `action: "installed"`、`version: "0.3.0"`；隔离环境位于 `runtime/data/user/plugins/io.github.furinaese.bilibili-subtitles/versions/0.3.0/venv`。重新批准声明的权限并启用，`plugin info` 为 `version: "0.3.0"`、`status: "enabled"`、`distribution: "managed"`。
- 重启本地嵌入服务与 DeepTutor；嵌入健康接口正常，后端 `http://127.0.0.1:8001/health/ready` 返回 200、前端 `http://localhost:3782/` 返回 200。
- 在源码仓库之外用上述隔离环境的 Python 导入，路径指向 `versions/0.3.0/...`，`__version__ == "0.3.0"`。工具 schema 同时包含 `bilisail_open` 与 `bilisail_current`。实际安装态 worker 的 `bilisail_open` 返回成功、`already_running=true` 与真实 PID；`bilisail_current` 成功读出真实零位置记录，并给出缺少该视频字幕缓存的提示。0.2.0 留下的登录态、字幕缓存和原生工作区未改动。

### 0.2.0 安装态（历史基线）

- 停止 DeepTutor 和本地嵌入服务后，用宿主 `deeptutor plugin install` 安装最终构建的 `deeptutor_bilibili_subtitles-0.2.0-py3-none-any.whl`，安装器返回 `action: "installed"`，校验的 SHA-256 与构建产物一致。随后 `plugin approve` 声明权限、`plugin enable` 启用；`plugin info` 显示 `version: "0.2.0"`、`status: "enabled"`、`distribution: "managed"`，安装环境位于宿主 `runtime/data/user/plugins/io.github.furinaese.bilibili-subtitles/versions/0.2.0/venv`。
- 重启本地嵌入服务与 DeepTutor；`http://127.0.0.1:8001/health/ready` 返回 200，`http://localhost:3782/` 返回 200。
- 在不包含源码仓库的工作目录运行该隔离环境的 Python，导入路径确认为安装目录的 `versions/0.2.0/venv/Lib/site-packages/deeptutor_bili_subtitles`，`__version__ == "0.2.0"`；HTTP 状态接口返回的版本也为 0.2.0。此前保存的账号状态仍为 `logged_in: true`。调用已安装的 `import_to_library(source="BV1mN411r7VM", pages="1-12")` 返回 `success: true`、`mode: native`、`native_timed: true`、导入 12 个分P、工作区材料数 12、缺失 0，目标仍是同一个原生工作区；重复导入没有产生副本。
- 升级并重启后刷新真实 Web 界面，工作区、逐句时间轴及此前真实的伴读回答仍保留。升级前的浏览器验证截图与上述安装态 worker 验证互补：前者证明 Web 界面、B站 iframe 和伴读链路，后者证明交付的 wheel 和重启后的实际安装环境。

## DeepTutor 1.7.7 真实验收

1. **真实登录与字幕读取（0.1.x 起沿用）**：用插件页面的官方二维码由手机扫码确认；`list_pages` 成功返回测试课程 `BV1mN411r7VM` 的 12 个分P。`download_subtitles` 成功读取 12 个分P全部已有轨道，新增结果为 `[1..12]`、失败列表为空，共 **12,215 条字幕**（各P 1,305 / 678 / 13 / 1,183 / 740 / 943 / 1,758 / 1,304 / 1,473 / 1,572 / 1,235 / 11）。这些来自 B 站播放器返回的字幕轨道，没有下载视频或运行 ASR。0.2.0 在已有 Markdown 缓存上自动补齐了原始 `cues.json`，完整时间轴随后用于原生导入。
2. **原生导入数据结构**：在真实运行目录 `D:\Program Files\DeepTutor\runtime` 上，把备份后的原生时间轴通过 0.2.0 的 `host_import.py` 写入宿主阅读书库。新建 `B站原生播放｜《高等数学(上)》6小时速成课 | 框框老师…` 工作区，12 个分P全部为 `render_mode=video`、`source_kind=bilibili`、`mime=text/vtt`、`status=ready`，带规范分P URL、封面和时长。共 **303 个原生单元（逐句时间轴分段）**；逐页条数为 32 / 16 / 1 / 29 / 20 / 23 / 41 / 31 / 37 / 39 / 33 / 1。导入耗时约 1.66 秒；旧的 2 个纯文本工作区（各 12 份）保留，迁移前 2 个工作区、24 份材料，迁移后 3 个工作区、36 份材料。
3. **时间轴与伴读上下文**：逐页检查了宿主存储的返回结构。第 1 P 原稿 1,305 句被归并成 32 段，`outline`、`unit_references`、`texts` 均为 32 项；第 1 段定位到 `#t=0`（00:00），后续包括 `#t=90`（01:30），最后一段到 `#t=2750`（45:50），原字幕文字保留。第 12 P 只有 1 段并定位到 `#t=0`。这些引用是 DeepTutor 原生播放器与伴读使用的页面定位。
4. **真实 Web 界面**：在 Edge 中打开迁移后的 `http://localhost:3782/learning/reading/<原生工作区>?workspace=`。界面显示「B站原生播放｜《高等数学(上)》…」、B站嵌入播放器（标题、总时长 46:01 及播放控件）、12 个分P（从中文原文 “01_第一讲…” 的标题切换为原生 `Bilibili · MM:SS` 头部），右侧为伴读。初次点击 `01:30` 后点播放器播放，画面与计时到 `02:11`；之后点击 `02:59`，资料头和嵌入播放器重新定位为 `02:59`（刷新后仍停在该处）。实测点击时间戳会切换当前段落并让 B站嵌入播放器从所选时刻重新加载，播放仍由 B站自己的 iframe 控制。
5. **原生界面里的真实伴读**：在右侧输入「这一课里，函数极限的七种未定式分别是什么？请标注字幕时间。」发送后，DeepTutor 返回表格，列出 \(0/0, \infty/\infty, 0\cdot\infty, \infty-\infty, 1^\infty, 0^0, \infty^0\) 七种并附可点击的 `00:00`、`01:30`、`19:14` 等字幕时间；界面用量约 7.3k tokens。伴读回答依据已导入的原生字幕单元，不是靠视频画面识别。
6. **限制透明**：原生播放器由上游嵌入，B站会按网络/登录态/平台策略决定是否允许播放；页面明确保留「在官方页打开」的退路。核心播放器当前不向页面稳定回报实时播放位置，原生界面也会提示「这个播放器不会回报播放进度，因此当前段落跟随下方的控件，而不是视频本身。」因此本版本把**点击逐句时间轴定位播放器**作为可用交互，不把持续自动跟随播放当作已验证能力；伴读的回答基于字幕文本，不能看到视频帧、幻灯片、动画或烧录硬字幕。
7. **权限与隐私**：扫码用 B站官方流程，Cookie 只保存在插件私有数据目录，不出现在工具结果、日志、仓库或本文档。未读取浏览器 Cookie，未把会话或凭证提交到仓库；静态状态页无脚本、无遥测。

## 0.1.x 历史基线

0.1.2 完成公开仓库首次发布与 28 项测试；其验收证明登录、12 个分P字幕下载、旧式 Markdown 阅读导入、基于正文的伴读问答与权限边界可用。0.2.0 保留这些功能并用默认原生导入取代纯文本作为新导入路径，仍支持显式 `mode="text"`。旧纯文本工作区不会被自动改写或删除。

## 明确的限制

- 端到端在 Windows + DeepTutor 1.7.7 上验证；macOS/Linux 和其他 DeepTutor 版本未做真机测试。
- 原生嵌入播放器依赖 B站允许嵌入以及网络可达；失败时可在 B站官方页观看，字幕稿/伴读仍可使用。实时进度自动跟随不是可靠的能力，当前段落应在时间轴中手动点选。
- BiliSail 联动是**两个独立窗口并排**，不是 DeepTutor 内嵌 BiliSail 的原生播放器；真正播放由用户安装的 BiliSail 负责。`bilisail_open` 仅启动本机已安装的 Windows 程序（macOS/Linux 未实测），不会自动定位某个 BV；插件清单 v1 没有独立的进程启动权限项，这是显式工具调用并已在 README 披露。
- `bilisail_current` 只读 BiliSail 的本地续播检查点（应用约每 5 秒或暂停时写入），可能滞后、暂停后不更新或显示旧视频；它不是读取播放器内存，也不保证实时逐句跟随。本轮真实验证覆盖应用发现、实际启动、空表/零位置记录读取与缺少字幕提示；非零位置的真实播放匹配仍需实际播放对应课程后观察，不能把模拟测试当成真机端到端播放证明。
- 只抽已有字幕。登录失效、平台改接口、风控或视频没有字幕时，工具会给出错误或空结果；缺字幕的视频不会因升级到原生模式而自动获得字幕。
- 未做长时间登录保持、限流、并发下载、互动视频、直播、番剧、付费内容或 DRM 场景验证。

## 0.7.8 阅读器布局与显示模块验收

- **真实运行版本**：最终 wheel 安装到 `runtime/data/user/plugins/io.github.furinaese.bilibili-subtitles/versions/0.7.8/venv`；`plugin info` 返回 `version: 0.7.8, status: enabled`。重启后 `/api/state` 返回 `version: 0.7.8, logged_in: true`，原账号仍是「薄荷的逗猫棒」。后端健康接口、前端和字幕控制台均为 HTTP 200。
- **真实页面**：Edge 打开课程 `rw_7e4458bd6969431a850d5baee9986faa` 后，顶部显示「显示模块」，5 个复选框默认全部勾选；视频、实时字幕、选择段落纵向排列。页面提供两个独立滚动条，外层滚动轨道完整可见。
- **滚动与堆叠**：浏览器级测试（1476×908）中阅读列 `scrollHeight=1526px`、`clientHeight=820px`，从顶部滚动到 `scrollTop=706/706`，笔记编辑器和 14 条字幕搜索结果均能滚到视口内，模块矩形无交叠。
- **展开状态**：点击「为当前片段添加笔记」后编辑器高约 158px；字幕搜索返回 14 处匹配、高约 482px；五模块仍依次堆叠、间隔正常，没有互相覆盖。关闭再打开模块不会重置其他模块或当前滚动位置。
- **显示开关**：取消勾选“笔记”只隐藏笔记编辑器与添加按钮，字幕搜索和其他模块保留；“字幕搜索”隐藏后笔记仍显示；实时字幕和视频也可分别独立隐藏；重新勾选全部恢复为可见。偏好保存在本机 `localStorage` 的 `deeptutor-bilibili-reader-modules-v1`。
- **兼容与回归**：长资料名采用单行省略加 **▾ / ▴** 展开按钮（不使用标题悬浮提示）；伴读保持并排停靠；画面内贴底悬浮字幕保留，视频下方 0.7.4 的白色逐句「实时字幕」卡也保留。73 项 Python 测试与 2 组 Node 测试通过。

## 0.7.9 DeepTutor 登录自启验收（已撤回，仅历史记录）

> **此版本的启动行为不符合需求，请勿安装。** v0.7.10 已改为仅随 DeepTutor 的 `Start-DeepTutor.cmd` 启动，并由安装器清理本插件误建的 Windows 登录启动项。下面的记录仅说明 v0.7.9 当时实际做过什么，不代表当前版本行为。

- **故障原因**：只启动 DeepTutor 主服务时，独立字幕操作台的 `127.0.0.1:8768` 没有监听；浏览器内嵌 iframe 因此显示“127.0.0.1 拒绝连接”，不是 DeepTutor 后端或 B站登录故障。
- **实际改动**：新增 `scripts/bilibili-panel-control.ps1`（按已启用插件动态定位 Python、启动/停止/查看状态）和隐藏 VBS 启动器；`Start-DeepTutor.cmd` 启动主服务后启动操作台，`Stop-DeepTutor.cmd` 停止主服务后也停止操作台。原脚本先备份。用户 Startup 文件夹只创建 `DeepTutor.lnk`，不用单独的插件自启入口。启动器在登录或原地升级时对 `plugin info` 的短暂竞争最多重试 20 秒，再报告插件未启用等真实配置错误。
- **停止再自启（最终 v0.7.9 wheel）**：先经 `Stop-DeepTutor.cmd` 停止全部服务并确认监听清空，再仅启动 `DeepTutor.lnk`；计时得到 `11500@4.5s、8768@11.2s、8001@12s、3782@13.6s` 全部就绪。`8001/health`、`8001/health/ready`、`3782/chat`、`8768/api/state`、`8768/embed?...` 均 HTTP 200；状态为 `version: "0.7.9", logged_in: true`、账号“薄荷的逗猫棒”。升级刚完成后的第一次冷启曾因注册表竞争漏启操作台；重跑 helper 与第二次完整停止/自启周期均成功，因此补上重试并重新打包。
- **真实浏览器**：用未复用缓存的 headless Edge 打开已导入课程，确认 iframe 指向 `http://127.0.0.1:8768/embed?...&embedded=1`，页面无“拒绝连接”；视频画面正常显示，画面内的贴底字幕、下方独立白色「实时字幕」卡及段落选择正常更新。
- **边界**：验证的是 Windows 当前用户“登录后自启”（Startup 快捷方式加隐藏启动器），没有强制物理重启；若旧标签仍保留旧 DOM，只需刷新或重新打开。
