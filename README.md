# Mercury

面向公开网页和 PDF 的桌面工具。采集、离线识读、字段建议、清洗预览和数据库导入可以分步进行。网页通过本机只读 API 获取已经入库的结构化正文。安装包不包含任何人的业务数据、MySQL Server、Workbench 或账户密码。

[下载候选版本](https://github.com/AlvinyfZhang/Mercury/releases) · [使用指南](Mercury使用指南.md) · [网页接口](MercuryAPI/接入指南.md) · [依赖及授权](DEPENDENCIES.md) · [构建说明](Mercury源码/开发说明.md)

## 安装和适用范围

| 设备 | 选择的包 | 验证范围 |
|---|---|---|
| Apple Silicon，macOS 14+ | Mercury-macOS-arm64.zip | 在 M 系列 Mac 上运行采集、OCR 和本机 MySQL 测试。是否可用 Apple Intelligence 不影响选择 |
| Intel Mac，macOS 14+ | Mercury-macOS-x86_64.zip | x86_64 程序在 Rosetta 下验证，未使用 Intel 实机 |
| Windows 10/11 x64 | Mercury-Windows-x64-Setup.exe | 交叉构建，待 Windows 实机测试 |
| Windows 11 ARM64 | Mercury-Windows-ARM64-x64compat-Setup.exe | ARM64 启动器，OCR、数据库客户端与 Chromium 通过系统 x64 模拟运行。未在 ARM 设备上测试 |

Mac 解压后将 Mercury.app 放在“应用程序”中。使用本地签名，未做 Apple 公证。Windows 安装到当前用户，安装包没有 Authenticode 发布者签名。若缺少 VC++ 运行库，安装时提示从微软获取，需要联网，也可以先用[微软安装程序](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)安装 x64 运行库。Windows 32 位和 Windows 10 ARM 不在支持范围。企业设备的系统策略可能限制安装或手势。请核对 SHA256SUMS.txt 后再测试，不要关闭系统安全保护。

## 第一次使用

1. 在“网页采集”粘贴公开 HTTPS URL，查看建议，确认数量和范围。Mac 支持四指轻点和 ⌘⇧⌥G。Windows 支持浏览器内鼠标左键快速三击（可关闭）或 Ctrl+Alt+G。部分精确触控板能将四指轻点映射为该快捷键。仅在触发时尝试读取前台浏览器地址。无法读取时手动粘贴。验证或登录由用户在可见浏览器中完成。
2. 可以在“文档识读”单独选择 PDF。下载的 PDF 也可直接进入识读队列。结果在原件旁边的 Mercury OCR 文件夹。请对照原件复核重要日期、地名和表格。重试需要明确确认，会替换本次结果。
3. 采集和 OCR 完成后可在“入库与接口”查看字段、正文附件和清洗建议。确认两项选择，预览后再次确认才会执行写入。修改规则会使旧确认失效。未配置 MySQL 仍可采集、识别和预览。
4. 第一次使用数据库时点击“配置连接”或“配置本机 MySQL”，填写已有的数据库名、用户名、密码和端口。默认 127.0.0.1 和 3306，本机 TCP 需要 MySQL 支持 TLS，允许服务端自签证书，未验证证书身份。Mac 可填 Unix socket。测试成功后 macOS 用钥匙串保存口令，Windows 用当前用户 DPAPI 保护口令。下次启动自动检测，入库和查询时按需重连。不会枚举系统账户、猜密码、创建数据库或启动本机服务。
5. 使用专用账号并限制到目标库。导入需要 SELECT、CREATE、INSERT、REFERENCES 等权限。已测试 MySQL 9.7 系列，不含 PostgreSQL、SQL Server 等其他协议的驱动。启动阅读接口后访问 http://127.0.0.1:8765/ 。本机其他程序也可以访问该端口，只在需要时开启，勿直接暴露到公网。

## 本地数据

macOS 独立使用时写到文稿中的 Mercury 文件夹，旧项目旁有 treaty.json 时沿用其目录。Windows 使用 %LOCALAPPDATA%\Mercury\Data。程序文件和用户数据分开保存。数据文件、凭据、配置、虚拟环境、个人文档都不应提交到 Git。工作目录下的历史 OCR源码、网页助手源码及 MySQL工具保留供原项目维护，发行版入口见构建说明。
