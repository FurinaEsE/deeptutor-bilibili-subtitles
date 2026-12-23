# 验收记录

本页只记录实际执行过的验证。验证日期：2026-12-24。后续版本应在 GitHub Release notes 中写出差异。

## 环境

- Windows 11；DeepTutor 1.7.7 完整 wheel 安装；宿主 `.venv` 为 Python 3.14.6。
- 插件由 DeepTutor 插件管理器安装到自己的隔离环境，运行时依赖只有 `segno==1.6.6`。
- 真实登录使用测试者本人的 B 站账号，在本机通过手机 App 扫码完成。本记录不包含 Cookie、设备标识或完整私有字幕。

## 自动化测试与构建

在仓库根目录运行：

```powershell
$env:PYTHONPATH = (Get-Location).Path
.\.venv\Scripts\python.exe -m unittest discover -s tests -t . -v
.\.venv\Scripts\python.exe -m build
```

- 结果：**28 项单元测试通过**（`Ran 28 tests ... OK`）。
- 覆盖 BV/URL/短链解析、分P选择、轨道优先级、字幕 CDN 主机校验、扫码状态、下载/续跑/失败处理、导入桥、Markdown 安全、无脚本页面及前端资源契约。
- 另用 DeepTutor 1.7.7 的 `parse_manifest` 与 `parse_frontend_page_manifest`/`resolve_frontend_page_asset` 验证了真实安装清单和页面资产。
- 单元测试使用本地假数据和 mock，不代表对 B 站接口稳定性的保证。

## DeepTutor 1.7.7 真实验收

1. **安装与启用**：安装 `deeptutor_bilibili_subtitles-0.1.2-py3-none-any.whl`；审阅权限后 `plugin approve`、`plugin enable`，`plugin state` 显示版本 `0.1.2`、状态 `enabled`。重启 DeepTutor 后前端 HTTP 200，后端 `/health/ready` HTTP 200。
2. **真实模型对话调用**：在 DeepTutor 的聊天能力里让模型调用 `bilibili_subtitles(action="login_status")`。0.1.1 安装态实测工具确实被调用，模型根据工具结果回答当前已登录；0.1.2 保留同一工具定义并在真实 DeepTutor 中显示为已启用（单元测试覆盖工具定义）。
3. **真实扫码与分P**：用插件页面显示的官方二维码由手机扫码确认。随后 `list_pages` 成功返回测试课程 `BV1mN411r7VM` 的 12 个分P。
4. **真实字幕下载**：`download_subtitles` 成功，12 个分P的新增结果为 `[1..12]`、失败列表为空。写入 12 份带时间戳的 Markdown，本地生成计数共 **12,215 条字幕**（各P 1,305 / 678 / 13 / 1,183 / 740 / 943 / 1,758 / 1,304 / 1,473 / 1,572 / 1,235 / 11）。这些仅来自 B 站播放器返回的字幕轨道，没有下载视频或运行 ASR。
5. **真实导入**：通过安装版 0.1.1 的 worker 入口调用 `import_to_library` 成功（约 1.8 秒）。DeepTutor `ReadingCatalogStore` 中可见新工作区 `B站课程｜<视频标题>` 及 12 份 `status=ready` 的阅读材料。0.1.0 曾在此步骤暴露宿主 `.venv` 路径查找问题；0.1.1 修复后复测通过，并补了 4 个单元测试。最终发布版 0.1.2 保留该修复；其改动仅为提示文案与元数据计数，安装后复验登录态和插件状态。
6. **真实阅读伴读问答**：在 0.1.1 安装态，用 DeepTutor SDK 把 `capability="reading"`、`reading_workspace_id`、`reading_material_id` 和 `timed_media_viewport.time_seconds=45` 交给 `DeepTutorApp`。回合状态为 `completed`；模型调用了 `read_material` / `reader_goto`，返回的事件源明确包含刚导入的 `01_第一讲：极限与连续（一）.md` 第 2 页，并用原字幕的 `00:00–00:45`、`02:52–03:51` 等时间点解释内容。它读取的是字幕文本，不是视频帧。
7. **无脚本状态页与权限边界**：真实 HTTP 路由和前端契约已验证；未登录的公共 HTTP 调用未获授权，插件登录数据只落在私有数据目录。未读取浏览器 Cookie，未把会话或凭证提交到仓库。
8. **0.1.2 最终复验**：重启后 `plugin state` 为 `0.1.2 / enabled`；安装版 worker 的 `login_status` 返回 `success=True, state=logged_in`，工具名 `bilibili_subtitles`；阅读工作区仍为 12 份、12 份 ready；DeepTutor doctor 必需检查全部通过，后端 `/health/ready` 与前端 `/` 均为 HTTP 200。相比实际完成上述问答的 0.1.1，0.1.2 只改了导入提示文字与 `material_count` 元数据，并有 28 项单元测试覆盖。

## 明确的限制

- 端到端是在 Windows + DeepTutor 1.7.7 上验证；macOS/Linux 和其他 DeepTutor 版本未做真机测试。
- 「沉浸式阅读」里导入的是 **Markdown 字幕课文**，不内嵌 B 站播放器、不接收实时播放进度，也没有画面/语音理解。请看 B 站原视频作为播放器，并按字幕时间点向伴读提问。
- 只抽已有字幕。登录失效、平台改接口、风控或视频没有字幕时，工具会给出错误或空结果。
- 未做长时间登录保持、限流、并发下载、互动视频、直播、番剧、付费内容或 DRM 场景验证。
