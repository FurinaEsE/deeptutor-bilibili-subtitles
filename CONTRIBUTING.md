# Contributing

欢迎提交问题、建议和小而聚焦的 pull request。

## 开发步骤

1. 使用 Python 3.11+ 创建虚拟环境并安装 `segno==1.6.6 build wheel`。
2. 在仓库根目录设置 `PYTHONPATH` 后运行 `python -m unittest discover -s tests -t . -v`。
3. 改插件清单、页面或导入逻辑时，在装有 DeepTutor 1.7.7+ 的环境执行 [docs/verification.md](./docs/verification.md) 里的宿主验证与真实插件流程。
4. 用 `python -m build` 生成 wheel。不要把真实 Cookie、扫码二维码、下载的课程字幕或 `.venv` 提交到版本库。

## 设计约束

- 插件 worker 运行在隔离环境；不要在 worker 里 import DeepTutor。需要宿主能力时通过 `host_import.py` 的 JSON stdin/stdout 桥。
- 不记录 Cookie、二维码 key 或其 URL；日志和工具结果只返回公开状态。不要新增读取浏览器 Cookie 或密码的代码。
- 不新增视频下载、DRM 绕过、OCR/ASR 等超出“读取已有字幕”范围的能力；若做，应是单独扩展和新权限评审。
- 新网络请求必须限制到 B 站官方 HTTPS 域名。字幕 URL 要经过主机校验，不跟随到任意第三方地址。
- 改动清单权限或行为时，同步更新 README、CHANGELOG 和版本号。DeepTutor 的一个插件版本对应的 wheel 内容不可覆盖发布，需要发新版本。

## 提交

请说明动机、实现方式、验证命令和结果。不要附带任何真实登录凭证或个人数据。提交即表示同意以 MIT 许可贡献代码。
