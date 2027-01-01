# Mercury 2.0 候选版的第三方组件

本说明记录本次构建选用的组件和限制，不能替代逐文件法律审查。Mercury 自身的授权由权利人决定。本次没有把 Mercury 改为 AGPL，也没有加入第三方商业授权密钥。

## 实现业务功能的组件

| 功能 | 组件及许可 | 分发注意事项 |
|---|---|---|
| PDF 读取、渲染 | [pypdfium2](https://pypdfium2.readthedocs.io/en/stable/readme.html) 可选 Apache-2.0 或 BSD-3-Clause，PDFium 采用 BSD 风格许可 | 包含第三方代码，保留构建与授权声明 |
| 可搜索 PDF、排版 PDF | [ReportLab](https://pypi.org/project/reportlab/) 开源版 BSD | 只用开源库，排版用 Noto 字体 |
| 本地 OCR | [PP-OCRv5 检测](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_det_onnx)、[识别](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_rec_onnx)、[Tesseract 及语言数据](https://github.com/tesseract-ocr/tessdata_fast) 为 Apache-2.0，ONNX Runtime 为 MIT，Leptonica 为 BSD 风格，Windows tesserocr 为 MIT | 模型、词典与数据来源在 Models/NOTICE.txt，文档无需上传 |
| 识别后处理 | NumPy、SciPy 为 BSD，Pillow 为 MIT-CMU | 保留科学计算库和随包运行库的声明 |
| 采集 | requests、Playwright 为 Apache-2.0，Beautiful Soup 为 MIT，lxml 为 BSD，defusedxml 为 PSF，Chromium 项目为 BSD 风格 | Chromium 包含独立第三方组件，可在浏览器的 chrome://credits 查看。快照没有自动更新，分发者需跟进修复 |
| 数据库与阅读接口 | [PyMySQL](https://github.com/PyMySQL/PyMySQL/blob/main/LICENSE) 为 MIT，FastAPI 为 MIT，Uvicorn 为 BSD，Starlette 为 BSD，Pydantic 为 MIT | 只连接用户已有的 MySQL，不内置 Server、Workbench 或 Oracle Connector |
| 字体和地点词典 | Noto 系列为 OFL 1.1，GeoNames 数据为 CC BY 4.0 | 有署名及字体再分发义务 |
| 运行、打包 | CPython 使用 PSF 许可，macOS 的 [PyInstaller](https://pyinstaller.org/en/stable/license.html) 带引导器分发例外，NSIS 采用 zlib 等许可证，Zig 为 MIT | 构建工具与被打包库有各自许可 |

这些顶层工具有免费商用路径。保留版权、许可、修改说明和署名仍有必要。部分间接组件存在文件或库范围的义务，例如 certifi 的 MPL、Chromium 的第三方组件及动态链接库、科学计算库中的 GNU 运行库。它们与要求整个应用以 AGPL 发布的情形不同。没有对每个编译选项、专利、第三方动态库的源码提供要求出具合规保证。正式商用前应根据交付清单审核对应版本。macOS 包内的 ThirdParty 和 Windows 的 Lib/site-packages 下的 dist-info 目录保留了收集到的文本。

[Artifex 的授权条件](https://artifex.com/licensing)列出开源 AGPL 和商业许可。旧版直接使用 PyMuPDF。这个版本已将其移出识读、导出、验证和构建依赖。未使用 OpenCV 预构建包、Apple Vision 或 Apple Intelligence。

## 系统组件和外部服务

macOS 系统提供 SwiftUI、PDFKit 预览、钥匙串和输入接口。四指监听使用系统触控接口，系统升级或外设限制可能使手势不可用。Windows 提供 DPAPI、PowerShell、UI Automation 等。它们不属于上述业务工具的开源要求。Windows 的 Python 和部分上游发行包自带微软运行库。安装器按需从[微软官方](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)获取缺少的 VC++ 运行库并检查发布者签名，未将另行下载的微软安装程序放入 Mercury 安装包。

数据库服务由用户提供。MySQL 设置仅使用本机 TCP 或 macOS Unix socket。没有启动或自动安装数据库、创建账号、打开防火墙端口的行为。
