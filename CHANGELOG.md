# Changelog

## [0.6.1] - 2026-12-25

### Added

- 视频下方新增独立的「实时字幕」栏：消费播放器回传的 B站细粒度字幕当前句，逐句随实际播放时间更新；长句自动换行，不截断、不限定行数。播放器默认开启实时字幕并同步给父页面；关闭播放器「字幕」按钮时，下方字幕栏也同步隐藏，再次打开立即恢复当前句。
- 内嵌播放器不在视频画面上叠加字幕；独立打开 `/embed` 预览仍保留叠加字幕。DeepTutor 原生时间轴不改为细粒度：原有压缩段落列表与「当前段落」继续保留，用于点击定位、检索和右侧伴读，新增实时字幕不替换它。

### Fixed

- DeepTutor 补丁把 B站阅读视频容器扩展为可容纳下方字幕栏的纵向布局，字幕文本使用 `white-space: pre-wrap` 与 `overflow-wrap` 完整换行显示，不再受原单行省略宽度限制。
- 修补二次升级时的内容寻址缓存失效逻辑：更新 webpack runtime 的模块 1241 映射和所有旧 runtime/chunk 文件名引用，避免从旧版本升级后 HTML 仍指向旧脚本。

### Verification

- 源码测试共 **66 项 Python 测试通过**；弹幕策略与播放器—DeepTutor 进度/字幕桥的 Node 回归测试通过。新增补丁幂等、缺失容器报错、二次缓存失效、字幕默认开启、细句回传与控件同步测试；安装与真实浏览器记录见 [docs/verification.md](docs/verification.md)。

## [0.6.0] - 2026-12-25

### Added

- 本地可视化操作台精简为扫码登录、退出登录、粘贴视频链接和选择「导入全部P」或「只导入此P」；移除分P浏览、单独下载、旧式纯文本导入入口和 BiliSail 按钮。页面与接口只保留当前可用的精简流程。
- 新增 `import_source(source, scope)` 动作。`scope="all"` 导入全部P，`scope="current"` 只导入链接指向的当前P（无 `?p=` 时即第1P）；下载缺失内容并直接导入 DeepTutor 原生阅读资料。新动作默认全部P以兼容旧调用，但工具说明要求未指明范围时先询问用户。
- 自建内嵌播放器增加「弹幕设置」：不透明度、显示区域、字体大小、弹幕速度、弹幕类型开关、每秒上限、同屏上限、重复合并、最低权重和关键词屏蔽，设置只保存在当前浏览器本地。弹幕保留原始文字、时间和颜色，不提供彩色屏蔽。
- 弹幕解析保留每条权重，播放器按权重阈值过滤；滚屏、顶部、底部继续使用同一播放时钟，顶部/底部位置按显示区域和字号自适应。

### Changed

- 嵌入 DeepTutor 时默认关闭画面内的重复悬浮字幕，视频下方阅读区的时间轴按实际播放时间自动高亮和滚动，点击句子可定位并在右侧伴读提问；播放器内「字幕」按钮仍可手动打开画面内字幕。直接打开 `/embed` 独立预览时仍默认显示画面内字幕。
- 修复播放每秒回退：进度桥只在主动跳转尚待确认时重试定位，正常播放的进度回传不再被误当成失败跳转而反复拉回；另加回归测试覆盖连续回传。
- DeepTutor 播放器补丁改为内容寻址缓存失效：为修复后的 chunk、webpack runtime 生成新文件名并同步清单和 HTML 引用，重启后旧的长缓存脚本不会被继续加载。
- 修正弹幕模式 `0` 被误判为顶部的问题；未知模式统一按滚动处理。
- 删除 BiliSail 模块、启动/进度工具、操作台路由和对应测试；不再使用或读取 BiliSail 的播放记录。

### Verification

- 源码测试共 **64 项 Python 测试通过**，弹幕策略与播放进度桥另有 Node 回归测试并通过，Python/JavaScript 语法检查通过；最终安装态及真实浏览器验证见 [docs/verification.md](docs/verification.md)。

## [0.5.1] - 2026-12-25（历史记录，默认行为已被 0.6.0 调整）

- 嵌入模式当时默认显示视频内悬浮当前句，并保留「字幕」按钮单独开关悬浮层；DeepTutor 视频下方的逐句字幕继续按回传的播放时间自动跟随。0.6.0 已改为嵌入模式默认隐藏重复悬浮层。
- 弹幕做基础模式适配：顶部、底部保留，其余模式全部按滚动显示；保留时间、文字和颜色，字体使用播放器默认。不引入完整第三方弹幕引擎或UP主特殊显示。
- 自建播放器静态资源带版本参数，避免浏览器继续加载旧脚本；新增字幕显示、时间回传及弹幕适配测试。完整 **82 项测试通过**（0.5.1 当时记录；0.6.0 精简后套件为 64 项）。

## [0.5.0] - 2026-12-24

### Added

- 可选的本地自建播放器：`/embed` 页面通过已登录的 B站账号获取视频流，当前实测为 **720P MP4**；视频画面由插件自己的 `<video>` 播放，并支持播放/暂停、进度拖动、倍速、静音和全屏。
- 播放器以 `video.currentTime` 为唯一时钟同步弹幕；嵌入 DeepTutor 时不重复在画面内叠加字幕，逐句字幕保留下方阅读区并自动跟随高亮。
- 通过受 origin 约束的 `postMessage` 向 DeepTutor 回传真实进度和时长，支持 DeepTutor 下发跳转、播放、暂停与倍速；伴读可获取当前时间附近的字幕上下文。
- `tools/patch_deeptutor_embed.py` 对 DeepTutor 1.7.7 的 Bilibili 前端适配器做可逆、幂等的小范围替换；同时更新包内和运行时副本，保存字节级原始备份，支持 `--apply`、`--restore`、`--status`。

### Verification

- 80 项单元测试通过；隔离 Edge 真实播放实测 720P 视频流、字幕与弹幕按同一时钟变化，播放、暂停、拖动和开关均生效。发布详情见 [docs/verification.md](docs/verification.md)。

## [0.4.1] - 2026-12-24

### Added

- 新增本地可视化操作台「B站字幕操作台」：`python -m deeptutor_bili_subtitles.panel` 启动轻量 `127.0.0.1:8768` 网页界面，用鼠标完成扫码登录、查分P与时长、全选/勾选、下载、复用缓存、导入原生伴读、打开 BiliSail、读取当前进度及查看当前/上下文字幕。
- Windows 可创建桌面、开始菜单与登录启动快捷方式；DeepTutor 插件页面增加「打开本地字幕操作台」链接。服务只监听回环地址，静态资源由标准库发出，页面不引用外部脚本或字体。
- 操作台写操作使用每次启动随机生成的 `X-Panel-Token`，并校验 JSON 输入、同源 `Origin` 与 Host；私有字段经过统一脱敏后才会交给页面，错误不回传堆栈或凭据。
- `list_pages` 结果增加 UP 主和逐P时长/标题元数据，供可视界面与工具共用。

### Verification

- 单元测试扩充到 71 项；源码操作台在本机 Edge 真机检查了首页渲染、登录态展示、查看 12 个分P、读取 BiliSail 当前进度（无字幕时给出可操作提示）及无未处理前端语法错误。真实安装态与发布结果见 [docs/verification.md](docs/verification.md)。

## [0.3.0] - 2026-12-24

### Added

- 可选接入 [BiliSail](https://github.com/CKopoer/BiliSail) 桌面客户端：`bilisail_open` 按 Windows 卸载注册信息或 `BILISAIL_EXE` 定位已安装的 `bilisail.exe`，以独立进程打开原生窗口；已经在运行时只返回现有 PID，不重复启动。该动作不传猜测的深链参数，也不内嵌 BiliSail。
- `bilisail_current` 以 SQLite `mode=ro` 只读 BiliSail 的 `playback_progress`，结合插件保存的 `cues.json` 返回最近保存的 BV/分P/CID/进度、当前字幕、上下句和上下文。工具明确提示这是约 5 秒一次的续播检查点，不是内存实时时钟。
- Windows 进程检测按系统代码页解码 `tasklist` 输出，兼容中文等本地化系统；不打印任何 Cookie 或 BiliSail 设置。
- 补充 BiliSail 启动、进程去重、显式覆盖、错误提示和工具结果测试；文档披露原生窗口为外部应用、不是 DeepTutor 内嵌，以及实例/进程退出边界。

### Verification

- 本机 Windows、BiliSail 1.3.4001、DeepTutor 1.7.7：自动定位 `D:\Program Files\BiliSail\bilisail.exe`；停止后通过插件启动全新 BiliSail 进程，窗口出现且响应；运行中再次调用返回 `already_running: true` 与同一 PID。
- 真实 BiliSail 首次生成 `%APPDATA%\dev.bilisail\BiliSail\bilisail.sqlite` 后，桥接模块通过只读连接确认 `playback_progress` 表存在；空表时返回可操作的 `BILISAIL_NO_PROGRESS`。随后应用记录了一条首页预览的零位置进度，真实 worker 成功读取 BV、CID、时长与保存年龄，并正确提示该视频尚无字幕缓存；全过程未写入数据库。非零位置的真实播放匹配未冒称完成，自动化测试用临时数据库覆盖。
- 自动测试见 [docs/verification.md](./docs/verification.md)。

## [0.2.0] - 2026-12-24

### Added

- 下载时同时保存结构化原始时间轴 `cues.json`（逐句起止秒与文本），旧缓存缺失时会自动补齐；Markdown 稿继续作为可读、可搜索的正文保留。
- 默认通过 DeepTutor 宿主的 `ReadingStore.ingest_units(render_mode="video", unit="segment")` 与 `ReadingCatalogStore.upsert_material(source_kind="bilibili")` 导入原生定时媒体，带分P标题、封面、时长、逐句时间引用和可跳转大纲。
- 原生媒体复用宿主「沉浸式阅读」工作区，每个分P以规范 URL 标识，可重复导入更新同一份材料。
- 页面文案说明原生播放器和可跳转时间轴；可选 `mode="text"` 保留旧式 Markdown 纯文本导入。

### Changed

- `import_to_library` 默认使用原生定时媒体；只有显式 `mode="text"` 才创建旧的 `B站课程｜…` 纯文本工作区。
- 升级不会改写已有纯文本工作区，也不会自动删除旧资料；用户可保留旧稿并用默认模式重新导入已有课程。
- 前端静态页和版本元数据更新到 0.2.0。

### Validation

- 34 项单元测试通过，覆盖逐句时间轴清洗/缓存、默认原生导入、旧式文本兼容和宿主入口解析。
- 在真实 DeepTutor 1.7.7 运行目录中把测试课程的 12 个分P迁移为原生视频资料：12 个 `render_mode=video`、`source_kind=bilibili`、`status=ready` 的材料，共 303 段、12,215 条逐句时间轴；另在 Web 界面验证了原生播放器、时间点定位和伴读回答。细节见 [docs/verification.md](./docs/verification.md)。

## [0.1.2] - 2026-12-24

首次公开发布。

### Added

- 在 DeepTutor 插件页面中完成 B 站官方扫码登录，插件私有存储登录状态。
- 解析 BV 号、B 站视频链接和短链，列出视频分P，并选择全部分P或指定范围。
- 从已有字幕轨道生成带时间戳的 Markdown；默认优先中文人工字幕，再中文 AI 字幕。
- 通过宿主桥把字幕导入 DeepTutor 沉浸式阅读，按 BV 号创建/复用课程工作区。
- 中文扫码状态页，无脚本、无遥测；支持退出登录。
- 单元测试、构建配置、MIT 许可与安全/贡献指南。
- 真实 DeepTutor 1.7.7 环境中的扫码、下载、导入和阅读问答验收记录。

### Fixed

- 支持 Windows 安装器把宿主 `.venv` 放在 `runtime` 同级目录的布局；现在可以找到宿主 Python 并完成沉浸式阅读导入。
- 增加宿主解释器查找单元测试，并补充 `DEEPTUTOR_PYTHON` 显式覆盖入口。
- 导入结果的 `material_count` 统一报告工作区当前材料总数；使用说明明确字幕是阅读课文，不是内嵌播放器。
