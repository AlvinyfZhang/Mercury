# Mercury 使用指南

[打开 Mercury](Mercury.app)　·　[独立版 ZIP](Mercury-macOS-arm64.zip)　·　[查看现有识别结果](条约数据/附件/Mercury%20OCR/)　·　[验收报告](条约数据/Mercury验收/验收报告.md)

## 一分钟上手

- **采集网页**　切到「网页采集」，把 Safari、Chrome 或 Edge 切到前台后四指轻点，也可以按 ⌘⇧⌥G。无需授权读取网址的方式是在 Mercury 粘贴公开 HTTPS 网址，点「生成配置」。每次触发都会重新给出建议、依据、操作和备选方案。普通浏览不会自动爬取。
- **采集后自动识读**　勾选“下载同站 PDF 并自动识读”，核对样例，选择范围并开始。每份 PDF 通过下载校验后会直接进入同一应用的文档队列，采集可继续。首次待复核时窗口前置，后续提示集中在「复核」。采集完成和 OCR 结束是两个时间点。
- **只做 OCR**　切到「文档 OCR」，拖入单份或多份 PDF，或按 ⌘O 选择文件夹。只处理该文件夹第一层的 PDF。无须开启采集或联网。普通中英文材料可选自动，其他语种建议在导入前指定。
- **打开原来的条约**　点「文档 OCR → 条约附件」，或者双击 [打开条约识别结果.command](打开条约识别结果.command)。保留原有文件名和目录结构可以复用结果。自动触发和手动导入使用同一份报告。
- **切换语言**　窗口右上角可在简体中文和 English 间切换。语言选项只影响界面，识别语种单独选择。网页原文、已有文件名和部分底层日志会保留原语言。

## 前端展示与编辑

[字段与 API 接入说明](MercuryAPI/接入指南.md) · [本机模拟网页](http://127.0.0.1:8765/?demo=1&batch=bdc285fd)

网页展示用 body_json，全文检索用 body_text。新版把可识别的脚注从正文中排除，原版检索仍展示原页影像。细线、无框表格、缺少分隔线的脚注以及倾斜扫描件可能需要人工复核。图 1 对应的 PDF 可在文档 OCR 中搜索“斯德哥尔摩”。

## 数据入库

成功采集及识读后，Mercury 1.2 会自动切到「数据入库」。字段和清洗都由你确认，先预览再提交。也可以按 ⌘3 打开。建议、保护列、MySQL 连接、完整版式还原和溯源查询见 [MySQL 使用说明](MySQL工具/使用说明.md)。应用 ZIP 不含服务器、数据库和密码，请从原项目目录启动以连接这台 Mac 已安装的实例。

## 版式和文字分开查看

| 界面或文件 | 适合的用途 |
|---|---|
| 原始 PDF | 终审依据。Mercury 不改写它 |
| 原版检索 / 原版可检索.pdf | 保留原页外观，在图像上增加可搜索的隐藏文字层。原页中的页码、签名、图章仍然可见。部分页面需栅格化，文件与电子签名属性不会原样继承 |
| 文字排版 / 文字排版.pdf | 依据行框、字高和坐标恢复标题居中、段首缩进、段间距、双栏排布等，尽量去除干扰文字。字体、字距、复杂表格、跨栏和手写混排可能与原作不同 |
| 版面.html | 可离线打开的定位文字版，适合缩放、选择和复制 |
| 纯文字 / 正文.txt | UTF-8 文字，保留行序与段落，分栏可用制表符分开。纯文本本身不保存精确坐标 |
| 质检.json | 含页次、识别引擎、行框、异常代码、备选读法、字段候选、排除类型、版本与校验值 |

用「打开文件」可定位上述文件。新结果在原 PDF 旁的“Mercury OCR”文件夹，每份 PDF 一个子目录。原版软件生成的“OCR结果”文件夹保留作对照。

## 如何处理标记

1. 选「复核」，点击文件，通过页码或「下一处提示」定位。标记是核查建议。没有标记也不能排除文字错误。
2. 日期与地点候选从原页识别。能按原件 SHA-256 匹配本地条约资料时，系统另列网站登记信息。签署日、照会落款日、生效日可能不同。手写文字被遮挡时应核对原件。地名可能由第二引擎、目录和离线地名表辅助，带有这种提示的行应检查“其他读法”。
3. 「校订文字与位置」允许选择单行、改字、调左边距、上边距、宽高和标题角色，也可补行或排除误读。保存会重新生成本份衍生文件并复检。原版检索页的底图仍是原件。不要直接改写由程序管理的输出文件，否则指纹检查会拦截覆盖。
4. 看完整份文件再点「整份确认保留」。需要从头识读时点「删除并重识别…」，在确认窗口选择语种。确认后先核对版本和指纹，再直接移除该份的五项生成结果，包括手工校订，随后用更高分辨率重新识读。不会删除原 PDF、他人文件、用户另存的副本、旧版历史结果和系统备份。若中途停止，重新导入 PDF 即可。
5. 如网页需要验证，请在临时浏览器窗口完成。系统不会代答验证码或绕过访问限制。点击暂停队列只暂停排队项目，正在识别的文件会完成。关闭主窗口仍可从菜单栏打开，退出用 ⌘Q。

## 技术与适用范围

- 动态网站使用独立 Chromium，新窗口不复制原浏览器的登录状态。操作数、记录数及访问边界见 [采集说明](网页采集助手使用说明.md)。网站需要联网访问，文档识读可以离线运行。
- 有可靠文字层的页面优先读取文字及其坐标。扫描件使用 [Apple Vision](https://developer.apple.com/documentation/vision/recognizing-text-in-images) 或 Tesseract。中文行配合 [PP-OCRv5](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_rec_onnx) 局部复读。部分单字分歧会用多个裁切窗口复验。地名表由 [GeoNames](https://www.geonames.org/export/) 数据整理，来源和许可证见包内 Models/NOTICE.txt。
- 版面检查包含文字框越界、交叠或过密、漏行线索、导出后位置回读、文字长度变化和原版渲染差异等。签字栏通过相对位置、高度、相邻职衔和置信度判断，印章通过轮廓和墨迹结构判断。日期和签署地点有保留优先级。对压字、潦草签名、复杂语言和低质扫描仍需人工判断。
- ZIP 解压后可在本机独立使用，内置 Python 运行时、识别模型和浏览器组件，适配 Apple 芯片 Mac，使用本地临时签名，未做 Apple 公证。当前目录带有 treaty.json 时保留原目录工作流，移动到其他位置单独运行时，默认采集位置为用户「文稿/Mercury」。手动 OCR 结果始终保存在原件旁。
- 四指触发依赖系统多点触控接口，可能需要重新允许 Mercury 的浏览器自动化授权。不要同时打开旧的网页助手和 Mercury，以免手势或快捷键冲突。

## Quick start in English

Choose English in the top-right menu. In Web capture, paste a public URL or use a four-finger tap in a supported browser. Analyze the preview, set the limit, then choose Start capture. If the PDF option is enabled, verified files enter Document OCR automatically. For offline use, drop a PDF into Document OCR. Compare Layout and Facsimile, check flagged pages, and edit lines before accepting the document. Delete & retry replaces only this document’s generated outputs, including edits. Keep the source PDF as your authoritative copy.
