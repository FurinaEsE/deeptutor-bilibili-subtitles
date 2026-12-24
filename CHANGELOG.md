# Changelog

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
