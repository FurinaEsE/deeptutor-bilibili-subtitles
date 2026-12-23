# 验收记录

本页记录发布时的验证方式和环境。后续版本应在 GitHub Release notes 中写出差异。

## 基线环境

- Windows 11，DeepTutor 1.7.7 完整 wheel 安装
- 宿主环境：DeepTutor 自带 `.venv`，Python 3.14.6
- 插件隔离环境由 DeepTutor 插件管理器创建，只安装清单依赖 `segno==1.6.6`
- B 站账号：用户本人在本机用手机 App 扫码确认；不将任何会话写进仓库、日志或本记录

## 自动化单元测试

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe -m unittest discover -s tests -t . -v
```

覆盖面：

- BV 号/URL/短链解析、分P选择器边界、字幕轨道优先级、字幕 CDN 主机校验；
- 扫码状态机（等待/已扫描/已过期/成功）、结果不回显密钥、缓存账号不请求网络；
- 下载、跳过已有文件、`force` 重新拉取、无字幕/需登录提示、42 秒预算和续跑列表；
- 鉴权失败中止、导入委托与失败不崩溃、导入前必须先下载；
- Markdown 去换行/时间戳/文件名安全、页面 XSS 转义、静态无脚本页面与前端资源契约。

## 宿主验证（安装真实插件之后）

在 DeepTutor 运行目录下，设置 `PYTHONUTF8=1` 与 `PYTHONPATH` 指向本仓库根，然后：

1. 用 `deeptutor.plugins.manifest.parse_manifest` 校验 `deeptutor_bili_subtitles/deeptutor.plugin.json`。
2. 用 `deeptutor.plugins.frontend.parse_frontend_page_manifest` 和 `resolve_frontend_page_asset` 校验打包后的页面清单和资产。
3. 运行 `deeptutor plugin state`、`deeptutor plugin info io.github.furinaese.bilibili-subtitles`，确认已批准、启用、兼容且记录安装环境。
4. 从 DeepTutor 配置的 DeepSeek 模型发起真实对话，确认工具 `bilibili_subtitles` 可见并可调用。
5. 用真实课程 `BV1mN411r7VM`（12 个分P，中文 AI 字幕）测试扫码登录、列分P、下载、再次下载跳过、导入沉浸式阅读。
6. 打开 DeepTutor 的插件页面，确认登录态显示、二维码页面可访问且无脚本。
7. 直接调用 DeepTutor 阅读能力（指定 `reading_workspace_id`、`material_id` 和 `timed_media_viewport.time_seconds`），确认回答引用本视频字幕并有时间戳，不把插件下载目录当作唯一证据。
8. 运行 `deeptutor doctor --json`、读取后端 `/health/ready` 与前端首页，确认服务仍健康。

验收结果以对应 GitHub Release 的说明为准；不要把带有 Cookie、账号 ID 或完整私有字幕的日志附到 issue 中。
