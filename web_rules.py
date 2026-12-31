"""Shared parsing rules for generated public-site configurations."""
import ipaddress
import re
import socket
from collections import defaultdict
from urllib.parse import unquote, parse_qsl, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup
from soupsieve import escape

SKIP = ('script,style,template,noscript,svg,canvas,[hidden],[aria-hidden="true"],'
        'input,textarea,select,button,iframe,object,embed')
CHROME = ('nav,footer,aside,[role=navigation],[role=banner],.navbar,.breadcrumb,.breadcrumbs,'
          '.pager,.pagination,.share,.related,.comments,.sidebar,.menu,.footer,.header,.copyright,.ad')
PAGE_WORD = re.compile(r'^(首页|上一页|下一页|下页|末页|尾页|更多|更多[.。…]+|返回|详情|阅读全文|'
                       r'\d{1,4}|[<>«»›‹→]+|home|previous|next|more|read more)$', re.I)
INVALID = re.compile(r'\.(?:png|jpe?g|webp|gif|zip|rar|docx?|xlsx?|pptx?|mp[34]|exe|dmg|xml|json|css|js|svg)$',re.I)
PRIVATE = re.compile(r'(?:^|[_-])(token|session|sessionid|sid|access_token|key|api_key|password|passwd|auth|signature|sig|ticket|jwt|secret|credential|code|sso)(?:$|[_-])',re.I)


def public_url(raw):
    raw = raw.strip()
    if any(ord(c)<32 for c in raw) or any(c in raw for c in '\\{}'):
        raise ValueError('网址包含不支持的字符。')
    u = urlsplit(raw)
    host = u.hostname or ''
    if (u.scheme!='https' or u.username is not None or u.password is not None or
        u.port not in (None,443) or '.' not in host or host.endswith(('.local','.localhost','.internal'))):
        raise ValueError('请输入公开 HTTPS 网页的网址，不能含账号或非标准端口。')
    fragment=u.fragment if u.fragment.startswith(('/', '!')) else ''
    if fragment and PRIVATE.search(fragment.split('?')[-1].split('=')[0]):
        raise ValueError('动态地址包含凭证参数。')
    if any(PRIVATE.search(k) for k,_ in parse_qsl(u.query,keep_blank_values=True)):
        raise ValueError('网址疑似带有登录或签名参数。请使用无凭证的公开链接。')
    host = host.encode('idna').decode('ascii')
    if not re.fullmatch(r'[a-z0-9.-]+',host):
        raise ValueError('域名格式不受支持。')
    return urlunsplit(('https',host,u.path or '/',u.query,fragment))


def check_public_host(host):
    addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    # Some local VPNs map public DNS names to the RFC 2544 test net.
    # Only allow the DNS mapping, never a literal non-public IP.
    mapped = ipaddress.ip_network('198.18.0.0/15')
    def allowed(addr):
        ip=ipaddress.ip_address(addr)
        return (ip.is_global and not ip.is_multicast) or (ip in mapped and bool(re.search('[a-z]',host)))
    if not addresses or not all(allowed(a[4][0]) for a in addresses):
        raise ValueError('自动配置仅支持公网地址。')


def make_doc(data, encoding):
    if encoding != 'auto':
        return BeautifulSoup(data.decode(encoding), 'lxml')
    for codec in ('utf-8-sig','gb18030'):
        try:
            return BeautifulSoup(data.decode(codec),'lxml')
        except UnicodeDecodeError:
            pass
    return BeautifulSoup(data,'lxml')


def clean_doc(doc, whole=False):
    if doc.select_one('input[type=password i]') and not doc.select_one('article,main p'):
        raise ValueError('这是登录页，无法按公开正文处理。')
    for el in doc.select(SKIP if whole else SKIP+','+CHROME):
        el.decompose()
    if not doc.body:
        raise ValueError('未找到可解析的 HTML 正文。')


def flat(el):
    return ' '.join(el.stripped_strings) if el else ''


def is_pdf(url):
    return urlsplit(url).path.lower().endswith('.pdf')


def local_link(a, base):
    ref = a.get('href','').strip()
    if not ref or (ref.startswith('#') and not ref.startswith(('#/','#!'))):
        return ''
    try:
        url = public_url(urljoin(base,ref))
    except (ValueError,UnicodeError):
        return ''
    if urlsplit(url).netloc != urlsplit(base).netloc or url == base:
        return ''
    return url


def items(doc, base, selector):
    seen = set()
    for a in doc.select(selector):
        url = local_link(a,base)
        label = flat(a) or a.get('title','').strip()
        if not url or url in seen or not label or PAGE_WORD.fullmatch(label):
            continue
        if INVALID.search(urlsplit(url).path) or re.search(r'/(?:logout|login|signout|delete|unsubscribe)(?:[/?]|$)',url,re.I):
            continue
        seen.add(url)
        yield url, label


def tag(el):
    if not el or not el.name or el.name=='[document]':
        return ''
    if el.get('id') and re.fullmatch(r'[A-Za-z_-][\w-]{0,52}',el['id']) and not re.search(r'\d{3,}',el['id']):
        return '#'+escape(el['id'])
    for cls in el.get('class',[]):
        if re.fullmatch(r'[A-Za-z_-][\w-]{0,46}',cls) and not re.search(r'\d{3,}|^(odd|even|active|first|last|item-\d+)$',cls):
            return el.name+'.'+escape(cls)
    return el.name


def guess_list(doc, base):
    groups = defaultdict(list)
    for a in doc.select('a[href]')[:3500]:
        url = local_link(a,base)
        label = flat(a) or a.get('title','').strip()
        if not url or not label or PAGE_WORD.fullmatch(label) or INVALID.search(urlsplit(url).path):
            continue
        part = tag(a)
        if not part.startswith('a'): part='a'
        selector=part+'[href]'
        for parent in list(a.parents)[:5]:
            if parent.name in ('body','html','[document]'): break
            selector=tag(parent)+' > '+selector
            groups[selector].append((url,label))
    best=(0,None)
    for sel,raw in groups.items():
        group=dict(raw)
        if len(group)<3: continue
        labels=list(group.values())
        avg=sum(min(70,len(x)) for x in labels)/len(labels)
        pdf=sum(is_pdf(u) for u in group)/len(group)
        structured=bool(re.search(r'(?:list|article|news|post|entry|item|content|(?:^| )li[ .>]|(?:^| )tr[ .>]|(?:^| )h[234][ .>])',sel,re.I))
        if avg<6 and pdf<0.6: continue
        score=min(len(group),35)**0.55 * min(38,avg+pdf*10) * (1.6 if structured else 1) * (1+sel.count('>')*.025)
        if score>best[0]:
            best=(score,sel)
    if best[1]:
        return best[1], list(items(doc,base,best[1]))
    return None,[]


def guess_body(doc):
    if doc.select_one('.neirong .neirongp'): return '.neirong'
    candidates = list(doc.select('article,main,[role=main],.article-content,.entry-content,.post-content,'
                                 '.article,.content,#content,#article,.TRS_Editor,.正文,.neirong,.rich_media_content,.markdown-body,table.data'))
    candidates += [tag for tag in doc.find_all(['div','section','td'],limit=2000)
                   if tag.find(['p','h1','h2','br'],recursive=False)]
    def score(node):
        n=len(flat(node))
        link=sum(len(flat(a)) for a in node.select('a'))
        bonus=1.35 if node.name=='article' or 'content' in tag(node).lower() else 1
        return (n-1.5*link + min(20,len(node.select('p')))*12)*bonus
    for node in sorted(candidates,key=score,reverse=True):
        if len(flat(node))<25: continue
        selector = tag(node)
        if doc.select_one(selector) is node and (len(doc.select(selector,limit=2))==1 or node.name=='article'):
            return selector
    return 'body'


def page_text(doc, cfg, base):
    clean_doc(doc, cfg.get('mode')=='whole')
    title = flat(doc.select_one(cfg['title_selector'])) or flat(doc.select_one('.neirongp')) or flat(doc.title) or unquote(urlsplit(base).path.split('/')[-1]) or urlsplit(base).netloc
    body=doc.select_one(cfg['body_selector'])
    if not body or not flat(body):
        raise ValueError('正文为空或版式已变。请尝试整页文字模式。')
    text=body.get_text('\n',strip=True)
    if len(text)<220 and re.search(r'enable javascript|please turn on javascript|启用.{0,3}javascript|请开启脚本|请完成验证|just a moment|captcha|安全验证|请先登录',text,re.I):
        raise ValueError('网站要求脚本、登录或验证，未取得可用的公开正文。')
    files=[]
    if cfg.get('attachment_selector'):
        seen=set()
        for a in doc.select(cfg['attachment_selector']):
            link=local_link(a,base)
            if link and is_pdf(link) and link not in seen:
                seen.add(link)
                files.append({'label':flat(a) or '附件','url':link})
    fields={k:flat(doc.select_one(v)) for k,v in cfg.get('fields',{}).items()}
    return dict(title=title,fields=fields,text=text,web_blocks=html_blocks(body),subtable=[],attachments=files)


def html_blocks(body):
    """Keep logical HTML structure without CSS, raw markup or executable content."""
    from bs4 import NavigableString, Comment
    result=[]
    buf=[]
    def flush(kind='paragraph'):
        text=''.join(buf).strip();buf.clear()
        if text:result.append(dict(type=kind,lines=[x.strip() for x in text.splitlines() if x.strip()]))
    def visit(node):
        if isinstance(node,Comment):return
        if isinstance(node,NavigableString):
            buf.append(re.sub(r'\s+',' ',str(node)));return
        if node.name in ('script','style','noscript','sup','footer'):return
        if node.name=='br':buf.append('\n');return
        if node.name=='table':
            flush()
            rows=[r for r in node.select('tr') if r.find_parent('table') is node]
            cells=[];occupied=set();cols=0
            def span(c,k):
                raw=c.get(k,'1')
                return min(256,max(1,int(raw))) if re.fullmatch('[0-9]{1,4}',raw) else 1
            for i,r in enumerate(rows):
                j=0
                for cell in r.find_all(['td','th'],recursive=False):
                    while (i,j) in occupied:j+=1
                    rs=min(len(rows)-i,span(cell,'rowspan'));cs=span(cell,'colspan')
                    cells.append(dict(row=i,col=j,rowspan=rs,colspan=cs,lines=list(cell.stripped_strings),header=cell.name=='th'))
                    occupied.update((u,v) for u in range(i,i+rs) for v in range(j,j+cs))
                    j+=cs;cols=max(cols,j)
            if cells:result.append(dict(type='table',rows=len(rows),cols=cols,cells=cells))
            return
        tag=node.name
        heading=tag in ('h1','h2','h3','h4','h5','h6')
        block=heading or tag in ('div','article','section','p','li','ul','ol','blockquote','pre','main')
        if block:flush()
        for child in node.children:visit(child)
        if block:flush('heading' if heading else 'paragraph')
    visit(body);flush()
    return result
