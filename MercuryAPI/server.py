"""Local, read-only website adapter for approved Mercury batches. No SQL or credentials from callers."""
from pathlib import Path
import sys,json,re,os
from contextlib import contextmanager
HERE=Path(os.environ['MERCURY_RESOURCES'])/'MercuryAPI' if 'MERCURY_RESOURCES' in os.environ else Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'Mercury源码'))
from mysql_local import connect
from import_plan import identifier
import pymysql
from fastapi import FastAPI,HTTPException,Query
from fastapi.responses import FileResponse,JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
config=json.loads((HERE/'config.json').read_text())
if any(not re.fullmatch(r'https?://[a-zA-Z0-9.-]+(:[0-9]+)?',s) for s in config['allowed_origins']):raise ValueError('Use specific trusted origins')
app=FastAPI(title='Mercury · 只读文献接口',version='1.2',redoc_url=None,docs_url=None)
app.add_middleware(CORSMiddleware,allow_origins=config['allowed_origins'],allow_methods=['GET'])
app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost'])
@app.middleware('http')
async def guard(request,call_next):
    origin=request.headers.get('origin')
    if origin and origin not in config['allowed_origins'] and origin not in ('http://127.0.0.1:'+str(config['port']),'http://localhost:'+str(config['port'])):
        return JSONResponse({'detail':'Origin not configured'},status_code=403)
    response=await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Cache-Control']='no-store'
    response.headers['Content-Security-Policy']="default-src 'self'; frame-ancestors 'none'; object-src 'none'"
    return response
@contextmanager
def cursor(demo):
    try:
        with connect('viewer') as db,db.cursor() as c:
            if demo:raise HTTPException(404,'Demo disabled in distributed builds')
            c.execute('START TRANSACTION READ ONLY')
            yield c
    except (ValueError,OSError,pymysql.MySQLError) as err:
        raise HTTPException(503,'Local database unavailable') from err

@app.get('/')
def index():return FileResponse(HERE/'index.html')
@app.get('/reader.js')
def js():return FileResponse(HERE/'reader.js',media_type='application/javascript')
@app.get('/reader.css')
def css():return FileResponse(HERE/'reader.css',media_type='text/css')
@app.get('/api/batches')
def batches(demo:bool=False):
    with cursor(demo) as c:
        c.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='mercury_batches'")
        if not c.fetchone()[0]:return []
        c.execute('SELECT batch_id,source_name,imported_at,receipt,plan FROM mercury_batches ORDER BY imported_at DESC')
        return [dict(batch=b,source=s,created=t,counts=json.loads(r)['counts']) for b,s,t,r,p in c if json.loads(p).get('format',0)>=3]

def schema(c,batch):
    if not re.fullmatch(r'[0-9a-f]{64}',batch):raise HTTPException(404,'Unknown batch')
    c.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='mercury_batches'")
    if not c.fetchone()[0]:raise HTTPException(404,'No imported batches')
    c.execute('SELECT table_prefix,plan FROM mercury_batches WHERE batch_id=%s',(batch,))
    result=c.fetchone()
    if not result:raise HTTPException(404,'Unknown batch')
    prefix,plan=result
    cols={k:identifier(col) for t,k,col,*rest in json.loads(plan)['columns'] if t=='records'}
    if not {'body_json','url','body_text'}<=cols.keys():raise HTTPException(409,'Legacy batch, import using Mercury 1.2')
    return identifier(prefix+'records'),cols,prefix,json.loads(plan)['columns']

@app.get('/api/records')
def records(batch:str,q:str=Query('',max_length=160),offset:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100),demo:bool=False):
    with cursor(demo) as c:
        t,k,prefix,columns=schema(c,batch)
        title=k.get('title',k['url'])
        cond=' WHERE batch_id=%s';args=[batch]
        if q:
            cond+=' AND (LOCATE(%s,'+title+')>0 OR LOCATE(%s,'+k['body_text']+')>0)'
            args+=[q,q]
        c.execute('SELECT COUNT(*) FROM '+t+cond,args)
        total=c.fetchone()[0]
        c.execute('SELECT record_no,'+title+','+k['url']+' FROM '+t+cond+' ORDER BY record_no LIMIT %s OFFSET %s',args+[limit,offset])
        return dict(total=total,items=[dict(id=i,title=title,url=url) for i,title,url in c])

@app.get('/api/records/{record_no}')
def record(batch:str,record_no:int,demo:bool=False):
    with cursor(demo) as c:
        t,k,prefix,columns=schema(c,batch)
        fields={'title':k.get('title',k['url']),'source_url':k['url'],'listing_url':k['listing'],'body':k['body_json'],'text':k['body_text']}
        c.execute('SELECT '+','.join(fields.values())+' FROM '+t+' WHERE batch_id=%s AND record_no=%s',(batch,record_no))
        r=c.fetchone()
        if not r:raise HTTPException(404,'No matching record')
        data=dict(zip(fields,r));data['body']=json.loads(data['body']);data['id']=record_no
        # Keep the public API stable when a user renames a SQL column in Mercury.
        extra = [(name,typ) for table,key,name,typ,_ in columns
                 if table=='records' and key not in ('body_json','body_text','url','listing','title','text','web_blocks')]
        data['fields']={}
        if extra:
            projection=','.join(identifier(name) for name,_ in extra)
            c.execute('SELECT '+projection+' FROM '+t+' WHERE batch_id=%s AND record_no=%s',(batch,record_no))
            for (name,typ),value in zip(extra,c.fetchone()):
                data['fields'][name]=json.loads(value) if typ=='JSON' and value is not None else value
        data['attachments']=[]
        files={key:identifier(name) for table,key,name,*rest in columns if table=='files'}
        if files:
            projection=','.join(files.get(k,'NULL') for k in ('file_url','label','is_body','body_reason'))
            c.execute('SELECT file_no,'+projection+' FROM '+identifier(prefix+'files')+
                      ' WHERE batch_id=%s AND record_no=%s ORDER BY file_no',(batch,record_no))
            included={part.get('file_no') for part in data['body']['sections'] if part['source']=='pdf'}
            data['attachments']=[dict(file_no=i,url=url,label=label,is_body=flag,reason=reason,included=i in included)
                                 for i,url,label,flag,reason in c]
        return data

def serve():
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=config['port'],access_log=False,limit_concurrency=24,loop='asyncio',http='h11',ws='none')


if __name__=='__main__':
    serve()
