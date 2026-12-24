# Changelog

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
