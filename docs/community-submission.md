# DeepTutor 社区投稿记录

更新日期：2026-12-29（Asia/Shanghai）

## 投稿状态

| 渠道 | 链接 | 状态 |
| --- | --- | --- |
| 官方插件目录 PR | <https://github.com/HKUDS/DeepTutor/pull/3972> | 已提交，待维护者审核；**尚未收录** |
| 官方社区介绍帖 | <https://github.com/HKUDS/DeepTutor/discussions/3967> | 已发布并更新到 v0.7.10 |
| GitHub Release | <https://github.com/FurinaEsE/deeptutor-bilibili-subtitles/releases/tag/v0.7.10> | 已发布，含 wheel、源码包与 SHA256SUMS.txt |

本插件是社区维护的 MIT 开源项目，不是 HKUDS / DeepTutor 官方项目。提交 PR 不等于被审核通过；审核时间、是否接受及最终目录条目由 DeepTutor 维护者决定。

## 社区目录投稿内容

- 为延续已有审核讨论，PR 仍使用原分支 `submit/bilibili-subtitles-v0.7.2`（分支名是历史名称）；只向官方 `deeptutor/plugins/catalog.json` 的 `entries` 更新本插件一条 `deeptutor.plugin-catalog/v2` 记录，不包含其它插件或无关文件。
- 插件 ID：`io.github.furinaese.bilibili-subtitles`；版本：`0.7.10`；许可证：MIT；兼容范围：`deeptutor>=1.7.7,<2`。
- 更新提交位于提交者的 fork `FurinaEsE/DeepTutor`，具体提交与 PR 当前审核状态以 PR 页面为准。
- PR 正文披露项目边界：为在 DeepTutor 1.7.7 中获得可同步的播放器体验，使用项目自带的 `tools/patch_deeptutor_embed.py` 对宿主编译后的 B站阅读界面做可逆本机适配；本项目不修改或再分发上游源码。v0.7.10 另附带备份、幂等、可选的 DeepTutor 启动脚本集成：只有通过 `Start-DeepTutor.cmd` 打开 DeepTutor 时才启动字幕操作台，`Stop-DeepTutor.cmd` 会同时停止它；**不创建 Windows 登录自启项**。v0.7.9 误建的登录快捷方式（若存在且确为本插件所建）由安装器清理。
- 投稿时有意保留 `meta.reviewed_at` 和 `meta.reviewers` 不动；这不表示官方已审核。

## 目录制品

官方目录要求固定的可下载 wheel，URL 不跟随重定向。GitHub Release 下载地址会返回 302，因此同一个已发布 wheel 的只读副本保存在本仓库的提交中，目录条目固定到该提交的原始文件：

- 要求：`deeptutor-bilibili-subtitles==0.7.10`
- wheel：`deeptutor_bilibili_subtitles-0.7.10-py3-none-any.whl`
- 大小与 SHA-256：以 GitHub Release 的 `SHA256SUMS.txt` 与官方目录 PR 中实际固定的值为准（本文件随 wheel 一起打包，因此不在文内写自引用哈希）。
- 只读副本路径：`catalog-artifacts/v0.7.10/deeptutor_bilibili_subtitles-0.7.10-py3-none-any.whl`
- 固定 URL：`https://raw.githubusercontent.com/FurinaEsE/deeptutor-bilibili-subtitles/<发布提交>/catalog-artifacts/v0.7.10/deeptutor_bilibili_subtitles-0.7.10-py3-none-any.whl`，其中 `<发布提交>` 为 v0.7.10 Release/目录 PR 引用的实际提交，可在 PR 与 Release 页面核对。
- GitHub Release 的 `SHA256SUMS.txt` 同时列出 wheel 与源码包，一键部署说明和目录 PR 的哈希必须与它一致。

## 发布前验证

- v0.7.10 发布前：**77 项 Python 测试**通过；弹幕策略和播放进度桥的 Node 回归测试、**2 组**均通过；真实 DeepTutor 1.7.7 安装环境完成升级，不卸载、不丢账号与课程。
- Windows 本机：非卸载升级到最终 v0.7.10 wheel，隔离环境从 `0.7.10\venv` 启动。`Stop-DeepTutor.cmd` 停止后 8001/3782/8768/11500 均无监听；仅运行 `Start-DeepTutor.cmd` 后，四个端口分别在 11.78/13.87/11.24/3.98 秒内就绪。`api/state` 返回 `version: "0.7.10", logged_in: true`，账号仍为“薄荷的逗猫棒”；后端、前端、嵌入服务均返回 200。Windows Startup 目录和 HKCU Run 均无本插件项，旧 VBS 启动器不存在；此前已在真实认证 Edge 中验收的阅读器、白色逐句字幕卡、贴底悬浮字幕、资料名展开、伴读分栏和模块开关继续沿用同一源码。
- 提交前核对了本次新增/修改的测试、源码与安装脚本，包含新的自启集成静态回归。详见 [verification.md](verification.md)。

目录 PR 上的后续评论、CI 结果或维护者提出的修改，以对应 GitHub PR 的实时状态为准。
