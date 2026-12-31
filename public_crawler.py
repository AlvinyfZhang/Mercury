#!/usr/bin/env python3
"""带本地缓存、限速和重试的公开网页采集器。运行 python public_crawler.py --help。"""
import argparse
import os
import hashlib
import json
import csv
import io
import html
from datetime import datetime
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit, quote
from urllib.robotparser import RobotFileParser

import requests
import web_rules

ROOT = Path(os.environ.get('MERCURY_WORKSPACE',Path(__file__).resolve().parent))
AGENT = 'PublicArchiveBot'


def clean(node):
    return ' '.join(node.stripped_strings) if node else ''


def digest(url):
    return hashlib.sha256(url.encode()).hexdigest()[:24]


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.part')
    tmp.write_bytes(data)
    tmp.replace(path)


def save_json(path, obj):
    save(path, json.dumps(obj, ensure_ascii=False, indent=2).encode())


def resolve(base, ref):
    return urldefrag(urljoin(base, ref.strip()))[0]


class Archive:
    def __init__(self, cfg, output, offline=False):
        self.cfg, self.out, self.offline = cfg, output, offline
        self.threads = threading.local()
        self.lock = threading.Lock()
        self.next_request = 0
        self.delay = max(.05, float(cfg.get('interval', 1)))
        self.workers = max(1, min(8, int(cfg.get('workers', 2))))
        self.rules = {}
        self.errors = []
        self.out.mkdir(parents=True, exist_ok=True)
        if not offline:
            for host in cfg['allowed_hosts']:
                if cfg.get('public_only'):
                    web_rules.check_public_host(host)
                self.robots('https://' + host)

    def robots(self, origin):
        url = origin + '/robots.txt'
        resp = self.get(url, robots=True)
        rule = RobotFileParser(url)
        if resp.status_code in (404, 410) or (resp.ok and '<html' in resp.text[:500].lower()):
            rule.parse([])
        else:
            resp.raise_for_status()
            rule.parse(resp.content.decode('utf-8-sig', 'replace').splitlines())
        self.rules[origin] = rule
        self.delay = max(self.delay, rule.crawl_delay(AGENT) or 0)
        rate = rule.request_rate(AGENT)
        if rate:
            self.delay = max(self.delay, rate.seconds / rate.requests)

    def check(self, url):
        if self.cfg.get('public_only'):
            web_rules.public_url(url)
        u = urlsplit(url)
        if u.scheme != 'https' or u.netloc not in self.cfg['allowed_hosts']:
            raise ValueError('只允许配置中的 HTTPS 站点 ' + url)
        return 'https://' + u.netloc

    def get(self, url, robots=False, stream=False):
        if self.offline:
            raise FileNotFoundError('离线模式缺少缓存')
        if not hasattr(self.threads, 'session'):
            session = self.threads.session = requests.Session()
            if self.cfg.get('public_only'):
                session.auth = lambda req: req  # Do not use credentials from .netrc.
            session.headers['User-Agent'] = AGENT + '/1.0 (public document index)'
        session = self.threads.session
        for redirect in range(6):
            origin = self.check(url)
            if not robots and not self.rules[origin].can_fetch(AGENT, url):
                raise PermissionError('robots.txt 不允许采集')
            for attempt in range(4):
                with self.lock:  # 所有线程共用一个请求时钟
                    time.sleep(max(0, self.next_request - time.monotonic()))
                    self.next_request = time.monotonic() + self.delay
                try:
                    r = session.get(url, timeout=(12, 60), allow_redirects=False, stream=stream)
                    if r.status_code not in (408, 429, 500, 502, 503, 504):
                        break
                    if r.status_code in (429, 503):
                        wait = r.headers.get('Retry-After', '')
                        with self.lock:
                            self.next_request = max(self.next_request, time.monotonic() +
                                                    (int(wait) if wait.isdigit() else 15))
                    r.close()
                    r.raise_for_status()
                except requests.RequestException:
                    if attempt == 3:
                        raise
                    time.sleep(2 ** (attempt + 1))
            if r.is_redirect:
                r.close()
                url = resolve(url, r.headers['Location'])
                continue
            if not robots and r.status_code != 200:
                r.close()
                r.raise_for_status()
                raise ValueError('异常 HTTP 状态 ' + str(r.status_code))
            return r
        raise ValueError('重定向次数过多')

    def batch(self, name, inputs, fn):
        results = {}
        inputs = list(dict.fromkeys(inputs))
        with ThreadPoolExecutor(self.workers) as pool:
            try:
                tasks = {pool.submit(fn, x): x for x in inputs}
                for i, task in enumerate(as_completed(tasks), 1):
                    x = tasks[task]
                    try:
                        results[x] = task.result()
                    except Exception as error:
                        self.errors.append(dict(stage=name, target=x, error=str(error)))
                        print('失败', name, x, str(error)[:200], flush=True)
                    if i % 100 == 0 or i == len(inputs):
                        print(time.strftime('%H:%M:%S'), name, i, '/', len(inputs),
                              '失败', i - len(results), flush=True)
            except KeyboardInterrupt:
                pool.shutdown(wait=False, cancel_futures=True)
                raise
        return {x: results[x] for x in inputs if x in results}

    def html(self, url, folder, parse, refresh=False):
        self.check(url)
        path = self.out / folder / (digest(url) + '.html')
        cached = path.exists() and not refresh
        if cached:
            data = path.read_bytes()
            base = path.with_suffix('.url')
            final = base.read_text() if base.exists() else url
        else:
            response = self.get(url)
            data, final = response.content, response.url
        doc = web_rules.make_doc(data,self.cfg.get('encoding', 'utf-8'))
        result = parse(doc, final)
        if not cached:
            save(path, data)
            save(path.with_suffix('.url'), final.encode())
        return result

    def page(self, src, n, refresh):
        url = src['page_urls'][n-1] if 'page_urls' in src else src['url'].replace('{page}',str(n))
        if self.cfg.get('mode') in ('single','whole','pdf'):
            self.check(url)
            return 1,[dict(source=src['name'],page=1,listing=url,url=url,title=self.cfg['name'])]
        def parse(doc, base):
            last = src.get('pages', 1)
            if 'pagination' in self.cfg:
                p = self.cfg['pagination']
                match = re.search(p['pattern'], clean(doc.select_one(p['selector'])))
                if not match or int(match[1]) != n:
                    raise ValueError(f'实际页码与请求不符 {n}')
                last = int(match[2])
            if not n <= last <= self.cfg.get('max_pages', 10000):
                raise ValueError('页数超出预期')
            rows = []
            if self.cfg.get('profile')=='web':
                web_rules.clean_doc(doc)
                for link,label in web_rules.items(doc,base,self.cfg['item_selector']):
                    if web_rules.is_pdf(link) and not self.cfg.get('attachment_selector'):
                        continue
                    rows.append(dict(source=src['name'],page=n,listing=url,url=link,title=label))
                if not rows:
                    raise ValueError('没有可采集的同站详情链接。')
                return last,rows
            for a in doc.select(self.cfg['item_selector']):
                link = resolve(base, a['href'])
                self.check(link)
                rows.append(dict(source=src['name'], page=n, listing=url, url=link,
                                 title=a.get('title') or clean(a)))
            if not rows:
                raise ValueError('列表为空，请检查选择器')
            return last, rows
        return self.html(url, 'lists', parse, refresh)

    def catalog(self, refresh=False, limit=100):
        # 按栏目顺序、页码、站内行序选取，不能用并发任务的完成顺序。
        records, counts = {}, {}
        for src in self.cfg['sources']:
            last, first = self.page(src, 1, refresh)
            count = counts[src['name']] = dict(pages=last, read=0, rows=0)
            def add(page):
                end, entries = page
                count['read'] += 1
                if end != last:
                    raise ValueError('尾页数字变化，请用 --refresh 重新读取')
                for row in entries:
                    count['rows'] += 1
                    records.setdefault(row['url'], row)
                    if limit and len(records) >= limit:
                        return True
                return False
            if add((last, first)):
                break
            if limit:
                for n in range(2, last+1):
                    if add(self.page(src, n, refresh)):
                        return list(records.values()), counts
            else:
                pages = self.batch(src['name'], range(2, last+1),
                                   lambda n: self.page(src, n, refresh))
                for page in pages.values():
                    add(page)
        return list(records.values()), counts

    def detail(self, url, refresh=False, label=''):
        cfg = self.cfg
        if cfg.get('profile')=='web':
            self.check(url)
            if web_rules.is_pdf(url):
                return dict(title=label or cfg['name'],fields={},text=label or cfg['name'],
                            subtable=[],attachments=[{'label':'PDF','url':url}])
            return self.html(url,'details',lambda doc,base:web_rules.page_text(doc,cfg,base),refresh)
        def parse(doc, base):
            title = clean(doc.select_one(cfg['title_selector']))
            body = doc.select_one(cfg['body_selector'])
            if not title or not clean(body):
                raise ValueError('详情页缺少标题或正文，请核对选择器')
            fields, extra, files = {}, [], []
            if cfg.get('table_selector'):
                table = doc.select_one(cfg['table_selector'])
                if not table:
                    raise ValueError('详情表不存在')
                for tr in table.select('tr'):
                    cells = tr.find_all(['td', 'th'], recursive=False)
                    for k,v in zip(cells[::2], cells[1::2]):
                        key = re.sub(r'\s+', '', clean(k)).rstrip('：:')
                        if key and key != '文本':
                            fields[key] = clean(v)
            if cfg.get('subtable_selector'):
                for tr in doc.select(cfg['subtable_selector'] + ' tr'):
                    extra.append([clean(td) for td in tr.find_all(['td','th'])])
            for key, selector in cfg.get('fields', {}).items():
                fields[key] = clean(doc.select_one(selector))
            if cfg.get('attachment_selector'):
                for a in doc.select(cfg['attachment_selector']):
                    link = resolve(base, a['href'])
                    label = clean(a)
                    if cfg.get('profile') == 'mfa':
                        label = clean(a.find_previous_sibling('a')) or label
                        tr = a.find_parent('tr')
                        if a.find_parent('table', class_='country_list') and tr:
                            tds = tr.find_all('td')
                            if len(tds) > 1:
                                label = clean(tds[1]) + '-' + label
                    files.append({'label': label or '附件', 'url': link})
            return dict(title=title, fields=fields, text=body.get_text('\n', strip=True),
                        subtable=extra, attachments=files)
        return self.html(url, 'details', parse, refresh)

    def download(self, url, title, label, refresh=False):
        self.check(url)
        ext = Path(urlsplit(url).path).suffix.lower()
        if ext not in self.cfg.get('extensions', ['.pdf']):
            raise ValueError('未配置的附件类型 ' + ext)
        def safe(s):
            return re.sub(r'[^\w.-]', '_', s, flags=re.UNICODE)[:38]
        name = safe(title) + '_' + safe(label)[:18] + '_' + digest(url) + ext
        path = self.out / '附件' / name
        meta = self.out / 'checksums' / (digest(url) + '.json')
        if not refresh and path.exists() and meta.exists():
            try:
                info = json.loads(meta.read_text('utf-8'))
            except (ValueError, OSError):
                info = {}
            with path.open('rb') as f:
                if (hashlib.file_digest(f, 'sha256').hexdigest() == info.get('sha256')
                        and info.get('path') == path.relative_to(self.out).as_posix()
                        and info.get('bytes') == path.stat().st_size):
                    return info
        if self.offline:
            raise ValueError('附件缺失或校验失败')
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(ext + '.part')
        for attempt in range(3):
            try:
                with self.get(url, stream=True) as r, temp.open('wb') as f:
                    h = hashlib.sha256()
                    for block in r.iter_content(128 * 1024):
                        h.update(block)
                        f.write(block)
                size = temp.stat().st_size
                with temp.open('rb') as f:
                    header = f.read(1024)
                    f.seek(max(0, size-8192))
                    tail = f.read()
                if not size or b'<html' in header.lower() or (ext == '.pdf' and
                        (b'%PDF-' not in header or b'%%EOF' not in tail)):
                    raise ValueError('附件为空、返回网页或 PDF 首尾不完整')
                info = dict(path=path.relative_to(self.out).as_posix(), bytes=size,
                            sha256=h.hexdigest())
                temp.replace(path)
                save_json(meta, info)
                return info
            except (requests.exceptions.ChunkedEncodingError, requests.exceptions.ConnectionError,
                    requests.exceptions.Timeout, ValueError):
                if attempt == 2:
                    raise
                time.sleep(2**(attempt+1))
            finally:
                temp.unlink(missing_ok=True)


def write_csv(path, rows, required):
    columns = list(dict.fromkeys(required + [k for row in rows for k in row]))
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, fieldnames=columns)
    writer.writeheader()
    for row in rows:
        # 电子表格打开时，避免把站点给出的字符串当成公式。
        writer.writerow({k: "'" + v if isinstance(v, str) and
                         v.lstrip().startswith(('=', '+', '-', '@')) else v
                         for k, v in row.items()})
    save(path, buf.getvalue().encode('utf-8-sig'))


def index_html(name, records, report):
    esc = html.escape
    parts = ['''<!doctype html><html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>本地文献目录</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f6f5f0;color:#182f36;font:16px/1.65 system-ui,sans-serif}
main{max-width:1040px;margin:auto;padding:38px 5% 80px}h1{font:700 clamp(25px,5vw,36px) serif;margin:.3em 0}
header{border-top:4px solid #214d56;padding:18px 0}small,summary,aside{font-size:14px;color:#506369}
a{color:#09665d;text-underline-offset:4px}nav{display:flex;align-items:center;gap:16px;position:sticky;top:0;
background:#f6f5f0;padding:12px 0;border-bottom:1px solid #b4c2bf}input{font:inherit;min-width:0;
padding:10px 14px;border-radius:5px;border:1px solid #acbdbb;flex:1}article{padding:20px 0;border-bottom:1px solid #cbd4ce}
h2{font-size:18px;line-height:1.55;margin:6px 0}aside{display:flex;gap:16px;flex-wrap:wrap}
.files a{display:inline-block;padding:3px 12px;margin:7px 8px 5px 0;background:#ddebe6;border-radius:4px;text-decoration:none}
.files a:hover{background:#c6dfd7}summary{cursor:pointer;margin:5px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;
font:15px/1.7 system-ui,sans-serif;background:white;padding:18px}b{color:#a14320}article[hidden]{display:none}
</style></head><body><main><header><small>本地文献目录　/　''',
        esc(report['生成时间'][:10]), '</small><h1>', esc(name), '</h1>',
        f"{report['详情成功']} 条详情 · {report['下载成功']} 份附件 · {report['失败数']} 项失败",
        '　<a href="目录.csv">目录 CSV</a>　<a href="附件清单.csv">附件清单</a></header>',
        '<nav><input id="search" type="search" aria-label="搜索" placeholder="搜索标题、国家、年份或语种"><span id="count"></span></nav>']
    for i, rec in enumerate(records, 1):
        fields = rec['fields']
        badges = [fields.get(k, '') for k in ['类别','领域','我国签署时间','签署地点']]
        parts.append(f'<article><aside>第 {i} 条　' + esc('　'.join(filter(None,badges))) +
                     ' <a target="_blank" rel="noopener" href="' + esc(rec['url']) +
                     '">官网详情 ↗</a></aside><h2>' + esc(rec['title']) + '</h2><div class="files">')
        if rec.get('text_file'):
            parts.append('<a href="'+quote(rec['text_file'])+'">TXT 正文</a>')
        for f in rec['attachments']:
            if f.get('path'):
                parts.append('<a target="_blank" rel="noopener" href="' + quote(f['path']) +
                             '">' + esc(f['label']) + '</a>')
            else:
                parts.append('<b>' + esc(f['label']) + ' 未下载 </b>')
        parts.append('</div><details><summary>查看网页信息</summary><pre>' +
                     esc(rec['text']) + '</pre></details></article>')
    parts.append(r'''</main><script>
const input=document.getElementById("search"), counter=document.getElementById("count");
const entries=Array.from(document.querySelectorAll("article"),el=>[el,el.textContent.toLowerCase()]);
function filter(){
 const words=input.value.toLowerCase().trim().split(/\s+/);let n=0;
 for(const [el,text] of entries){el.hidden=!words.every(w=>text.includes(w));if(!el.hidden)n++}
 counter.textContent=n+" / "+entries.length+" 条";
}
input.addEventListener("input",filter);filter();
</script></body></html>''')
    return ''.join(parts).encode()


def run(args):
    cfg = json.loads(args.config.read_text(encoding='utf-8'))
    out = args.config.resolve().parent / cfg['output']
    if args.offline and not out.exists():
        raise ValueError('离线模式需要已有数据目录')
    archive = Archive(cfg, out, args.offline)
    limit = None if args.all else args.limit
    if cfg.get('engine') in ('browser','data'):
        if args.offline:
            raise ValueError('动态模式与数据源模式需要联网，请直接打开已有目录。')
        if cfg['engine']=='browser':
            from browser_reader import browse
            records,counts=browse(archive,limit)
        else:
            from data_reader import read_data
            records,counts=read_data(archive,limit)
        rows=records
        if not records:
            save_json(out/'失败清单.json',archive.errors)
            raise ValueError('未提取到记录。请检查网页类型、访问权限及失败清单。')
    else:
        rows, counts = archive.catalog(args.refresh, limit)
        print('目录去重后', len(rows), '条', counts, flush=True)
        lookup = {row['url']: row for row in rows}
        details = archive.batch('详情', lookup, lambda u: archive.detail(u, args.refresh, lookup[u]['title']))
        records = [{**lookup[url], **detail} for url,detail in details.items()]
    files={}
    for record in records:
        for item in record['attachments']:
            files.setdefault(item['url'], (record['title'], item['label']))
    # OCR sees only completed, verified PDFs, never partial network writes.
    from auto_ocr import OCRDispatcher
    with OCRDispatcher(enabled=not args.no_ocr) as ocr:
        def fetch_attachment(url):
            info = archive.download(url, *files[url], args.refresh_files)
            ocr.ready(out / info['path'], info['sha256'])
            return info
        downloaded = archive.batch('附件', files, fetch_attachment)
    catalog, manifest = [], []
    for i, record in enumerate(records, 1):
        if cfg.get('export_txt') and not web_rules.is_pdf(record['url']):
            short = re.sub(r'[^\w.-]', '_',record['title'])[:42]
            name = short+'_'+digest(record['url']+str(i))[:10]+'.txt'
            save(out / '网页正文' / name,record['text'].encode('utf-8'))
            record['text_file']='网页正文/'+name
        attached = record['attachments']
        for item in attached:
            item.update(downloaded.get(item['url'], {}))
            manifest.append({'序号': i, '标题': record['title'], '标注': item['label'],
                             '本地文件': item.get('path', ''), '原始链接': item['url'],
                             '字节数': item.get('bytes', ''), 'SHA256': item.get('sha256', '')})
        catalog.append({'序号': i, '标题': record['title'], **record['fields'],
                        '栏目': record['source'], '列表页码': record['page'],
                        '详情网址': record['url'], '附件数': len(attached),
                        '下载成功': sum('path' in a for a in attached),
                        '附件标注': ' | '.join(a['label'] for a in attached),
                        '本地文件': ' | '.join(a.get('path', '') for a in attached)})
    report = {'生成时间': datetime.now().astimezone().isoformat(timespec='seconds'),
              '来源': cfg['name'], '范围': limit or '全部栏目', '栏目统计': counts,
              '目录记录': len(rows), '详情成功': len(records),
              '无附件详情': sum(not r['attachments'] for r in records),
              '附件链接去重后': len(files), '下载成功': len(downloaded),
              '附件字节数': sum(v['bytes'] for v in downloaded.values()),
              '失败数': len(archive.errors)}
    if args.offline and archive.errors:
        print('离线检查发现缺失或错误，已保留原有索引。联网重跑同范围命令即可补齐。', file=sys.stderr)
        return 1
    save_json(out / '采集报告.json', report)
    save_json(out / '详情.json', records)
    save_json(out / '失败清单.json', archive.errors)
    write_csv(out / '目录.csv', catalog, ['序号', '标题'])
    write_csv(out / '附件清单.csv', manifest, ['序号','标题','标注','本地文件','原始链接'])
    save(out / '打开目录.html', index_html(cfg['name'], records, report))
    summary={k:v for k,v in counts.items() if k!='翻页记录'}
    print(json.dumps({**report,'栏目统计':summary}, ensure_ascii=False, indent=2))
    print('打开目录', out / '打开目录.html')
    if (not archive.errors and not args.no_ocr and not args.offline and not ocr.failed
            and os.environ.get('MERCURY_INSIDE')!='1'):
        from auto_ocr import launch
        try:
            marker=out/'采集完成.mercurybatch'
            save_json(marker,{'version':1,'records':len(records)})
            launch([marker])
        except Exception as e:
            print('入库分析通知未送达，可在 Mercury 中手动选择本次采集目录。',str(e)[:160])
    return int(bool(archive.errors))


def main():
    parser = argparse.ArgumentParser(description='下载公开 HTML 目录、详情与附件，默认取前 100 条。')
    parser.add_argument('--config', type=Path, default=ROOT / 'treaty.json', help='站点 JSON 配置')
    size = parser.add_mutually_exclusive_group()
    size.add_argument('--limit', type=int, default=100, help='从首条开始的总条数上限')
    size.add_argument('--all', action='store_true', help='读取配置的所有栏目和分页')
    parser.add_argument('--refresh', action='store_true', help='重新获取列表和详情，仍复用已校验附件')
    parser.add_argument('--refresh-files', action='store_true', help='强制重新下载附件')
    parser.add_argument('--offline', action='store_true', help='只读本地缓存，校验并重建目录')
    parser.add_argument('--no-ocr', action='store_true', help='只下载文件，不自动交给Mercury OCR')
    args = parser.parse_args()
    if args.limit <= 0 or (args.offline and (args.refresh or args.refresh_files)):
        parser.error('条数必须为正数，离线模式不能和刷新同时使用')
    try:
        return run(args)
    except KeyboardInterrupt:
        print('已停止，重新运行同一命令可复用已保存的文件。', file=sys.stderr)
        return 130
    except (OSError, ValueError, KeyError, requests.RequestException) as e:
        print('未完成', str(e), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
