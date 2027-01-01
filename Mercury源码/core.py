"""Mercury embedded runner. One JSON event per line, UTF-8 on stdin/stdout."""
import sys,os,json,traceback,shutil
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8',line_buffering=True)
sys.stderr.reconfigure(encoding='utf-8',line_buffering=True)
sys.stdin.reconfigure(encoding='utf-8')
ROOT=Path(os.environ.get('MERCURY_WORKSPACE',Path.cwd())).resolve()
RES=Path(os.environ.get('MERCURY_RESOURCES',Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parent.parent)) if not getattr(sys,'frozen',False) else None

def event(**kw):print('@Mercury@'+json.dumps(kw,ensure_ascii=False,separators=(',',':')),flush=True)

def run(req):
    op=req['op']
    if op in ('autostatus','configure','profile','dryrun','import','dbstatus','restore'):
        from import_plan import dispatch
        event(**dispatch(req))
        return 0
    if op in ('read','retry','edit','accept'):
        from document import process
        dest=process(req['pdf'],req.get('language','auto'),op,req.get('token'),req.get('change'),lambda p,n:event(page=p,total=n))
        event(folder=str(dest))
        return 0
    if op=='serve':
        from server import serve
        serve()
        return 0
    if op=='check':
        import pypdfium2,reportlab,onnxruntime,playwright.sync_api,defusedxml
        from recognize import LocalLines
        LocalLines()
        from browser_reader import sync_playwright
        with sync_playwright() as pw:
            b=pw.chromium.launch(headless=True,chromium_sandbox=True,executable_path=os.environ.get("MERCURY_BROWSER"))
            p=b.new_page();p.set_content('<h1>Mercury</h1>');assert p.title()=='' and p.inner_text('h1')=='Mercury'
            b.close()
        event(check='PASS')
        return 0
    if op=='analyze':
        import auto_config
        ROOT.mkdir(exist_ok=True,parents=True)
        if not (ROOT/'treaty.json').exists():shutil.copyfile(RES/'treaty.json',ROOT/'treaty.json')
        result=auto_config.analyze(req['url'],req['mode'],req['pdfs'])
        event(analysis=result)
        return 0
    if op=='crawl':
        import public_crawler as pc
        from argparse import Namespace
        p=Path(req['config']).resolve()
        if not p.is_relative_to(ROOT):raise ValueError('Configuration outside project folder')
        dest=(p.parent/json.loads(p.read_text('utf8'))['output']).resolve()
        if not dest.is_relative_to(ROOT):raise ValueError('Output outside project folder')
        os.environ['MERCURY_INSIDE']='1'
        limit=int(req.get('limit',0))
        status=pc.run(Namespace(config=p,all=limit==0,limit=limit or 100,offline=False,no_ocr=False,
                                 refresh=p.name!='treaty.json',refresh_files=False))
        report=json.loads((dest/'采集报告.json').read_text("utf8"))
        event(summary=[report[k] for k in ('详情成功','下载成功','失败数')],stop=report['栏目统计'].get('停止原因',''))
        return status
    raise ValueError('Unknown action')

if __name__=='__main__':
    try:sys.exit(run(json.loads(sys.stdin.readline())))
    except KeyboardInterrupt:sys.exit(130)
    except Exception as e:
        event(error=str(e)[:600] or type(e).__name__)
        sys.exit(1)
