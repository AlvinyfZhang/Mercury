"""Generate a bounded, reusable config and a preview for a public web page."""
import argparse
import copy
import json
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, unquote

from web_advice import recommendation
from public_crawler import Archive, ROOT, digest, save_json
from web_rules import (public_url, make_doc, clean_doc, guess_list, guess_body,
                       local_link, is_pdf, page_text, flat, items)


def next_links(doc, base):
    pages = {}
    for a in doc.select('a[href]'):
        label = flat(a).strip(' []【】')
        href = local_link(a,base)
        if not href or is_pdf(href): continue
        if re.fullmatch('下一页|下页|next|next page|›|»|→',label,re.I) or 'next' in a.get('rel',[]):
            pages.setdefault(2,href)
        if label.isdigit() and label.isascii() and 2<=len(label)+1<=3 and 2<=int(label)<=10:
            if any(re.search(r'pag(e|er|ing|ination)|fenye|翻页',str(p.get('class',''))+str(p.get('id','')),re.I) for p in list(a.parents)[:4]):
                pages[int(label)] = href
    result=[base]
    for i in range(2,11):
        if i not in pages or pages[i] in result: break
        result.append(pages[i])
    return result


def analyze(raw, mode='auto', pdf=True, multipage=True, directory=None):
    url=public_url(raw)
    part=urlsplit(url)
    host=part.netloc
    src={'name':'当前网页','url':url,'pages':1}
    cfg={'name':host,'output':'采集结果','allowed_hosts':[host],'encoding':'auto','interval':0.8,
         'workers':2,'sources':[src],'profile':'web','mode':'single','public_only':True,
         'title_selector':'h1','body_selector':'body','export_txt':True}
    if pdf: cfg['attachment_selector']='a[href]'
    signals={}
    warnings=[]
    samples=[]
    title=''
    count=1
    kind='当前页正文'
    pagecount=1
    preset=host=='treaty.mfa.gov.cn' and mode in ('auto','list') and part.path.lower() in (
        '/','/web/index.jsp','/web/allinfos.jsp','/treaty/','/treaty/web/index.jsp','/treaty/web/allinfos.jsp',
        '/web/shuangbian.jsp','/web/duobian.jsp','/web/jiguantiaoyue.jsp')
    section=part.path.rsplit('/',1)[-1].lower()
    if preset:
        cfg=json.loads((ROOT/'treaty.json').read_text('utf8'))
        cfg.update(output='采集结果',public_only=True,export_txt=True)
        if section in ('shuangbian.jsp','duobian.jsp','jiguantiaoyue.jsp'):
            cfg['sources']=[dict(name=section,url='https://treaty.mfa.gov.cn/web/'+section+'?nPageIndex_={page}')]
        if not pdf: cfg.pop('attachment_selector',None)
        kind='条约数据库专用列表'
        if not multipage: cfg['sources']=cfg['sources'][:1]
        with tempfile.TemporaryDirectory(dir=ROOT) as cache:
            arch=Archive(cfg,Path(cache))
            pagecount,rows=arch.page(cfg['sources'][0],1,False)
            if not multipage:
                cfg['sources'][0]['pages']=1
                del cfg['pagination']
                pagecount=1
            count=len(rows)
            samples=[r['title'] for r in rows[:4]]
            title=cfg['name']
            if multipage and len(cfg['sources'])>1: warnings.append('页数为“全部”栏目页数。条数上限允许时还会读取保存机关栏目。')
    elif is_pdf(url):
        if not pdf: raise ValueError('这是直接 PDF 链接，请勾选下载 PDF。')
        kind='PDF 文件'
        title=unquote(part.path.rsplit('/',1)[-1])
        samples=[title]
        cfg['mode']='pdf'
        # Validate the site policy without downloading the file during preview.
        with tempfile.TemporaryDirectory(dir=ROOT) as cache:
            a=Archive(cfg, Path(cache))
            if not a.rules['https://'+host].can_fetch('PublicArchiveBot',url):
                raise PermissionError('robots.txt 不允许访问此地址')
    elif mode in ('auto','dynamic-list','feed','site','data'):
        cfg.update(follow_pages=multipage,max_steps=1000,max_records=10000,visible=True)
        with tempfile.TemporaryDirectory(dir=ROOT) as cache:
            archive=Archive(cfg,Path(cache))
            if mode=='data' or (mode=='auto' and part.path.lower().endswith(('.rss','.atom','.xml','.csv','.tsv','.json'))):
                from data_reader import read_data
                cfg.update(engine='data',mode='data')
                entries,_=read_data(archive,5,True)
                if not entries:raise ValueError('没有可用的数据记录。')
                title=host
                kind='数据源'
                count=len(entries)
                samples=[r['title'][:120] for r in entries]
                warnings.append('预览最多 5 条。RSS 和 JSON 保存源中提供的字段。')
            else:
                from browser_reader import describe
                title,kind,count,samples,warnings,signals=describe(archive,mode)
            pagecount=0
    else:
        with tempfile.TemporaryDirectory(dir=ROOT) as cache:
            archive=Archive(cfg,Path(cache))
            def fetch(address):
                with archive.get(address,stream=True) as response:
                    mime=response.headers.get('Content-Type','').lower()
                    if mime and not any(k in mime for k in ('html','text/plain')):
                        raise ValueError('只支持公开 HTML 页面和以 .pdf 结尾的文件。')
                    raw=bytearray()
                    for chunk in response.iter_content(65536):
                        raw.extend(chunk)
                        if len(raw)>6*1024*1024: raise ValueError('网页超过 6 MB，预览已停止。')
                    return make_doc(bytes(raw),'auto'),public_url(response.url)
            doc,base=fetch(url)
            src['url']=base
            title=flat(doc.title) or flat(doc.select_one('h1')) or host
            cfg['name']=title[:120]
            sample=copy.deepcopy(doc)
            clean_doc(sample,mode=='whole')
            selector,links=guess_list(sample,base) if mode in ('auto','list') else (None,[])
            main=sample.select_one('article,main,.article-content,#content')
            if mode=='auto' and main and sum(len(flat(p)) for p in main.select('p'))>240:
                selector=None
            if mode=='list' and (not selector or len(links)<3):
                raise ValueError('没有发现至少 3 条结构相同的同站链接。请打开栏目列表，或改选当前页。')
            if selector and len(links)>=3:
                if not pdf: links=[p for p in links if not is_pdf(p[0])]
                if not links: raise ValueError('列表是 PDF 链接，请勾选下载 PDF。')
                kind='列表及详情'
                cfg.update(mode='list',item_selector=selector)
                count=len(links)
                samples=[label[:120] for _,label in links[:4]]
                candidate=next((u for u,_ in links if not is_pdf(u)),None)
                if candidate:
                    detail,detail_base=fetch(candidate)
                    cleaned=copy.deepcopy(detail)
                    clean_doc(cleaned)
                    cfg['body_selector']=guess_body(cleaned)
                    result=page_text(detail,cfg,detail_base)
                    samples.append('首条正文预览　'+result['text'][:150])
                else:
                    kind='PDF 列表'
                if multipage:
                    urls=next_links(doc,base)
                    if len(urls)>1:
                        second,second_base=fetch(urls[1])
                        clean_doc(second)
                        different={u for u,_ in items(second,second_base,selector)}-{u for u,_ in links}
                        if different:
                            src.update(page_urls=urls,pages=len(urls))
                            pagecount=len(urls)
                            warnings.append('仅采集入口页明确列出的连续页码，最多 10 页。已验证第 2 页有新链接。')
                        else: warnings.append('第 2 页未验证出新链接，已限制为当前列表页。')
                    else: warnings.append('没有可验证的下一页链接，已限制为当前列表页。')
            else:
                if mode=='whole':
                    cfg['mode']='whole'
                    kind='当前页全部静态文字'
                else:
                    cfg['body_selector']=guess_body(sample)
                result=page_text(doc,cfg,base)
                samples=[result['text'][:420]]
                if mode=='auto' and not selector:
                    warnings.append('按单页提取。如需批量处理，请在栏目列表页选择“列表及详情”。')
                if len(result['text'])<80: warnings.append('文字很少，网页可能依赖脚本加载。请先核对预览。')
            if cfg['body_selector']=='body' and mode!='whole' and kind!='PDF 列表':
                warnings.append('没有定位到独立正文区，将提取页面主体，可能包含菜单等杂项。')
    key=digest(url+'|'+mode+'|'+str(pdf)+'|'+str(multipage))[:10]
    folder=(directory or ROOT/'网页采集')/(host[:80]+'-'+key)
    path=folder/'配置.json'
    if preset and multipage and pdf and section not in ('shuangbian.jsp','duobian.jsp','jiguantiaoyue.jsp'):
        path=ROOT/'treaty.json'
        folder=ROOT
        cfg['output']='条约数据'
        warnings.append('使用现有条约配置和文件夹，复用已下载的文件。')
    else:
        save_json(path,cfg)
    plan=recommendation(cfg,title,kind,count,pagecount,signals)
    return dict(plan=plan,title=title[:120],kind=kind,count=count,pages=pagecount,samples=samples,warnings=warnings,
                config=str(path.resolve()),output=str((folder/cfg['output']).resolve()),
                rule=cfg.get('item_selector','')+'   '+cfg.get('body_selector',''))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='一键分析 HTTPS 网页并保存爬虫配置。')
    parser.add_argument('url',nargs='?')
    parser.add_argument('--mode',choices=['auto','single','whole','list','dynamic-list','feed','site','data'],default='auto')
    parser.add_argument('--single-page',action='store_true')
    parser.add_argument('--no-pdf',action='store_true')
    opts=parser.parse_args()
    try:
        value=analyze(opts.url or sys.stdin.readline(),opts.mode,not opts.no_pdf,not opts.single_page)
        print(json.dumps(value,ensure_ascii=False))
    except Exception as e:
        print(json.dumps({'error':str(e)[:400]},ensure_ascii=False))
        sys.exit(1)
