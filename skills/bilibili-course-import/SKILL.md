---
name: bilibili-course-import
description: 将哔哩哔哩网课（BV 号、视频链接或 b23.tv 短链）导入 DeepTutor 的「沉浸式阅读」，选择全部P或指定分P，并核对导入是否完整。用户说要把 B站课程、网课、BV 视频导入 DeepTutor，问怎么导入网课，或要求补齐已有课程字幕时使用。只读取 B站已有字幕轨道，不下载视频、不做语音识别或 OCR。
license: MIT
metadata:
  tags: deeptutor, bilibili, course-import
---

# 导入 B站网课到 DeepTutor

目标：把一门 B站网课导入 DeepTutor 的原生「沉浸式阅读」，可以在自建内嵌播放器里看视频、实时字幕和弹幕，并用右侧伴读提问。插件只读取 B站已有字幕轨道，不下载完整视频、不做 ASR/OCR，不绕过会员、付费、登录或地区限制。

## 硬性规则

- 不向用户索要密码、Cookie、access_key 或令牌；登录只能由用户本人在 B站手机 App 扫码确认。不要输出、记录或复制这些凭据。
- 不自行决定范围。用户没有明确说“全部P”或“只导入此P”时，先问清楚再调用导入。
  - `全部P` → `scope="all"`。
  - `只导入此P` / 当前这一P → `scope="current"`。链接 `?p=N` 指第 N P；没有 `p` 参数时 `current` 是第1P。
  - 用户点名“只导入第 N P”但链接没有 `p=N` 时，用两段式：先 `download_subtitles(source, pages="N")`，成功后 `import_to_library(source, pages="N", mode="native")`。不要把它误当成“全部P”或默认第1P。
  - 只有 1 个分P时，全部P和此P等价，可直接用 `scope="current"`，并说明这是单P视频。
- 不先调用 `download_subtitles` 再调用 `import_source`；`import_source` 已经包含按需下载缓存、原生导入和结果校验。
- `import_source` 可能下载并导入几十个分P，耗时可达数分钟。给终端足够超时；中途超时不要并发重跑，先检查已有缓存/结果，再复用缓存继续。
- 不为了升级或重试而卸载插件、删插件数据、清登录态或清字幕缓存。插件缺失、禁用或版本错误时，转去读 `deeptutor` 技能的安装/修复流程，或项目 README 的「一键部署（交给 Agent）」。
- 只报告真实成功。`success=true` 不一定是完整成功，必须看 `metadata.complete`、已导入页数和失败/待处理页；有失败项时逐项说明，不把部分成功说成全部成功。
- 没有字幕轨道就如实告诉用户这门课所选分P无法导入。不要擅自改走本地语音识别、OCR 或其它绕过路线；可询问是否改试其它分P。

## 固定路径

本工作区默认安装在 `D:\Program Files\DeepTutor`，正在使用的数据根是 `D:\Program Files\DeepTutor\runtime`，不要改用仓库目录或另建 `data`。

```powershell
$dt = 'D:\Program Files\DeepTutor'
$runtime = Join-Path $dt 'runtime'
$env:DEEPTUTOR_HOME = $runtime
$dtd = Join-Path $dt '.venv\Scripts\deeptutor.exe'
$pluginId = 'io.github.furinaese.bilibili-subtitles'
```

每条新终端都要重新设置 `$env:DEEPTUTOR_HOME`。若工作区换位置，先用 `deeptutor` 技能确认实际 runtime 与插件安装位置，不要照搬不匹配的路径。

## 第一步：确认插件、登录和运行状态

1. 读取插件信息并解析安装环境：

```powershell
$info = & $dtd plugin info $pluginId | ConvertFrom-Json
if ($info.status -ne 'enabled') { throw 'B站字幕助手未启用，先按 deeptutor 技能修复插件安装' }
$py = $info.installation.python_path
if (-not $py -or -not (Test-Path -LiteralPath $py)) { throw '找不到插件隔离 Python；不要猜路径，先重新 plugin info' }
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
```

   `$info.installation.venv_path` 必须位于实际 `$runtime\data\user\plugins\io.github.furinaese.bilibili-subtitles\versions\...` 下；本机当前为 0.7.8。不要直接硬编码其它版本环境。

2. 优先用 DeepTutor 给助手暴露的 `bilibili_subtitles` 工具。如果没有该工具而是从工作区编码助手操作，调用已安装插件的 worker CLI：

```powershell
$request = @{
  operation = 'execute_tool'
  arguments = @{ action = 'login_status' }
} | ConvertTo-Json -Compress -Depth 6
$response = $request | & $py -m deeptutor_bili_subtitles.worker | ConvertFrom-Json
$response.result.metadata.state   # logged_in / pending_login / logged_out
$response.result.metadata.username
```

3. 如果没登录：启动/打开本机操作台 `http://127.0.0.1:8768/`，点「扫码登录 B站」，让用户用 B站手机 App 本人扫码并在手机确认；随后再查 `login_status` 等待变成 `logged_in`。不要替用户扫、不要索取密码或 Cookie、不要打印二维码来源字符串以外的认证数据。

   操作台没启动时，从**该版本隔离环境**启动（只监听本机回环 8768）：

```powershell
$pyw = Join-Path (Split-Path $py -Parent) 'pythonw.exe'
Start-Process -FilePath $pyw -ArgumentList '-m','deeptutor_bili_subtitles.panel','--port','8768','--no-browser' -WindowStyle Hidden
# 然后用 Invoke-WebRequest 检查 http://127.0.0.1:8768/api/state 返回 200
```

4. 看网课还需要 DeepTutor Web、后端和该操作台运行。检查 `http://127.0.0.1:8001/health`、`http://localhost:3782/chat`、`http://127.0.0.1:8768/api/state`。需要启动时按 `deeptutor` 技能/项目 README 用正常的 `Start-DeepTutor.cmd` 或 `deeptutor start`，不要换端口、起替代服务或杀无关进程。操作台只用于本机播放和扫码，若未启动会表现为视频一直加载。

## 第二步：明确来源与范围

- 接受 `BV1...`、`https://www.bilibili.com/video/BV...`（可带 `?p=N`）、`https://b23.tv/...` 短链。保留链接里的原始 `p` 参数；只给 BV 号时默认没有指定分P。
- 不确定有多少分P或标题是什么，可先只读查询 `list_pages(source)`；它是兼容入口，不会导入。
- 用户只说“帮我把这个网课导入 DeepTutor / 导入这个链接”而没给 scope：
  - 多P视频：先问“这个视频有 N 个分P，要导入全部P，还是只导入链接指定的第 X P？”；
  - 单P视频：可告知“单P视频，按此P导入”，用 `scope="current"`；
  - 用户已经明确说“全部/整门课/所有P”则直接 `all`；明确说“只导这个P/当前P”则 `current`。

## 第三步：执行导入

### 一步式：全部P或链接指定的这一P

如果当前环境确实暴露了插件工具：

```text
bilibili_subtitles(action="import_source", source="BV号或原链接", scope="all" 或 "current")
```

否则通过已安装隔离环境调用同一个 worker：

```powershell
$source = 'BV1mN411r7VM'        # 或完整 B站 / b23.tv 链接，保留 ?p=N
$scope = 'current'              # 仅在已明确范围后选 all 或 current
$request = @{
  operation = 'execute_tool'
  arguments = @{ action = 'import_source'; source = $source; scope = $scope }
} | ConvertTo-Json -Compress -Depth 6
$response = $request | & $py -m deeptutor_bili_subtitles.worker | ConvertFrom-Json
$r = $response.result
$r.success
$r.metadata.complete
$r.metadata.imported_pages
$r.metadata.failed_pages
$r.metadata.pending_pages
$r.content
```

`force` 默认是 false，会复用已有字幕缓存；除非用户明确要求强制重取，否则不要传 true。不要在 `import_source` 外再重复下载。若直接 CLI 超时，不要启动第二次并发导入；先查课程是否已经出现在 DeepTutor，或等待/检查插件状态后用缓存继续。

### 两段式：用户只想要任意一个指定分P

当用户说“只导入第 N P”而链接没带 `?p=N`：

1. `download_subtitles(source, pages="N")`：下载所选 P 的已有字幕/弹幕到本机缓存。
2. 确认结果的 `success` 与 `metadata.failed`/`pending_pages`；只有该 P 实际成功后才继续。
3. `import_to_library(source, pages="N", mode="native")`：把已缓存轨道导入原生定时视频资料。不要用 `mode="text"`，它只是旧式纯文本兼容。

对应的 `arguments` 字段名是 `action`、`source`、`pages`、`mode`；只有确需强制重新下载时才传 `force=true`。

## 第四步：核对结果并交付

- `r.success=false`：不要报告成功。读取 `r.content` 与 `$r.metadata.error_code`：
  - `INVALID_INPUT` → 还没有明确 `all` 或 `current`，补问用户；
  - `NO_SUBTITLES` → 所选分P没有可用字幕轨道，说明实际原因，可询问是否改试其它分P；
  - 登录失败/过期 → 让用户重新扫码，再查 `login_status`；
  - 链接无法解析、网络/B站接口失败 → 请用户核对原链接后重试，不猜一个 BV 号。
- `r.success=true`：报告课程标题、范围、成功导入的 P 数/总 P 数、工作区标识，并检查 `metadata.complete`。
  - `complete=true`：明确说已全部导入成功。
  - `complete=false` 或有 `failed_pages`/`pending_pages`：逐项报告未导入或未处理的分P与原因，不承诺全部成功；缓存/已导入的P仍可正常使用。
- DeepTutor 里的可见结果：让用户打开「学习 → 沉浸式阅读 → 已导入课程」，或由有浏览器能力的助手打开结果中的 `workspace_id` 对应阅读页。页面应出现课程标题、可选分P的视频/实时字幕/弹幕，以及右侧伴读。只有真的看到页面并播放过，才能说“已验证能播放”；仅导入 API 成功时，只报告导入成功。
- 成功交付时用用户能理解的简短结果：导入了几P、课程名、有无失败、到哪看；不要贴 Cookie、Cookie 文件路径内容、令牌或大段内部日志。

## 常见收尾

- 导入后如果视频一直显示「正在加载视频流…」，先确认 8768 操作台进程和 `/api/state` 正常、登录未过期，再按 `deeptutor` 技能排查；不要重复导入。
- 新导入的资料若没有出现，先确认导入响应的 `workspace_id` 与对应 DeepTutor runtime，再刷新页面；不要删库或重置工作区。
- 以后改插件版本/界面补丁是维护任务，不属于本技能；本技能只负责把课程完整、可验证地导入。
