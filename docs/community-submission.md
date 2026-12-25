# DeepTutor 社区投稿记录

更新日期：2026-12-25（Asia/Shanghai）

## 投稿状态

| 渠道 | 链接 | 状态 |
| --- | --- | --- |
| 官方插件目录 PR | <https://github.com/HKUDS/DeepTutor/pull/3972> | 已提交，待维护者审核；**尚未收录** |
| 官方社区介绍帖 | <https://github.com/HKUDS/DeepTutor/discussions/3967> | 已发布并更新到 v0.7.2 |
| Clean-wheel 下载 | <https://github.com/FurinaEsE/deeptutor-bilibili-subtitles/releases/tag/v0.7.2> | 已发布 |

本插件是社区维护的 MIT 开源项目，不是 HKUDS / DeepTutor 官方项目。提交 PR 不等于被审核通过；审核时间、是否接受及最终目录条目由 DeepTutor 维护者决定。

## 本次提交的内容

- 从官方 `dev` 分支（提交 `48dd696e0a547985d4530d30a5e54f5a08f13f48`）创建分支 `submit/bilibili-subtitles-v0.7.2`，只向 `deeptutor/plugins/catalog.json` 的 `entries` 增加一条 `deeptutor.plugin-catalog/v2` 记录。
- 插件 ID：`io.github.furinaese.bilibili-subtitles`；版本：`0.7.2`；许可证：MIT；兼容范围：`deeptutor>=1.7.7,<2`。
- 目录 PR 提交：`757cd71c8bfe95299bd9ea493fa348ef5d9e25ec`（位于提交者的 fork）。
- PR 提交时有意保留 `meta.reviewed_at` 和 `meta.reviewers` 不动；这不表示官方已审核。审核通过后的元数据应由维护者更新。
- PR 正文披露了项目边界：为在 DeepTutor 1.7.7 中获得可同步的播放器体验，使用项目自带的 `tools/patch_deeptutor_embed.py` 对宿主编译后的 B站阅读界面做可逆本机适配；本项目没有修改或再分发上游源码。

## 目录制品

官方目录要求固定的可下载 wheel，URL 不跟随重定向。GitHub Release 下载地址会返回 302，因此同一个已发布 wheel 的只读副本保存在本仓库的提交中，目录条目固定到该提交的原始文件：

- 要求：`deeptutor-bilibili-subtitles==0.7.2`
- 大小：85,592 字节
- SHA-256：`a13acdf3323d084a2b3da78bf38b8f285bfef401cc419d89de989558c2177522`
- 制品提交：本仓库 `015ac717bd7feb5a993f6f30e4a3fc52092c7102`
- 固定 URL：<https://raw.githubusercontent.com/FurinaEsE/deeptutor-bilibili-subtitles/015ac717bd7feb5a993f6f30e4a3fc52092c7102/catalog-artifacts/v0.7.2/deeptutor_bilibili_subtitles-0.7.2-py3-none-any.whl>
- 提交者 fork 的目录改动：<https://github.com/FurinaEsE/DeepTutor/commit/757cd71c8bfe95299bd9ea493fa348ef5d9e25ec>

## 预先验证

- 用 DeepTutor 1.7.7 安装环境中的 `parse_catalog_entry` 校验了条目；把同一行合并进官方空目录的副本后，`load_catalog` / `resolve_catalog_entry` 成功解析。
- 用官方 `CatalogArtifactDownloader` 从固定 URL 实际下载：HTTP 200、无重定向、85,592 字节、SHA-256 与目录条目完全一致。
- v0.7.2 发布前验证：70 项 Python 测试和 2 项 Node 测试通过；在 Windows + Edge 上完成安装及真实 DeepTutor 阅读区验证。详见 [verification.md](verification.md)。

目录 PR 上的后续评论、CI 结果或维护者提出的修改，以对应 GitHub PR 的实时状态为准。
