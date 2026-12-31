"""Semantic document model used by Mercury and the web reader. No presentation CSS in data."""
from collections import defaultdict
from urllib.parse import urlsplit
import re, unicodedata

def paragraph(t):
    return [{'type':'paragraph','lines':str(t).splitlines()}] if t and str(t).strip() else []

def classify(row,file,first):
    label=str(file.get('label',''))
    if not first.strip():return 0,'无可用文字 / Empty'
    if re.search('示例表格|附表|填报说明|下载说明|行动文书|授权书|回执|勘误表|声明保留|supplement|appendix|receipt|template',label,re.I):
        return 0,'标注为辅助材料 / Supporting document'
    if re.fullmatch('中文本|英文本|法文本|俄文本|[一-龥]{1,12}文本|全文|原文|正文|正式文本|full text',label.strip(),re.I):
        return 1,'网页标为正文或语言版本 / Source edition'
    if file.get('url') and row.get('url')==file['url']:return 1,'入口本身为 PDF / Direct PDF'
    canon=lambda v:re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',v).casefold())
    key=canon(row.get('title',''))
    if len(key)>=6 and key[:40] in canon(first[:750]):return 1,'首页标题与网页匹配 / Matching title'
    if re.search(r'第[一二三四五六七八九十0-9]+条|ARTICLE\s+[1I]\b',first,re.I) and len(row.get('text',''))<320:
        return 1,'网页简短，附件含条款 / Articles in attachment'
    return 0,'缺乏正文证据，建议核对 / Review before inclusion'

def options(groups):
    title={ids[0]:row.get('title','') for ids,row in groups['records']}
    return [dict(id=f'{r}:{i}',title=title[r],label=f['label'] or f['path'],reason=f['body_reason'],enabled=bool(f['is_body']))
            for (r,i),f in groups['files']]

def compose(groups,decisions,waiting):
    byid={x['id']:x['enabled'] for x in decisions}
    if len(byid)!=len(decisions) or set(byid)!={f'{r}:{i}' for (r,i),_ in groups['files']} or not all(type(v)==bool for v in byid.values()):
        raise ValueError('附件选择已改变，请重新分析 / Invalid attachment selection')
    pages=defaultdict(list)
    for (r,i,n),p in groups['pages']:
        pages[(r,i)].append(dict(page=n,blocks=p['blocks'],pending=p['pending']))
    editions=defaultdict(list)
    from structure import text
    for (r,i),f in groups['files']:
        flag=byid[f'{r}:{i}']
        if bool(f['is_body'])!=flag:f['body_reason']='用户指定 / Manual override'
        f['is_body']=flag
        if flag and (r,i) not in waiting and pages[(r,i)]:
            editions[r].append(dict(source='pdf',file_no=i,label=f['label'],url=f['file_url'],pages=pages[(r,i)]))
    for (r,),row in groups['records']:
        sections=[]
        if row['web_blocks']:
            sections.append(dict(source='web',url=row['url'],pages=[dict(page=1,blocks=row['web_blocks'])]))
        sections.extend(editions[r])
        row['body_json']=dict(version=1,sections=sections)
        row['body_text']='\n\n'.join(text(pg['blocks']) for part in sections for pg in part['pages'])
