"""A local Chromium application. No UI listening socket or webpage access to bindings."""
import json,os,sys,subprocess,threading,queue,base64,shutil,time,io,tempfile
from pathlib import Path
import gestures
HOME=Path(__file__).resolve().parent
DATA=Path(os.environ.get('LOCALAPPDATA',HOME))/'Mercury'
WORK=DATA/'Data'
URL='http://127.0.0.1/mercury/'
STOP=threading.Event()
events=queue.Queue()
tasks=queue.Queue()
docs=queue.Queue()
triple=True
catalog={}
config=None
approved=None
api=None
active=None
def send(**values):events.put(values)
def execute(request,accept=None):
    global active
    # Use console Python with CREATE_NO_WINDOW for reliable piped stdin/out.
    interpreter=str(HOME/'python.exe') if os.name=='nt' else sys.executable
    command=[interpreter,'-X','utf8',str(HOME/'app/core.py')]
    with subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
        cwd=WORK,encoding='utf-8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
        if request['op']=='crawl':active=proc
        proc.stdin.write(json.dumps(request)+'\n');proc.stdin.close()
        result={}
        for line in proc.stdout:
            if line.startswith('@Mercury@'):
                obj=json.loads(line[9:])
                if obj.get('ready') and accept:
                    for pdf in obj['ready']:accept(pdf)
                elif 'page' in obj:send(status=f"OCR  ·  {obj['page']} / {obj['total']}")
                else:result.update(obj)
            elif request['op']=='crawl' and line.strip():send(status=line.strip()[:180])
        if active is proc:active=None
        if proc.wait() or 'error' in result:raise RuntimeError(result.get('error','MercuryCore · '+str(proc.returncode)))
        return result

def report(pdf,info):
    folder=Path(info['folder'])
    r=json.loads((folder/'质检.json').read_bytes())
    catalog[pdf]=(folder,r)
    warnings=[p['page'] for p in r['pages'] if p['warnings'] and not r['accepted']]
    send(doc=dict(id=pdf,name=Path(pdf).name,total=len(r['pages']),warnings=warnings,accepted=r['accepted']),focus=bool(warnings))

def ocrworker():
    while True:
        q=docs.get()
        try:report(q['pdf'],execute(q))
        except Exception as e:send(error=Path(q['pdf']).name+' · '+str(e))
        finally:docs.task_done()

def review(q):
    pdf=q['id'];folder,r=catalog[pdf];i=int(q['index'])
    if not 0<=i<len(r['pages']):raise IndexError(i)
    from pdf_engine import Document
    from PIL import Image
    img=io.BytesIO()
    with Document(pdf) as doc:Image.fromarray(doc[i].raster(1400,False)).save(img,'PNG')
    send(review=dict(id=pdf,index=i,page=r['pages'][i],token=r['run'],image=base64.b64encode(img.getvalue()).decode()))

def proposal(path,en):
    global approved
    approved=None
    docs.join()
    send(**execute(dict(op='profile',root=str(path),english=en)),focus=True)

def handle(q):
    global config,api,approved
    op=q['op']
    if op=='trigger':
        send(focus=True,capture=True)
        q=dict(op='analyze',mode='auto',pdfs=True,url=gestures.address(q['hwnd']))
        send(url=q['url']);op='analyze'
    if op=='analyze':
        config=None
        res=execute(q)
        config=res['analysis']
        send(**res,focus=True)
    elif op=='crawl':
        if not config or q['config']!=config['config']:raise ValueError('请重新分析 / Analyze again')
        seen=set()
        def add(pdf):
            if pdf not in seen:
                seen.add(pdf);docs.put(dict(op='read',pdf=pdf,language='auto'))
        send(**execute(q,add if q['ocr'] else None))
        docs.join()
        if q['ocr'] or not q['pdfs']:proposal(config['output'],q['english'])
    elif op=='pick':
        for path in gestures.picker(True):docs.put(dict(op='read',pdf=path,language=q['language']))
    elif op=='review':review(q)
    elif op in ('retry','edit','accept'):
        pdf=q['pdf']
        if catalog[pdf][1]['run']!=q['token']:raise ValueError('Reload document')
        if op=='retry' and q.get('confirmed')!=True:raise ValueError('Confirm retry')
        docs.put(q);docs.join()
    elif op=='directory':
        for path in gestures.picker(False):proposal(path,q['english'])
    elif op in ('configure','dbstatus','autostatus'):
        if op=='configure':approved=None
        send(**execute(q))
    elif op=='dryrun':
        approved=None
        res=execute(q)
        approved=res['planResult']['batch']
        send(**res)
    elif op=='import':
        if not approved or q['batch']!=approved:raise ValueError('请先预览 / Preview first')
        approved=None
        send(**execute(q))
    elif op=='restore':
        path=gestures.picker(False)
        if path:os.startfile(execute(dict(op='restore',root=path[0],batch=q['batch']))['dbstatus'])
    elif op=='results':
        path=catalog[q['id']][0] if q.get('id') else WORK
        os.startfile(path)
    elif op=='api':
        if api and api.poll() is None:
            api.terminate();api.wait(timeout=5);api=None;send(api=False)
        else:
            execute(dict(op='dbstatus'))
            api=subprocess.Popen([sys.executable,'-X','utf8',str(HOME/'MercuryAPI/server.py')],cwd=WORK,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            import urllib.request
            for _ in range(60):
                time.sleep(.18)
                if api.poll() is not None:break
                try:
                    with urllib.request.urlopen('http://127.0.0.1:8765/api/batches',timeout=1) as response:
                        if isinstance(json.load(response),list) and api.poll() is None:
                            send(api=True);return
                except OSError:pass
            if api.poll() is None:api.terminate()
            raise ValueError('请检查数据库和 8765 端口 / Check DB and port 8765')
    else:raise ValueError('Unknown operation')

def worker():
    while True:
        q=tasks.get()
        try:
            send(busy=True)
            handle(q)
        except Exception as e:send(error=str(e)[:500],focus=True)
        finally:send(busy=False);tasks.task_done()

def bridge(source,q):
    global triple
    if source['frame']!=source['page'].main_frame or source['frame'].url!=URL:raise ValueError('Blocked')
    if q['op']=='poll':
        out=[]
        while len(out)<40:
            try:out.append(events.get_nowait())
            except queue.Empty:break
        if any(item.get('focus') for item in out):
            source['page'].bring_to_front()
            if os.name=='nt':
                import ctypes as c
                ui=c.windll.user32
                ui.FindWindowW.restype=c.c_void_p
                win=ui.FindWindowW('Chrome_WidgetWin_1','Mercury')
                if win:
                    hwnd=c.c_void_p(win)
                    if ui.IsIconic(hwnd):ui.ShowWindow(hwnd,9)
                    if not ui.SetForegroundWindow(hwnd):ui.FlashWindow(hwnd,True)
        return out
    if q['op']=='gesture':triple=q['enabled'] is True
    elif q['op']=='stop':
        if active and active.poll() is None:active.terminate()
    else:tasks.put(q)
    return True

def display(pw,headless=False):
    ctx=pw.chromium.launch_persistent_context('',executable_path=os.environ['MERCURY_BROWSER'],headless=headless,
        chromium_sandbox=True,no_viewport=True,service_workers='block',args=['--app=about:blank','--window-size=1300,850','--disable-gpu'])
    tab=ctx.pages[0] if ctx.pages else ctx.new_page()
    assets={URL+n:(HOME/('desktop.'+ext)).read_bytes() for n,ext in [('','html'),('desktop.js','js'),('desktop.css','css')]}
    def route(r):
        u=r.request.url
        if u not in assets:r.abort();return
        mime='text/html' if u==URL else 'text/css' if u.endswith('.css') else 'text/javascript'
        r.fulfill(body=assets[u],content_type=mime+'; charset=utf-8',headers={
            'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; img-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})
    ctx.route('**/*',route)
    tab.expose_binding('mercury',bridge)
    tab.goto(URL)
    return ctx,tab

def main():
    from playwright.sync_api import sync_playwright
    WORK.mkdir(parents=True,exist_ok=True)
    os.environ.update(MERCURY_RESOURCES=str(HOME),MERCURY_WORKSPACE=str(WORK),MERCURY_BROWSER=str(HOME/'chrome-win/chrome.exe'),
        MERCURY_INSIDE='1',MERCURY_TESS=str(HOME/'tessdata'))
    for target in [worker,ocrworker]:threading.Thread(target=target,daemon=True).start()
    tasks.put(dict(op='autostatus'))
    with sync_playwright() as pw:
        ctx,tab=display(pw)
        threading.Thread(target=gestures.watch,args=(lambda hwnd:tasks.put(dict(op='trigger',hwnd=hwnd)),lambda:triple,STOP),daemon=True).start()
        try:
            while not tab.is_closed():tab.wait_for_timeout(300)
        except Exception:
            if not tab.is_closed():raise
        finally:
            STOP.set()
            if active and active.poll() is None:active.terminate()
            docs.join()
            if api and api.poll() is None:api.terminate()
            ctx.close()

if __name__=='__main__':
    try:main()
    except Exception as exc:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,str(exc)[:700],'Mercury',16)
