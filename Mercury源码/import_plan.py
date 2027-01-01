"""Read-only discovery and previews. Only an explicitly authorized plan reaches MySQL."""
from pathlib import Path
from publication import paragraph,classify,options,compose
import re,datetime,hashlib,unicodedata,json,collections,os

LABELS={
 'records':('网页记录','Records'),'files':('附件','Files'),'pages':('OCR 页面','OCR pages'),'evidence':('日期地点候选','Field evidence')}
KEYS=dict(records=['record_no'],files=['record_no','file_no'],pages=['record_no','file_no','page_no'],evidence=['record_no','file_no','page_no','evidence_no'])
# Original labels are retained as provenance. No schema is created during discovery.
KNOWN={
 'web_blocks':('web_blocks','网页正文结构','网页的标题、段落与表格。仅元数据的目录页留空。','Page headings, paragraphs and tables, excluding metadata-only pages.'),
 'blocks':('body_blocks','本页结构','无样式的行、段落、分栏及合并单元格。','Style-free paragraphs, line breaks, columns and table spans.'),
 'body_json':('body_json','最终正文结构','前端首选。网页正文和已选附件按来源、页次分段，独立于字体和行距。','Preferred for display. Sections by source and page.'),
 'body_text':('body_text','最终正文纯文本','全文搜索用。仅拼入选定且未暂缓的附件。','Searchable merged text. Only selected and eligible documents.'),
 'is_body':('is_body','是否为正文','1 表示附件可进入正文，0 只作为附件保留。可在附件页逐份调整。','Only 1 includes this edition. Change it on the Files tab.'),
 'body_reason':('body_reason','正文判断依据','网页标注、内容匹配或手动指定。','Source label, title match or manual decision.'),
 'title':('title','标题','识别文献，保留网页完整标题。同名条目不自动合并。','Use the full title to locate documents. Identical titles are not merged.'),
 'url':('source_url','来源网址','回查网页原件。数据接口的多行记录可共用网址。','Look up the source. An API URL can refer to many rows.'),
 'source':('section_name','来源栏目','按栏目筛选，核实采集边界。','Filter by section and check scope.'),
 'listing':('listing_url','列表网址','还原发现该条目的入口。','Trace the page that linked to this item.'),
 'page':('listing_page','列表页次','记录发现页次或动态采集步骤，便于排查漏采。','Page or interaction number used to find this record.'),
 'text':('web_text','网页原文','网页抓取的纯文字，可能包括网站登记、预览链接文字。没有 PDF 正文或 HTML 样式。','Search the web text. It may contain fields not stored separately.'),
 'subtable':('source_rows','网页子表','将原表头与行保存在 JSON，避免把多行挤进一个字段。','Retain nested table rows and headers as JSON.'),
 '类别':('treaty_type','类别','区分双边与多边，作为分类筛选条件。','Separate bilateral and multilateral records.'),
 '领域':('subject_area','领域','按主题检索。一个字段可能含多个原站分类。','Filter by topic while preserving multiple source labels.'),
 '我国签署时间':('china_signed_on','我国签署时间','中国签署的日期，用于时间排序。与生效日和 OCR 落款分开。','Date China signed. Keep distinct from effective dates and OCR readings.'),
 '条约通过时间':('adopted_on','条约通过时间','反映条约正式通过的时间。缺失不代表未通过。','Adoption date. Missing is not a negative assertion.'),
 '条约生效时间':('effective_on','条约生效时间','记录条约总体生效日，不能替代对中国生效日。','General entry into force, not the date for China.'),
 '对我国生效时间':('china_effective_on','对我国生效时间','单列对中国生效日期，避免混用法律时间点。','Track entry into force specifically for China.'),
 '我国批准/核准/接受/加入时间':('china_action_on','我国批准/核准/接受/加入时间','按网页记录缔约行为日期，不猜测具体行为。','Retain the action date without inferring its legal category.'),
 '签署地点':('signed_at','签署地点','网页登记的地点，和页面识别候选分别保存。','Catalogue location, kept separate from OCR candidates.'),
 '保存机关':('depositary','保存机关','区分条约保存机构和缔约方。','Identify the depositary separately from the parties.'),
 '条约适用于港澳情况':('hk_macao_scope','条约适用于港澳情况','保留适用范围原文，空值不解释为不适用。','Retain territorial scope. Missing does not mean inapplicable.'),
 '我国声明保留情况':('declarations','我国声明保留情况','保留声明或保留事项，避免截断限定条件。','Preserve declarations or reservations in full.'),
 '其他':('notes','其他','补充说明，保留源文便于核对。','Additional notes for verification.'),
 'label':('edition','附件标注','关联语种或文书类型，一条记录可对应多个文本。','Distinguish language or document editions.'),
 'file_url':('file_url','附件地址','定位下载来源，供后续复查。','Link to the original download.'),
 'path':('relative_path','本地相对路径','从采集目录定位原件，不把文件本身存入数据库。','Locate the original PDF relative to its collection.'),
 'sha256':('file_sha256','文件指纹','校验附件并关联相同文件，不能代替条约编号。','Check file integrity. A checksum identifies bytes, not a treaty.'),
 'bytes':('file_bytes','文件字节数','核查文件大小是否异常。','Check download size.'),
 'language':('ocr_language','识别语种','记录识别器使用的语种，和官网标注分开。','Language used for OCR, separate from the source label.'),
 'approved':('review_accepted','人工确认','标明用户是否对整份 OCR 执行了确认保留。','Indicates explicit acceptance of this OCR result.'),
 'page_text':('page_text','本页文字','按原始页码检索与引用。清洗不合并行或删除缩进。','Page-level text, with line breaks and indentation preserved.'),
 'method':('ocr_method','识读引擎','记录直接提取或本地 OCR 引擎，便于追溯。','Distinguish native text from OCR.'),
 'warnings':('review_flags','质检代码','记录错字、排版和日期冲突等提示，不代表一定出错。','Record text, layout and date warnings, not confirmed errors.'),
 'pending':('needs_review','待复核','有未确认提示的页面需核查原件。','Separate unreviewed pages from checked pages.'),
 'layout':('line_boxes','行坐标与文字','可还原原行位置。同时保留版式文件。','Line coordinates and text for reconstruction. Keep alongside original files.'),
 'date':('candidate_date','落款日期候选','来自本页的日期读法，不覆盖网页签署日。','Page reading only. Never replace the catalogue date.'),
 'place':('candidate_place','地点候选','可能包含手写或印章遮挡的地点，须保留来源页。','Location candidate from a particular page.'),
 'evidence':('evidence_text','证据行','保留候选字段所在文句，便于辨别签署、生效或其他日期。','Preserve context for distinguishing types of dates.'),
 'conflict':('catalogue_conflict','目录冲突','标记本页候选值与网页登记不一致，供人工核查。','Flag a discrepancy with the catalogue for human review.')}
TYPES=['VARCHAR(255)','TEXT','LONGTEXT','DATE','BIGINT','DECIMAL(38,10)','JSON','BOOLEAN']
TEXT_FIELDS={'text','page_text','evidence'}
def canon(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def token(v):return hashlib.sha256(canon(v).encode()).hexdigest()
def sha(f):
    with f.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
def short(v):
    if v is None:return 'NULL'
    if v=='':return '""'
    return str(v if isinstance(v,str) else canon(v))[:100]
def textval(v):return v if isinstance(v,str) else canon(v)
def blank(v):return v is None or (isinstance(v,str) and not v.strip())
def iso(s):
    if not isinstance(s,str):return None
    m=re.fullmatch(r'(\d{4})[./年-](\d{1,2})[./月-](\d{1,2})日?',s.strip())
    if not m:return None
    try:return datetime.date(*map(int,m.groups())).isoformat() if int(m[1])>=1000 else None
    except ValueError:return None

def resolve(root,raw):
    p=(root/raw).resolve()
    if not p.is_relative_to(root) or not p.is_file():raise ValueError('缺少附件或路径越界 / Missing or invalid local file')
    return p

def load(root):
    root=Path(root).resolve()
    details=resolve(root,'详情.json').read_bytes()
    rows=json.loads(details)
    report=json.loads(resolve(root,'采集报告.json').read_bytes())
    if not rows or report['失败数'] or report['目录记录']!=len(rows) or report['详情成功']!=len(rows):
        raise ValueError('采集尚未完整结束。请先处理失败清单。 / Collection incomplete.')
    hashes=[hashlib.sha256(details).hexdigest()]
    groups={k:[] for k in LABELS}
    assets=[]
    loaded={}
    for ri,r in enumerate(rows,1):
        row={k:r.get(k) for k in ['title','url','source','listing','page','text']}
        catalogue='treaty.mfa.gov.cn' in str(r.get('url','')) and '类别' in (r.get('fields') or {})
        row['web_blocks']=[] if catalogue or (r.get('url','').lower().split('?')[0].endswith('.pdf')) else r.get('web_blocks',paragraph(r.get('text')))
        if r.get('subtable'):row['subtable']=r['subtable']
        for k,v in (r.get('fields') or {}).items():row['web:'+k]=v
        if not r.get('fields') and (r.get('text') or '').lstrip().startswith('{'):
            try:o=json.loads(r['text'])
            except ValueError:o=None
            if isinstance(o,dict):
                for k,v in o.items():row['web:'+k]=v
        groups['records'].append(((ri,),row))
        for fi,f in enumerate(r.get('attachments',[]),1):
            if not all(f.get(k) for k in ('path','sha256','bytes')):raise ValueError('附件未全部下载 / File download incomplete')
            file=resolve(root,f['path'])
            attachment={k:f.get(k) for k in ('path','label','sha256','bytes')}
            attachment.update(file_url=f.get('url'),is_body=False,body_reason='非 PDF / Non-PDF')
            groups['files'].append(((ri,fi),attachment))
            if file not in loaded:
                if file.stat().st_size!=f['bytes'] or sha(file)!=f['sha256']:raise ValueError('附件已更改 / File has changed')
                if file.suffix.lower()!='.pdf':
                    loaded[file]=None
                    continue
                name=unicodedata.normalize('NFC',file.name)
                sub=file.parent/'Mercury OCR'/(name[:-4][:32]+'-'+hashlib.sha256(name.encode()).hexdigest()[:16])
                if not (sub/'质检.json').is_file():raise ValueError('仍有 PDF 未完成 OCR / OCR incomplete')
                raw=resolve(root,sub/'质检.json').read_bytes()
                o=json.loads(raw)
                if o['sourceSHA256']!=f['sha256'] or not o['pages'] or o['source']!=file.name:
                    raise ValueError('识别结果与附件不一致 / OCR and PDF do not match')
                for fn in ('正文.txt','文字排版.pdf','原版可检索.pdf','版面.html'):
                    if sha(resolve(root,sub/fn))!=o['hashes'].get(fn):raise ValueError('OCR 输出被修改 / Modified OCR output')
                hashes.append(hashlib.sha256(raw).hexdigest())
                texts=(sub/'正文.txt').read_text('utf8').split('\n\f\n')
                if len(texts)!=len(o['pages']) or [p['page'] for p in o['pages']]!=list(range(1,len(texts)+1)):
                    raise ValueError('页数与报告不一致 / OCR page mismatch')
                loaded[file]=(o,texts)
            if not loaded[file]:continue
            o,texts=loaded[file]
            flag,reason=classify(r,f,texts[0]);attachment.update(is_body=bool(flag),body_reason=reason)
            stem=unicodedata.normalize('NFC',file.name)
            sub=file.parent/'Mercury OCR'/(stem[:-4][:32]+'-'+hashlib.sha256(stem.encode()).hexdigest()[:16])
            for fname in ARTIFACTS:
                assets.append(((ri,fi),resolve(root,sub/fname),o['hashes'][fname]))
            attachment.update(language=o['language'],approved=bool(o.get('accepted')))
            for pg,t in zip(o['pages'],texts):
                pi=pg['page']
                marks=pg['warnings']
                waiting=bool(marks and not o.get('accepted'))
                groups['pages'].append(((ri,fi,pi),dict(method=pg['method'],page_text=t,
                    warnings=marks,pending=waiting,blocks=pg.get('blocks',paragraph(t)),layout=pg['boxes'])))
                for ci,item in enumerate(pg.get('fields',[]),1):
                    groups['evidence'].append(((ri,fi,pi,ci),dict(date=item.get('date'),place=item.get('place'),
                                         evidence=item.get('evidence'),conflict='conflict' in marks)))
    if report.get('下载成功',0)!=len({f.get('file_url') for _,f in groups['files']}):
        raise ValueError('附件数量与报告不一致 / Download counts differ')
    compose(groups,options(groups),set())
    return groups,token(hashes),str(report['来源']),assets

def infer(values):
    if not values:return 'TEXT'
    if all(type(v)==bool for v in values):return 'BOOLEAN'
    if all(type(v)==int and -(2**63)<=v<2**63 for v in values):return 'BIGINT'
    if all(isinstance(v,(dict,list)) for v in values):return 'JSON'
    if all(iso(v) for v in values):return 'DATE'
    # Do not convert identifier strings, including strings with leading zeroes.
    return 'VARCHAR(255)' if max(len(textval(v)) for v in values)<=255 else 'LONGTEXT'

ARTIFACTS=['原版可检索.pdf','文字排版.pdf','版面.html','正文.txt']
PROTECTED={'body_text','body_json','web_blocks','blocks','is_body','url','listing','file_url','pending','page_text','layout'}
def field_specs(groups,en=False):
    specs=[]
    for table,rows in groups.items():
        names=set(KEYS[table]+['batch_id'])
        for key in dict.fromkeys(k for _,row in rows for k in row):
            label=key.removeprefix('web:')
            vals=[row.get(key) for _,row in rows]
            good=[v for v in vals if not blank(v)]
            distinct=len({textval(v) for v in good})
            typ=infer(good)
            if key in TEXT_FIELDS or key=='body_text':typ='LONGTEXT'
            if label in ('我国声明保留情况','其他','条约适用于港澳情况') or key in ('url','listing','file_url','path'):typ='TEXT'
            if key in ('subtable','warnings','layout','body_json','web_blocks','blocks'):typ='JSON'
            if len(names)>48 and typ=='VARCHAR(255)':typ='TEXT'
            if label in KNOWN and (not key.startswith('web:') or not label.isascii()):
                name,cn,why,english=KNOWN[label]
                label=cn
                desc=english if en else why
            else:
                name=re.sub('[^a-zA-Z0-9_一-龥]+','_',label).strip('_').lower()[:48] or 'value'
                if name[0].isdigit():name='field_'+name
                if typ=='DATE':desc='Use chronological filters on this source date.' if en else '原站日期，适合排序和按时段筛选。'
                elif len(good)>2 and distinct==len(good):desc='Distinct in this batch. Retain as a lookup, not a guaranteed key.' if en else '本批非空值不重复，可用于定位，但不能据此认定为主键。'
                elif distinct<=12:desc='Source attribute for grouping. Do not assume a fixed domain.' if en else '原站属性，适合分类统计。后续值域可能变化。'
                else:desc='Preserve this source attribute for search and audit.' if en else '作为独立的原站属性保留，便于筛选和溯源。'
            if name.casefold() in names:name=name[:43]+'_'+token(key)[:8]
            names.add(name.casefold())
            specs.append(dict(id=table+'/'+key,table=table,origin=label,sql=name,type=typ,description=desc,
                source=('HTML / JSON' if key.startswith('web:') else 'Web' if table=='records' else 'PDF' if table=='files' else 'OCR'),
                example=short(good[0]) if good else '—',total=len(rows),missing=len(rows)-len(good),
                distinct=distinct,enabled=key in PROTECTED or bool(good),locked=key in PROTECTED))
    if len(specs)>480:raise ValueError('字段超过 480 个，请按主题拆分。 / Too many fields.')
    return specs

RULES=[
 ('trim','去掉字段首尾空白','Trim outer spaces','例如把「 北京 」改为「北京」，避免同一城市因空格被统计两次。不会动 OCR 和版式。','Skip web text, OCR text, evidence and internal spacing.'),
 ('empty','空字符串转 NULL','Blanks to NULL','把网站没填的值记为数据库中的“未知”。保留数字 0 和“无”。日期列有空白时建议开启。','Never remove zero, false, or a literal statement.'),
 ('date','规范完整日期','Normalize full dates','把 2017.05.05 写成 2017-05-05，方便按年月排序。不推测缺失日期。','Only valid complete dates become ISO dates. Never invent missing components.'),
 ('nfc','统一等价字符编码','Unicode NFC','让看起来一样、编码不同的字母可以匹配，例如带重音的 é。不改简繁与标点。','Canonical Unicode composition. No script or punctuation changes.'),
 ('lf','统一换行符','Normalize line endings','把 Windows、Mac 中不同的换行记号统一，方便网页显示。不会删除换行。','Preserve paragraph breaks and leading indentation.'),
 ('hold','暂缓整份待复核文档','Hold unreviewed documents','任一页待复核时，整份附件暂不写入 OCR 页面、候选和版式文件。保留网页与附件来源，避免丢页或泄漏未确认内容。','Withhold all OCR pages, candidates and layout files for a flagged document. Keep its source links.')]
def transform(k,v,rule):
    if k in PROTECTED:return v
    if k in ('page_text','layout','url','file_url','listing','evidence','sha256','path') or not isinstance(v,str):return v
    if rule=='trim' and k not in TEXT_FIELDS:return v.strip()
    if rule=='empty' and not v.strip():return None
    if rule=='date' and k not in TEXT_FIELDS and iso(v):return iso(v)
    if rule=='nfc':return unicodedata.normalize('NFC',v)
    if rule=='lf':return v.replace('\r\n','\n').replace('\r','\n')
    return v

def suggest(groups,specs,en):
    rules=[]
    dates={f['id'] for f in specs if f['type']=='DATE'}
    for code,zh,title,why,desc in RULES:
        hits=0;example=''
        for table,rows in groups.items():
            for ids,row in rows:
                if code=='hold':
                    hits+=int(table=='pages' and row['pending']);continue
                for k,v in row.items():
                    if code=='date' and table+'/'+k not in dates:continue
                    changed=transform(k,v,code)
                    if changed!=v:
                        hits+=1
                        if not example:example=f'{k.removeprefix("web:")}   {short(v)} → {short(changed)}'
        if code=='hold':hits=len({ids[:2] for ids,r in groups['pages'] if r['pending']})
        rules.append(dict(id=code,label=title if en else zh,description=desc if en else why,
                          hits=hits,example=example,enabled=(code!='hold' and (hits>0 or code in ('date','empty')))))
    return rules

def profile(root,en=False):
    groups,version,source,assets=load(root)
    specs=field_specs(groups,en);rules=suggest(groups,specs,en)
    counts={t:len(g) for t,g in groups.items() if g}
    return dict(version=version,root=str(root),source=source,counts=counts,fields=specs,rules=rules,decisions=options(groups),
        pending=sum(d['pending'] for _,d in groups['pages']),assetBytes=sum(f.stat().st_size for _,f,_ in assets),assetCount=len(assets),
        conflicts=len({key[:3] for key,d in groups['evidence'] if d['conflict']}),
        duplicates=len(groups['records'])-len({v['url'] for _,v in groups['records']}))

def identifier(name):
    if not isinstance(name,str) or not re.fullmatch('[a-zA-Z_一-龥][a-zA-Z_0-9一-龥]{0,62}',name):
        raise ValueError('列名仅限汉字、字母、下划线和非开头数字，最长 63 个字符。 / Invalid column name.')
    return '`'+name+'`'

def typed(v,typ):
    if v is None:return None
    if typ=='JSON':
        if isinstance(v,str):json.loads(v);return v
        return canon(v)
    if typ=='DATE':
        if not isinstance(v,str) or not iso(v) or iso(v)!=v:raise ValueError('日期需完整且规范为空值或 ISO 格式，请启用空值和日期规则或改为 TEXT。 / Enable date and blank rules, or choose TEXT.')
        return v
    if typ=='BOOLEAN':
        if type(v) not in (int,bool) or v not in (0,1):raise ValueError('Not BOOLEAN')
        return int(v)
    if typ=='BIGINT':
        if type(v) is bool or not re.fullmatch('-?(0|[1-9][0-9]{0,18})',str(v)) or not -(2**63)<=int(v)<2**63:raise ValueError('Not BIGINT')
        return int(v)
    if typ=='DECIMAL(38,10)':
        if not re.fullmatch('-?(0|[1-9][0-9]{0,27})([.][0-9]{1,10})?',str(v)):raise ValueError('Not DECIMAL(38,10)')
        return str(v)
    v=textval(v)
    if (typ=='VARCHAR(255)' and len(v)>255) or (typ=='TEXT' and len(v.encode())>65535):raise ValueError('文字过长，请改用 LONGTEXT / Value too long')
    return v

def prepare(root,req):
    groups,version,source,assets=load(root)
    if req.get('version')!=version:raise ValueError('原始数据或识读结果已改变，请重新分析并确认。 / Input changed. Analyze again.')
    specs=field_specs(groups)
    choices=req.get('fields',[])
    indexed={s['id']:s for s in specs}
    ids=[x['id'] for x in choices]
    if len(ids)!=len(set(ids)) or len(ids)>480 or any(x['locked'] and x['id'] not in ids for x in specs):raise ValueError('保留来源及正文保护字段 / Missing required field')
    specs=[]
    additions=[]
    for x in choices:
        if x['id'] in indexed:specs.append(indexed[x['id']]);continue
        name=x['id'];table=x['table']
        if table not in groups or not groups[table] or not re.fullmatch(table+'/extra_[a-fA-F0-9-]{36}',name):raise ValueError('自定义字段无效')
        src=x.get('derive','')
        if src and (src not in indexed or indexed[src]['table']!=table):raise ValueError('请选择同表来源字段')
        if x['enabled']:
            additions.append([name,src,x.get('constant','')])
        specs.append(dict(id=name,table=table,locked=False))
    rules=req.get('rules',[])
    allowed={x[0] for x in RULES}|{'replace','fill','prefix','suffix','upper','lower'}
    if len(rules)>100 or len(set(r['id'] for r in rules))!=len(rules):raise ValueError('清洗规则重复或过多')
    active=[]
    for r in rules:
        if r['enabled'] is not True:continue
        op=r.get('op') or r['id'];target=r.get('target') or ''
        if op not in allowed or (target and target not in ids):raise ValueError('规则的目标列已删除，请调整规则')
        if op in ('replace','prefix','suffix','fill','upper','lower') and not target:raise ValueError('自定义清洗请指定字段 / Choose a field')
        if target and indexed.get(target,{}).get('locked'):raise ValueError('来源和结构化正文不参与替换')
        if op=='replace' and not r.get('find'):raise ValueError('请填写要查找的文字')
        active.append(dict(id=r['id'],op=op,target=target,find=r.get('find',''),value=r.get('value','')))
    chosen=[r['op'] for r in active]
    waiting={ids[:2] for ids,g in groups['pages'] if g['pending']} if 'hold' in chosen else set()
    decisions=req.get('decisions',options(groups))
    compose(groups,decisions,waiting)
    for name,src,value in additions:
        for _,row in groups[name.split('/')[0]]:
            row[name.split('/')[1]]=row.get(src.split('/',1)[1]) if src else value or None
    cols=collections.defaultdict(list)
    scheme=[]
    for f,x in zip(specs,choices):
        if f['locked'] and (x.get('enabled') is not True or x['type']!=f['type']):
            raise ValueError('来源网址和 OCR 版式保护列不可删除或改类型。 / Required provenance or layout column missing.')
        if x['enabled'] is not True:continue
        table=f['table'];name=x['sql'];typ=x['type'];desc=x.get('description','')
        identifier(name)
        if typ not in TYPES or not desc.strip() or len(desc)>500:raise ValueError('字段类型或含义无效 / Invalid field type or description')
        if name.casefold() in ['batch_id']+KEYS[table]+[a[1].casefold() for a in cols[table]]:
            raise ValueError('字段重名 / Duplicate column: '+name)
        key=f['id'].split('/',1)[1]
        cols[table].append((key,name,typ))
        scheme.append([table,key,name,typ,desc])
    for rule in active:
        if rule['target'] and rule['target'] not in {x['id'] for x in choices if x['enabled']}:raise ValueError('清洗目标列未启用 / Cleaning target disabled')
    if not cols['records']:raise ValueError('至少保留一个记录字段 / Select a record field')
    order=list(KEYS)
    for i,t in enumerate(order[1:]):
        if cols[t] and not cols[order[i]]:raise ValueError('子表需要上级表，请在上级表保留至少一列。 / Parent table required.')
    if 'hold' in chosen and cols['pages'] and not any(k=='pending' for k,_,_ in cols['pages']):
        raise ValueError('暂缓规则需要保留待复核标记。 / The hold rule requires the review flag.')
    plan=dict(columns=scheme,rules=active,extra=additions,body={x['id']:x['enabled'] for x in decisions},format=3)
    batch=token([version,plan])
    prefix='m_'+token(scheme)[:12]+'_'
    counts={};changes=collections.Counter();example=[];output={}
    waiting={ids[:2] for ids,g in groups['pages'] if g['pending']} if 'hold' in chosen else set()
    for table,rows in groups.items():
        if not cols[table]:continue
        completed=[]
        for ids,row in rows:
            if table in ('pages','evidence') and ids[:2] in waiting:
                changes['held_'+table]+=1;continue
            values=[]
            for k,name,typ in cols[table]:
                v=row.get(k)
                for r in active:
                    rule=r['op']
                    if r['target'] and r['target']!=table+'/'+k:continue
                    if rule=='date' and typ!='DATE':continue
                    if rule=='fill' and blank(v):alt=r['value']
                    elif rule=='replace' and isinstance(v,str):alt=v.replace(r['find'],r['value'])
                    elif rule=='prefix' and isinstance(v,str):alt=r['value']+v
                    elif rule=='suffix' and isinstance(v,str):alt=v+r['value']
                    elif rule=='upper' and isinstance(v,str):alt=v.upper()
                    elif rule=='lower' and isinstance(v,str):alt=v.lower()
                    else:alt=transform(k,v,rule)
                    if isinstance(alt,str) and len(alt)>max(2000000,len(str(v))*2):raise ValueError('替换结果过大')
                    if v!=alt:
                        changes[r['id']]+=1
                        if len(example)<5:example.append(name+'   '+short(v)+' → '+short(alt))
                    v=alt
                try:values.append(typed(v,typ))
                except (ValueError,TypeError) as e:raise ValueError(f'{table} / {name} / {ids}  {e}') from e
            completed.append((batch,*ids,*values))
        output[table]=completed;counts[table]=len(completed)
    assets=[x for x in assets if x[0] not in waiting]
    summary=dict(batch=batch,prefix=prefix,counts=counts,changed=dict(changes),example=example,
                 held=len(waiting),source=source,assetCount=len(assets),assetBytes=sum(p.stat().st_size for _,p,_ in assets))
    return summary,plan,cols,output,assets

def save_mysql(prepared,role='app',test_failure=False):
    from mysql_local import connect
    summary,plan,cols,output,assets=prepared
    batch=summary['batch'];prefix=summary['prefix']
    if role not in ('app','test'):raise ValueError('Invalid role')
    with connect(role) as db,db.cursor() as cur:
        cur.execute('SELECT DATABASE(),VERSION()')
        schema,ver=cur.fetchone()
        if role=='test' and schema!='mercury_fixture':raise ValueError('Unexpected database')
        lock='mercury_'+token([schema,prefix])[:40]
        cur.execute('SELECT GET_LOCK(%s,20)',(lock,))
        if cur.fetchone()[0]!=1:raise ValueError('数据库繁忙 / Database busy')
        try:
            cur.execute("""CREATE TABLE IF NOT EXISTS mercury_batches(
                batch_id CHAR(64) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY,
                imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, table_prefix VARCHAR(30) NOT NULL,
                source_name TEXT NOT NULL, plan JSON NOT NULL, receipt JSON NOT NULL
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
            cur.execute('SELECT receipt FROM mercury_batches WHERE batch_id=%s',(batch,))
            dupe=cur.fetchone()
            if dupe:
                receipt=json.loads(dupe[0]);receipt['duplicate']=True
                return receipt
            for i,table in enumerate(KEYS):
                if not cols[table]:continue
                parent=list(KEYS)[i-1] if i else ''
                parent_name=identifier(prefix+parent) if i else 'mercury_batches'
                pk=['batch_id']+KEYS[table]
                fields=['batch_id CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL']
                fields+=[k+' INT UNSIGNED NOT NULL' for k in KEYS[table]]
                fields+=[identifier(name)+' '+typ+' NULL' for k,name,typ in cols[table]]
                fields+=['PRIMARY KEY ('+','.join(pk)+')']
                fk=','.join(pk[:-1])
                fields+=['FOREIGN KEY ('+fk+') REFERENCES '+parent_name+' ('+fk+')']
                cur.execute('CREATE TABLE IF NOT EXISTS '+identifier(prefix+table)+' ('+','.join(fields)+') ENGINE=InnoDB ROW_FORMAT=DYNAMIC DEFAULT CHARSET=utf8mb4')
            if assets:
                cur.execute('CREATE TABLE IF NOT EXISTS '+identifier(prefix+'artifacts')+''' (
                  batch_id CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
                  record_no INT UNSIGNED NOT NULL, file_no INT UNSIGNED NOT NULL,
                  artifact_name VARCHAR(40) NOT NULL, chunk_no INT UNSIGNED NOT NULL,
                  sha256 CHAR(64) CHARACTER SET ascii NOT NULL, content LONGBLOB NOT NULL,
                  PRIMARY KEY(batch_id,record_no,file_no,artifact_name,chunk_no),
                  FOREIGN KEY(batch_id,record_no,file_no) REFERENCES '''+identifier(prefix+'files')+
                  ' (batch_id,record_no,file_no)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4')
            db.begin()
            receipt=dict(summary,duplicate=False,db=schema,version=ver)
            cur.execute('INSERT INTO mercury_batches(batch_id,table_prefix,source_name,plan,receipt) VALUES(%s,%s,%s,%s,%s)',
                        (batch,prefix,summary['source'],canon(plan),canon(receipt)))
            for table,rows in output.items():
                pk=['batch_id']+KEYS[table]
                name=identifier(prefix+table)
                names=pk+[identifier(col) for k,col,t in cols[table]]
                sql='INSERT INTO '+name+' ('+','.join(names)+') VALUES ('+','.join(['%s']*len(names))+')'
                if rows:cur.executemany(sql,rows)
                cur.execute('SELECT COUNT(*) FROM '+name+' WHERE batch_id=%s',(batch,))
                if cur.fetchone()[0]!=len(rows):raise ValueError('行数核验失败 / Row count mismatch')
                if test_failure and role=='test':raise RuntimeError('fixture rollback')
            total=0
            for (ri,fi),path,expected in assets:
                digest=hashlib.sha256()
                with path.open('rb') as f:
                    n=0
                    while True:
                        block=f.read(1024*1024)
                        if not block and n:break
                        total+=len(block);digest.update(block)
                        cur.execute('INSERT INTO '+identifier(prefix+'artifacts')+' VALUES(%s,%s,%s,%s,%s,%s,%s)',(batch,ri,fi,path.name,n,expected,block))
                        n+=1
                if digest.hexdigest()!=expected:raise ValueError('OCR files changed. Import rolled back.')
                cur.execute('SELECT chunk_no,content FROM '+identifier(prefix+'artifacts')+' WHERE batch_id=%s AND record_no=%s AND file_no=%s AND artifact_name=%s ORDER BY chunk_no',(batch,ri,fi,path.name))
                check=hashlib.sha256()
                for index,block in cur:
                    check.update(block)
                if check.hexdigest()!=expected:raise ValueError('数据库回读校验失败 / Stored content differs')
            if total!=summary['assetBytes']:raise ValueError('File size mismatch')
            db.commit()
            return receipt
        except Exception:
            db.rollback()
            raise
        finally:
            cur.execute('SELECT RELEASE_LOCK(%s)',(lock,))

def dispatch(req):
    op=req['op']
    if op=='configure':
        from mysql_local import configure
        return {'dbstatus':configure(req)}
    if op=='autostatus':
        from mysql_local import autostatus
        return {'dbstatus':autostatus()}
    if op=='dbstatus':
        from mysql_local import status
        return {'dbstatus':status()}
    root=Path(req['root']).resolve()
    if op=='restore':return {'dbstatus':str(restore(req['batch'],root))}
    if op=='profile':return {'proposal':profile(root,req.get('english') is True)}
    if op not in ('dryrun','import'):raise ValueError('Unknown action')
    if req.get('fieldsConfirmed') is not True or req.get('rulesConfirmed') is not True:
        raise ValueError('字段及清洗规则须分别由用户确认。 / Please confirm both selections.')
    prepared=prepare(root,req)
    if op=='dryrun':return {'planResult':prepared[0]}
    if not req.get('batch') or req.get('batch')!=prepared[0]['batch'] or req.get('authorize') is not True:
        raise ValueError('方案已改变或未确认写入，请重新预览。 / Preview no longer matches.')
    return {'planResult':save_mysql(prepared)}

def restore(batch,root,role='app'):
    from mysql_local import connect
    from tempfile import mkdtemp
    import shutil
    if role not in ('test','app') or not re.fullmatch('[a-f0-9]{64}',batch):raise ValueError('Invalid batch')
    with connect(role) as db,db.cursor() as c:
        c.execute('SELECT table_prefix,receipt FROM mercury_batches WHERE batch_id=%s',(batch,))
        found=c.fetchone()
        if not found:raise ValueError('找不到该批次 / Unknown batch')
        prefix,meta=found
        if not json.loads(meta)['assetCount']:raise ValueError('该批没有 OCR 文件 / No attachments in this batch')
        out=Path(mkdtemp(dir=root,prefix='MySQL还原-'+batch[:10]+'-'))
        try:
            table=identifier(prefix+'artifacts')
            c.execute('SELECT record_no,file_no,artifact_name,sha256 FROM '+table+' WHERE batch_id=%s AND chunk_no=0',(batch,))
            entries=c.fetchall()
            if len(entries)!=json.loads(meta)['assetCount']:raise ValueError('Archive incomplete')
            for ri,fi,filename,expected in entries:
                if filename not in ARTIFACTS:raise ValueError('Invalid file name')
                folder=out/f'{int(ri)}-{int(fi)}'
                folder.mkdir(exist_ok=True)
                f=folder/filename
                c.execute('SELECT content FROM '+table+' WHERE batch_id=%s AND record_no=%s AND file_no=%s AND artifact_name=%s ORDER BY chunk_no',(batch,ri,fi,filename))
                with f.open('xb') as stream:
                    for data, in c:stream.write(data)
                if sha(f)!=expected:raise ValueError('File check failed')
            return out
        except Exception:
            shutil.rmtree(out)
            raise
