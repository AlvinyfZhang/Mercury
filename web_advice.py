"""Explain recommendations from observable page structure, without model calls."""
import re

def recommendation(cfg,title,kind,count,pages,signals):
    mode=cfg.get('mode')
    pdf=bool(cfg.get('attachment_selector'))
    target='网页文字'
    how=''
    why=''
    alt=[]
    suffix='如有同站 PDF，会下载并提交给Mercury OCR。' if pdf else '本次不下载 PDF。'
    suggested=kind
    if cfg.get('profile')=='mfa':
        target='条约标题、类别、签署时间和地点、效力信息及各语种附件'
        suggested='条约库专用分页'
        why=f'入口每页列出 {count} 条，详情页另有字段和文本链接。'+(f'站点报告该栏目有 {pages} 页。' if pages>1 else '')
        how='从第 1 页逐页校验页码，按详情网址去重，进入每条记录读取表格。'+suffix
        alt=['只想要目录文字 → 打开“全部”列表页，选「滚动与翻页正文」并关闭 PDF。','只要一份 → 打开该条约详情页，选「仅当前页正文」。']
    elif mode=='pdf':
        target='当前 PDF 原件与可复制文字'
        suggested='直接下载并本地 OCR'
        why='网址指向 PDF 文件，没有可供翻页的文章目录。'
        how='下载并校验文件，逐页读取文字层或识别扫描图像。'
        alt=['已有文件 → 直接把 PDF 拖入「Mercury OCR」。','要批量下载 → 返回包含多个文件链接的列表页，再触发分析。']
    elif mode=='data':
        target='数据源中的记录与字段'
        suggested='按数据格式解析'
        why=f'成功读出 {count} 个样例，数据源已有结构，不必从网页排版推测字段。'
        how='读取 JSON、CSV、RSS 或 XML，跟随支持的下一页字段或站点地图链接。'
        alt=['需要文章全文 → 在文章列表网页使用「动态列表及详情」。','要扩大到相邻栏目 → 从对应网站首页选择「同站链接」。']
    elif mode in ('dynamic-list','list'):
        target='列表中的标题与逐条内容'
        if signals.get('pdf_links')==count or kind=='PDF 列表':target='列表中的 PDF 文件'
        elif re.search('公告|通知|公示|政策|文件',title):target='逐条公告、政策文件及其正文'
        elif re.search('新闻|资讯|news',title,re.I):target='新闻标题与逐篇正文'
        suggested='自动翻页，逐条读取详情' if mode=='dynamic-list' else '按静态列表链接采集'
        why=f'首屏找到 {count} 条结构相同的同站链接。'
        if signals.get('detail_chars'):why+=f"抽样详情包含 {signals['detail_chars']} 字符。"
        if signals.get('pdf_links'):why+=f"发现 {signals['pdf_links']} 条 PDF 直链。"
        how=('滚动列表，依次找数字页码、加载更多或下一页，去重后打开详情。' if mode=='dynamic-list' else f'读取已配置的 {pages} 页，再按链接提取详情。')+suffix
        alt=['只要目录文字 → 选「滚动与翻页正文」，不逐个打开文章。','还要相关栏目 → 选「同站链接」，范围会更宽。']
    elif mode=='site':
        target='首页及相邻栏目的公开文字'
        why=f"当前范围要求沿链接继续访问，入口可见 {signals.get('links',0)} 个同站链接。"
        how='从当前页向外最多两层，按网址去重。建议先试 5 条。'+suffix
        alt=['只要同类文章 → 选「动态列表及详情」。','只要首屏所在页面 → 选「仅当前页整页」。']
    elif mode=='feed':
        if signals.get('tables'):
            target='表格各行及其周围文字'
            why=f"页面有 {signals['tables']} 个表格，先保留可见的单元格文字。"
        elif signals.get('article'):
            target='当前文章正文与后续内容'
            why=f"正文区域有约 {signals['article']} 个字符，适合直接读取。"
        else:
            target='当前页面与继续加载的新文字'
            why='没有可靠的同类详情链接组，先保留渲染后的页面文字。'
        how='滚动页面和局部列表，尝试加载更多及翻页，合并新增文字到一个 TXT。'+suffix
        alt=['只要正文、少些菜单 → 选「仅当前页正文」，适合静态文章。','需要逐篇打开链接 → 选「动态列表及详情」。']
    else:
        target='当前页面的正文' if mode=='single' else '当前页全部静态文字'
        why='你选择了单页模式，直接解析网页源代码，适合一次性保存。'
        how='只读取这一个地址，保存 TXT 和来源信息。'+suffix
        alt=['内容需下滑才出现 → 选「滚动与翻页正文」。','有一组文章链接 → 选「动态列表及详情」。']
    if signals.get('pager'):why+='检测到分页或加载控件。'
    return dict(target=target,choice=suggested,why=why,how=how,alternatives=alt)
