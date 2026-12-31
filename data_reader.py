"""Read public JSON, RSS / Atom, sitemaps and delimited tables."""
import csv
import io
import json
from collections import deque
from urllib.parse import urljoin, urlsplit
from defusedxml import ElementTree
from web_rules import public_url, is_pdf, make_doc, flat, guess_body, page_text, clean_doc


def entry(url,title,text,num,fields=None):
    return dict(url=url,title=str(title),text=text,fields=fields or {},page=num,listing=url,
                source='公开数据',attachments=[],subtable=[])


def read_data(a,limit,preview=False):
    cfg=a.cfg
    start=cfg['sources'][0]['url']
    pending=deque([(start,'data')])
    seen=set()
    out=[]
    unique=set()
    stats={'访问网页':0,'停止原因':'数据队列已空'}
    max_pages=1 if preview else int(cfg.get('max_steps',1000))
    cap=limit or int(cfg.get('max_records',10000))
    def link(href,url):
        if not isinstance(href,str) or not href:return None
        try:
            u=public_url(urljoin(url,href))
            a.check(u)
            return u
        except ValueError:return None
    def add(item):
        key=(item['url'],item['title'],item['text'])
        if key in unique or len(out)>=cap:return
        unique.add(key)
        if is_pdf(item['url']) and cfg.get('attachment_selector'):
            item['attachments']=[dict(url=item['url'],label='PDF')]
        out.append(item)
    while pending and len(out)<cap and len(seen)<max_pages:
        url,typ=pending.popleft()
        if url in seen:continue
        seen.add(url)
        n=len(seen)
        stats['访问网页']=n
        try:
            if is_pdf(url):
                if cfg.get('attachment_selector'):add(entry(url,url.split('/')[-1],url,n))
                continue
            response=a.get(url)
            raw=response.content
            mime=response.headers.get('content-type','').lower()
            if typ=='html' and 'xml' not in mime:
                doc=make_doc(raw,'auto')
                from copy import deepcopy
                work=deepcopy(doc)
                clean_doc(work)
                result=page_text(doc,dict(cfg,body_selector=guess_body(work)),url)
                add(dict(source='站点地图',listing=start,url=url,page=n,**result))
                continue
            if 'json' in mime or raw.lstrip().startswith((b'{',b'[')):
                obj=json.loads(raw)
                rows=obj
                if cfg.get('items_path'):
                    for k in cfg['items_path'].split('.'):rows=rows[k]
                else:
                    for _ in range(4):
                        if not isinstance(rows,dict):break
                        child=next((rows[k] for k in ['items','data','results','entries','records','list','rows','articles'] if isinstance(rows.get(k),(list,dict))),None)
                        if child is None:break
                        rows=child
                if isinstance(obj,dict):
                    more=obj.get('next') or obj.get('next_url') or (obj.get('links',{}).get('next') if isinstance(obj.get('links'),dict) else None)
                    nxt=link(more,url)
                    if nxt:pending.append((nxt,'data'))
                if not isinstance(rows,list):rows=[rows]
            elif 'csv' in mime or urlsplit(url).path.lower().endswith(('.csv','.tsv')):
                delim='\t' if urlsplit(url).path.lower().endswith('.tsv') else ','
                rows=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')),delimiter=delim)
            else:
                root=ElementTree.fromstring(raw)
                for e in root.iter():e.tag=e.tag.split('}')[-1]
                if root.tag in ('sitemapindex','urlset'):
                    for loc in root.iter('loc'):
                        u=link(loc.text,url)
                        if u:
                            if preview:add(entry(u,u,u,n))
                            else:pending.append((u,'data' if root.tag=='sitemapindex' else 'html'))
                    continue
                if root.tag not in ('feed','rss','RDF'):
                    raise ValueError('未识别出公开数据源。请使用网页模式。')
                rows=[]
                for elem in root.iter():
                    if elem.tag=='link' and elem.get('rel')=='next':
                        nxt=link(elem.get('href'),url)
                        if nxt:pending.append((nxt,'data'))
                    if elem.tag in ('item','entry'):
                        row={ch.tag:ch.get('href') or ''.join(ch.itertext()) for ch in elem}
                        rows.append(row)
            for x in rows:
                if len(out)>=cap:break
                data=x if isinstance(x,dict) else {'内容':x}
                target=link(data.get('url') or data.get('link'),url) or url
                title=next((data[k] for k in ['title','name','标题','id'] if data.get(k)),None)
                text=json.dumps(data,ensure_ascii=False,indent=2)
                add(entry(target,title or f'记录 {len(out)+1}',text,n))
        except Exception as e:
            if preview or n==1:raise
            a.errors.append(dict(stage='数据源',target=url,error=str(e)[:250]))
    if len(out)>=cap or pending:stats['停止原因']='达到条数或访问页数上限'
    return out,stats
