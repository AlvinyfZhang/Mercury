# Mercury 2.0 RC 1

本版将文档处理切换到 PDFium、ReportLab、PP-OCRv5 与 Tesseract，脱离 Apple Intelligence 和 Apple Vision。首次配置用户已有的本机 MySQL 后自动检测连接和按需重连。仅在明确确认字段、清洗规则和预览后写入。包内不含 MySQL Server、Workbench、采集资料或用户口令。

- Apple Silicon 使用 arm64.zip，Intel Mac 使用 x86_64.zip。macOS 14 起。解压后将应用放入“应用程序”。仅做本地签名，未公证。
- Windows 10/11 x64 使用 x64-Setup.exe。Windows 11 ARM64 使用 ARM64-x64compat-Setup.exe，启动器原生，核心通过系统模拟执行。没有 32 位安装包。浏览器内三击鼠标左键或按 Ctrl+Alt+G。若系统没有合适的 VC++ 运行库，安装过程会提示从微软下载。
- 测试涵盖 M 系列 Mac、Rosetta 下的 Intel 程序、16 项网页测试、7 项入库测试、3 项本机连接与落款回归测试、结构化正文及四类文件回读。Windows 仅交叉构建和静态检查，界面逻辑在 Mac 上测试。未经原生 Intel、Windows x64 或 ARM64 实机验收。Windows 未签名。
- 重要资料请人工复核。4 份共 16 页的 Mac 计时样本中，旧版累计 22.87 秒，本次候选版 24.79 秒。12 页人工对照共 3,431 个字符，旧版 14 处编辑差异，新版 19 处。该组用来调整过识别规则，不能代表独立测试集。手填地名仍可能不完整，重要字段应人工复核。

请使用 SHA256SUMS.txt 核对下载文件。详细操作、已知限制和第三方许可见仓库 README 和 DEPENDENCIES.md。
