"""Public, rendered pages in an isolated Chromium context. No persistent profile."""
import copy
import os
import re
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlsplit, unquote
from web_rules import (check_public_host, public_url, flat, make_doc, clean_doc, guess_body,
                       guess_list, is_pdf, items, local_link, page_text, INVALID)
from playwright.sync_api import sync_playwright, Error as BrowserError

ROOT=Path(__file__).resolve().parent
os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH',str(ROOT/'.browsers'))

# Only pagination controls are eligible for automatic clicks. Never touch forms or challenges.
CONTROL=r"""({custom, nextNumber, first})=>{
 const visible=e=>e.getClientRects().length && !e.disabled && e.getAttribute('aria-disabled')!=='true'
     && !e.closest('form,[role=dialog],.disabled,[inert]') && getComputedStyle(e).visibility!=='hidden';
 const label=e=>(e.innerText||e.getAttribute('aria-label')||e.title||'').trim().replace(/\s+/g,' ');
 const numeric=e=>{
    const m=label(e).match(/^(?:(?:go to )?page\s*|第\s*)?(\d{1,6})(?:\s*页)?$/i);
    return m?Number(m[1]):0;
 };
 const selected=e=>e.matches('[aria-current=page],[aria-current=true],[aria-selected=true],.active,.current,.selected,.on,strong,b')||
   !!e.closest('li.active,li.current,li.selected');
 const target=e=>{
   if(!visible(e)||e.matches('[download]'))return false;
   let href=e.getAttribute('href')||'';
   if(href && !href.startsWith('javascript:')){
      try{if(new URL(href,document.baseURI).origin!==location.origin)return false}catch{return false}
   }
   return true;
 };
 if(custom&&!first)return [...document.querySelectorAll(custom)].find(target)||null;
 const buttons='a,button,[role=button],li,span,[onclick],strong,b';
 const els=[...document.querySelectorAll(buttons+',.load-more,.loadMore')];
 const walk=new Set();
 let next=null,more=null;
 for(const e of els){
   if(!target(e)||e.childElementCount>5)continue;
   const t=label(e);
   if(!first&&/^(加载更多(?:内容|文章|数据|结果)?|点击加载更多|查看更多(?:内容|文章|结果)|展开更多|load more(?: posts| items| articles| results)?|show more(?: results)?)[\s›»>→.。…]*$/i.test(t))more=more||e;
   if(!first&&(/^(下一页|下页|下一頁|后一页|next(?: page)?)[\s›»>→.。…]*$/i.test(t)||e.rel==='next'))next=next||e;
   if(!numeric(e))continue;
   for(let group=e.parentElement,level=0;group&&level<4;group=group.parentElement,level++){
      if(group===document.documentElement||walk.has(group))break;
      walk.add(group);
      const pager=group.matches('[class*=pagin i],[class*=pager i],[class*=pages i],nav[aria-label*=page i],.page,.fenye,[class*=page-bar],[class*=page_num]');
      if(group.childElementCount>80 || (group.innerText||'').length>650) continue;
      const nodes=[...group.querySelectorAll(buttons)].filter(el=>numeric(el)>0 && el.getClientRects().length);
      const nums=[...new Set(nodes.map(numeric))];
      if(nums.length<2&&!pager)continue;
      if(!pager && (!nums.some((v,i)=>i&&v===nums[i-1]+1)||Math.min(...nums)>999))continue;
      const plain=nodes.filter(el=>el.matches('span')&&!el.closest('a,button,[role=button],[onclick]'));
      const active=nodes.find(selected)||nodes.find(el=>el.disabled)||(plain.length===1?plain[0]:null);
      const current=active?numeric(active):nextNumber-1;
      const want=first?1:current+1;
      if(first&&(!active||current===1))continue;
      const match=nodes.filter(el=>numeric(el)===want && target(el)&&!selected(el));
      const chosen=match.find(el=>el.matches('a,button,[role=button],[onclick]'))||match.at(-1);
      if(chosen)return chosen;
      if(pager&&!first){
         const arrow=[...group.querySelectorAll(buttons)].find(el=>target(el)&&/^(>|›|»|→)$/.test(label(el)));
         if(arrow)next=next||arrow;
      }
   }
 }
 return more||next;
}"""
SCROLL="""()=>{
 const nodes=[document.scrollingElement,...document.querySelectorAll('main,section,div,ul,article,[role=feed],[role=list]')];
 let n=0;
 for(const e of nodes){
    if(!e||e.clientHeight<110||e.scrollHeight-e.clientHeight<12||!e.getClientRects().length) continue;
    if(e!==document.scrollingElement&&!/(auto|scroll)/.test(getComputedStyle(e).overflowY))continue;
    const before=e.scrollTop;
    e.scrollTop=Math.min(e.scrollHeight,before+Math.max(120,e.clientHeight*0.86));
    if(e.scrollTop>before+1)n++;
    if(n>=4)break;
 }
 return n;
}"""
BLOCKED=r"""()=>{
 const visible=e=>e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden';
 const body=(document.body?.innerText||'').slice(0,3500);
 const t=document.title+' '+body;
 return /请完成.{0,10}验证|请进行.{0,10}验证|拖动滑块|人机验证|安全验证|请输入验证码|verify (that )?you are human|checking your browser|just a moment[.…]|are you a robot|security check|captcha challenge|请先登录后|登录后继续|sign in to continue/i.test(t)
  || [...document.querySelectorAll('input[type=password],input[autocomplete=one-time-code],input[name*=captcha i],iframe[src*=captcha i],iframe[src*="challenges.cloudflare.com"]')].some(visible);
}"""
SNAPSHOT="""()=>{
 const root=document.documentElement.cloneNode(true);
 const originals=document.documentElement.querySelectorAll('*'), clones=root.querySelectorAll('*');
 for(let i=0;i<originals.length;i++){
    const e=originals[i], c=clones[i];
    if(e.shadowRoot) c.innerHTML=e.shadowRoot.innerHTML;
    if(!e.closest('head') && (e.hidden||getComputedStyle(e).display==='none'||getComputedStyle(e).visibility==='hidden')) c.setAttribute('hidden','');
    if(e.matches('a[href]') && e.href) c.setAttribute('href',e.href);
 }
 root.querySelectorAll('script,style,form input,textarea,template,noscript,svg').forEach(e=>e.remove());
 return root.outerHTML;
}"""


def row(url,title,txt,base,step,files=None,fields=None):
    return dict(source='公开网页',page=step,listing=base,url=url,title=title,text=txt,
                fields=fields or {},attachments=files or [],subtable=[])


class Browser:
    def __init__(self, archive, preview=False):
        self.a=archive
        self.cfg=archive.cfg
        self.preview=preview
        self.hosts=set(self.cfg['allowed_hosts'])
        self.checked=set(self.hosts)
        self.verifying=False
        self.headed=False
        self.last=0
        self.pw=self.engine=self.context=self.tab=None

    def __enter__(self):
        self.pw=sync_playwright().start()
        try:
            self.launch(self.cfg.get('visible',False) and not self.preview)
        except Exception:
            self.__exit__()
            raise
        return self

    def launch(self,headed):
        if self.engine: self.engine.close()
        self.headed=headed
        self.engine=self.pw.chromium.launch(headless=not headed,chromium_sandbox=True,executable_path=os.environ.get('MERCURY_BROWSER'))
        self.context=self.engine.new_context(accept_downloads=False,service_workers='block',
                            viewport={'width':1360,'height':900},locale='zh-CN')
        self.context.route('**/*',self.guard)
        self.context.route_web_socket('**/*',lambda ws:ws.close())
        self.tab=self.context.new_page()
        self.tab.set_default_timeout(7000)
        self.context.on('page',lambda p:p.close() if p!=self.tab else None)

    def guard(self,route):
        req=route.request
        try:
            u=urlsplit(req.url)
            if u.scheme!='https' or not u.hostname or u.username or u.port not in (None,443):
                return route.abort()
            if req.resource_type in ('media','font') or req.method not in ('GET','HEAD','OPTIONS'):
                # Allow normal application data requests, never submit forms or replay actions.
                if not (self.verifying and req.method=='POST' and u.netloc in self.hosts) and not (req.method=='POST' and req.resource_type in ('xhr','fetch') and
                        u.netloc in self.hosts and self.cfg.get('allow_page_post',False)):
                    return route.abort()
            if req.resource_type=='document' and (req.frame==self.tab.main_frame or u.netloc in self.hosts):
                self.a.check(req.url)
                if not self.a.rules['https://'+u.netloc].can_fetch('PublicArchiveBot',req.url):
                    return route.abort()
            if u.netloc not in self.checked:
                check_public_host(u.hostname)
                self.checked.add(u.netloc)
            return route.continue_()
        except Exception:
            try: route.abort()
            except BrowserError: pass

    def __exit__(self,*args):
        try:
            if self.engine:self.engine.close()
        finally:
            if self.pw:self.pw.stop()

    def settle(self):
        try: self.tab.wait_for_load_state('domcontentloaded',timeout=8000)
        except BrowserError: pass
        self.tab.wait_for_timeout(int(self.cfg.get('wait_ms',950)))

    def verify(self):
        # Verification is a hard pause. No captcha controls, OCR, tokens or passwords are accessed.
        if not self.tab.evaluate(BLOCKED): return
        if not self.headed:
            target=public_url(self.tab.url)
            self.launch(True)
            self.tab.goto(target,wait_until='domcontentloaded',timeout=40000)
            self.settle()
        self.verifying=True
        self.tab.bring_to_front()
        print('需要验证，请在打开的浏览器窗口中完成。通过后自动继续，最长等待 5 分钟。',file=__import__('sys').stderr,flush=True)
        until=time.monotonic()+300
        clear=0
        while time.monotonic()<until:
            self.tab.wait_for_timeout(1000)
            try:
                if self.tab.evaluate(BLOCKED) or not self.tab.evaluate('()=>!!document.body?.innerText.trim()'):
                    clear=0
                else:
                    clear+=1
                    if clear>=2:
                        self.verifying=False
                        self.a.check(self.tab.url)
                        self.settle()
                        return
            except BrowserError:
                if self.tab.is_closed(): raise
        raise PermissionError('验证未完成，已停止。未保存验证页。')

    def visit(self,url):
        self.a.check(url)
        time.sleep(max(0,self.last+self.a.delay-time.monotonic()))
        self.last=time.monotonic()
        response=self.tab.goto(url,wait_until='domcontentloaded',timeout=40000)
        self.settle()
        challenge=self.tab.evaluate(BLOCKED)
        self.verify()
        if response and response.status>=400 and not challenge:
            raise ValueError(f'网页返回 HTTP {response.status}，未采集')
        self.a.check(self.tab.url)

    def frames(self):
        return [f for f in self.tab.frames if f==self.tab.main_frame or
                urlsplit(f.url).netloc in self.hosts or f.url=='about:srcdoc']

    def snapshot(self):
        self.verify()
        base=public_url(self.tab.url)
        self.a.check(base)
        doc=make_doc(self.tab.evaluate(SNAPSHOT).encode(),'utf-8')
        for f in self.frames():
            if f==self.tab.main_frame:continue
            try:
                if f.evaluate(BLOCKED): raise PermissionError('内嵌页面要求验证，请单独打开该页。')
                child=make_doc(f.evaluate(SNAPSHOT).encode(),'utf-8')
                if child.body and doc.body:
                    box=doc.new_tag('section')
                    box['class']='embedded-frame'
                    box.extend(list(child.body.contents))
                    doc.body.append(box)
            except BrowserError:continue
        return doc,base

    def advance(self,number,first=False):
        for frame in ([] if first else self.frames()):
            if frame.evaluate(BLOCKED): continue
            if frame.evaluate(SCROLL):
                self.settle()
                return '滚动'
        if self.cfg.get('follow_pages',True):
            for frame in self.frames():
                if frame.evaluate(BLOCKED): continue
                ctl=frame.evaluate_handle(CONTROL,{'custom':self.cfg.get('next_selector'),'nextNumber':number,'first':first})
                element=ctl.as_element()
                if not element:continue
                href=element.get_attribute('href') or ''
                if href and not href.startswith(('javascript:','#')):
                    from urllib.parse import urljoin
                    url=public_url(urljoin(frame.url,href))
                    if is_pdf(url):continue
                    self.a.check(url)
                    if frame==self.tab.main_frame and url!=self.tab.url:
                        self.visit(url)
                        return '翻页'
                if element.get_attribute('target')=='_blank' and not href:continue
                element.click(timeout=4000)
                self.settle()
                return '翻页'
        if not first:self.settle()
        return '等待'


def describe(a,mode):
    cfg=a.cfg
    url=cfg['sources'][0]['url']
    with Browser(a,preview=True) as b:
        b.visit(url)
        doc,base=b.snapshot()
        work=copy.deepcopy(doc)
        clean_doc(work,mode in ('feed','site'))
        title=(flat(doc.title) or flat(doc.select_one('h1')) or urlsplit(url).netloc)[:120]
        selector,links=guess_list(work,base)
        if not cfg.get('attachment_selector'):links=[x for x in links if not is_pdf(x[0])]
        main=work.select_one('article,main,.article-content,#content')
        signals=dict(links=len(list(items(work,base,'a[href]'))),tables=len(work.select('table')),
                     article=sum(len(flat(p)) for p in main.select('p')) if main else 0,
                     pdf_links=sum(is_pdf(u) for u,_ in links),
                     pager=bool(b.tab.evaluate_handle(CONTROL,{'nextNumber':2,'first':False}).as_element()))
        if mode=='auto':
            article=main and signals['article']>240 and not signals['pager'] and (main.name=='article' or len(links)<4)
            mode='dynamic-list' if selector and len(links)>=3 and not article else 'feed'
        cfg.update(engine='browser',mode=mode,name=title)
        warnings=[]
        if mode=='dynamic-list':
            if not selector or not links:
                raise ValueError('没有识别到重复的同站详情链接，请选“滚动与翻页正文”采集页面上显示的内容。')
            cfg['item_selector']=selector
            samples=[x[1][:100] for x in links[:4]]
            kind='动态列表及详情'
            count=len(links)
            candidate=next((u for u,_ in links if not is_pdf(u)),None)
            if candidate:
                b.visit(candidate)
                d,v=b.snapshot()
                copydoc=copy.deepcopy(d)
                clean_doc(copydoc)
                cfg['body_selector']=guess_body(copydoc)
                result=page_text(d,cfg,v)
                signals['detail_chars']=len(result['text'])
                samples.append('首条详情　'+result['text'][:180])
        else:
            cfg['body_selector']='body'
            result=page_text(doc,{**cfg,'mode':'whole'},base)
            samples=[result['text'][:400]]
            count=1
            if mode=='site':
                kind='同站公开链接，最多两层'
                warnings.append('会沿同一域名的公开链接继续访问，建议先试 5 条。')
            else:
                kind='滚动与翻页正文'
                warnings.append('记录每次出现的新文字，不逐个打开详情。若要逐篇下载，请选“动态列表及详情”。')
        if cfg.get('body_selector')=='body' and mode=='dynamic-list':
            warnings.append('未定位到独立正文区，详情可能含菜单和页脚。')
        return title,kind,count,samples,warnings,signals


def browse(a,limit,cache=False):
    cfg=a.cfg
    start=cfg['sources'][0]['url']
    mode=cfg['mode']
    cap=limit or int(cfg.get('max_records',10000))
    steps=min(10000,max(1,int(cfg.get('max_steps',1000))))
    stats={'开始地址':start,'动作次数':0,'滚动':0,'翻页':0,'访问网页':0,'停止原因':'已达到操作上限'}
    records=[]
    with Browser(a) as b:
        def load(address):
            b.visit(address)
            stats['访问网页']+=1
        def pdf_record(url,label,step):
            return row(url,label,label,start,step,[{'url':url,'label':'PDF'}])
        def extract(doc,base,whole=False):
            conf={**cfg,'mode':'whole','body_selector':'body'} if whole else cfg
            return page_text(doc,conf,base)
        def detail(url,label,step):
            if is_pdf(url):return pdf_record(url,label,step)
            load(url)
            doc,base=b.snapshot()
            data=extract(doc,base)
            return dict(source='动态列表',page=step,listing=start,url=base,**data)
        def failure(target,e):
            if isinstance(e,PermissionError) or b.tab.is_closed(): raise e
            a.errors.append(dict(stage='网页',target=target,error=str(e)[:250]))
        if mode=='site':
            pending=deque([(start,cfg['name'],0)])
            visited={start}
            while pending and stats['访问网页']<steps and len(records)<cap:
                url,label,depth=pending.popleft()
                try:
                    if is_pdf(url):
                        records.append(pdf_record(url,label,len(records)+1))
                        continue
                    load(url)
                    doc,base=b.snapshot()
                    if depth<int(cfg.get('depth',2)):
                        for link,caption in items(doc,base,'a[href]'):
                            if link in visited or (is_pdf(link) and not cfg.get('attachment_selector')):continue
                            if not urlsplit(link).path.startswith(cfg.get('path_prefix','/')):continue
                            visited.add(link)
                            pending.append((link,caption,depth+1))
                    data=extract(doc,base,True)
                    records.append(dict(source='同站',page=len(records)+1,listing=start,url=base,**data))
                except Exception as e:failure(url,e)
            stats['停止原因']='同站队列已空' if not pending else '达到条数或访问页数上限'
            return records,stats
        load(start)
        if cfg.get('follow_pages',True):b.advance(1,first=True)
        found={}
        seen=set()
        chunks=[]
        semantic=[];seen_blocks=set()
        attachments={}
        idle=0
        for step in range(steps+1):
            doc,base=b.snapshot()
            if step==0 or action=='翻页':
                stats.setdefault('翻页记录',[]).append({'序号':stats['翻页']+1,'地址':base})
            previous=len(found) if mode=='dynamic-list' else len(chunks)
            if mode=='dynamic-list':
                clean_doc(doc)
                for link,label in items(doc,base,cfg['item_selector']):
                    if is_pdf(link) and not cfg.get('attachment_selector'):continue
                    found.setdefault(link,(label,step+1))
                    if len(found)>=cap: break
                current=len(found)
            else:
                data=extract(doc,base,True)
                # Preserve repeated lines within a snapshot; remove overlap between snapshots.
                lines=data['text'].splitlines()
                from collections import Counter
                occurrences=Counter()
                new=[]
                for line in lines:
                    occurrences[line]+=1
                    key=(line,occurrences[line])
                    if key not in seen:
                        new.append(line)
                        seen.add(key)
                for block in data.get('web_blocks',[]):
                    key=repr(block)
                    if key not in seen_blocks:
                        seen_blocks.add(key);semantic.append(block)
                if new:chunks.append('\n'.join(new))
                for f in data['attachments']:
                    if len(attachments)<cap:attachments[f['url']]=f
                current=len(chunks)
            if step%5==0:print(f'已操作 {step} 次，收集 {current} 组内容',flush=True)
            if step==0 or action=='翻页':
                stats['翻页记录'][-1]['新增内容组数']=current-previous
            if mode=='feed' and limit and stats['翻页']>=limit-1:
                stats['停止原因']='达到翻页范围上限'
                break
            if len(found)>=cap:
                stats['停止原因']='达到详情条数上限'
                break
            if step>=steps:break
            idle=idle+1 if current==previous and step and action!='滚动' else 0
            if idle>=3:
                stats['停止原因']='连续 3 次没有新增内容，可能已至末页，也可能是页面未加载'
                break
            action=b.advance(stats['翻页']+2)
            if action=='翻页' and b.tab.url!=base:stats['访问网页']+=1
            stats['动作次数']+=1
            if action in ('滚动','翻页'):stats[action]+=1
        if mode=='dynamic-list':
            if not found:raise ValueError('未找到动态链接，请检查选择器。')
            for link,(label,step) in found.items():
                try:records.append(detail(link,label,step))
                except Exception as e:failure(link,e)
        elif chunks:
            records.append(row(start,cfg['name'],'\n\n'.join(chunks),start,1,list(attachments.values())))
            if semantic:records[-1]['web_blocks']=semantic
    return records,stats
