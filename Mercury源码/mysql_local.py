"""Use a local socket or a local MySQL TCP connection, never provision a server."""
from pathlib import Path
import os,json,stat,re,tempfile
import pymysql,credentials,contextlib

def home():
    return Path(os.environ.get('MERCURY_WORKSPACE',Path(__file__).resolve().parents[1]))/'.mercury-mysql'

def config_file():
    if os.name=='nt':
        return Path(os.environ['LOCALAPPDATA'])/'Mercury'/'connection.json'
    return Path.home()/'Library'/'Application Support'/'Mercury'/'connection.json'

def configure(options):
    user=options['user'].strip()
    database=options['database'].strip()
    if not user or not re.fullmatch(r'[A-Za-z0-9_]{1,64}',database):
        raise ValueError('请输入用户和已有数据库名 / Enter the user and existing database.')
    transport=options.get('socket','').strip()
    if transport and (os.name=='nt' or not Path(transport).is_absolute()):
        raise ValueError('Use an absolute macOS socket path or leave it empty.')
    cfg=dict(user=user,password=options['password'],database=database,port=int(options.get('port') or 3306),socket=transport)
    if not 1<=cfg['port']<=65535:raise ValueError('Invalid port')
    with client(cfg) as db,db.cursor() as cur:
        cur.execute('SELECT DATABASE(), VERSION()')
        name,version=cur.fetchone()
    path=config_file()
    path.parent.mkdir(mode=0o700,exist_ok=True,parents=True)
    previous=None
    if path.is_file() and not path.is_symlink():
        with contextlib.suppress(ValueError,OSError):
            previous=json.loads(path.read_text('utf8')).get('secret')
    cfg['secret']=credentials.store(cfg.pop('password'))
    tmp=None
    try:
        fd,tmp=tempfile.mkstemp(dir=path.parent)
        with os.fdopen(fd,'w',encoding='utf8') as f:json.dump(cfg,f)
        os.replace(tmp,path)
    except Exception:
        credentials.discard(cfg['secret'])
        raise
    finally:
        if tmp:Path(tmp).unlink(missing_ok=True)
    with contextlib.suppress(OSError,ValueError):credentials.discard(previous)
    return f'MySQL {version} · {name} · OK'

def options(role='app'):
    if role not in ('app','viewer','test'):raise ValueError('Unsupported account')
    path=config_file()
    # Legacy project installations use a dedicated read-only profile for the web API.
    local=home()/'private'/(role+'.cnf')
    if role!='test' and path.is_file():
        if os.name!='nt' and (path.stat().st_uid!=os.getuid() or path.stat().st_mode & 0o077):
            raise ValueError('Connection settings must be private')
        if path.is_symlink():raise ValueError('Invalid configuration file')
        cfg=json.loads(path.read_text('utf8'))
        if not cfg.get('secret'):raise ValueError('请重新配置 MySQL / Reconfigure MySQL')
        cfg['password']=credentials.retrieve(cfg.pop('secret'))
        return cfg
    if local.is_file() and os.name!='nt' and not local.is_symlink() and local.stat().st_uid==os.getuid() and not local.stat().st_mode&0o077:
        fields=dict(re.findall(r'^(user|password|database|socket)=(.+)$',local.read_text(),re.M))
        fields['socket']=str(home()/'run/db.sock')
        return fields
    raise ValueError('先配置本机 MySQL 连接 / Configure local MySQL first.')

def client(cfg):
    kwargs=dict(host='127.0.0.1',port=int(cfg.get('port',3306)))
    if cfg.get('socket'):kwargs={'unix_socket':cfg['socket']}
    else:
        # Local-only connection with TLS, also allowing default MySQL self-signed certificates.
        import ssl
        tls=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        tls.check_hostname=False
        tls.verify_mode=ssl.CERT_NONE
        kwargs['ssl']=tls
    db=pymysql.connect(user=cfg['user'],password=cfg['password'],database=cfg['database'],
         charset='utf8mb4',binary_prefix=True,connect_timeout=8,read_timeout=90,write_timeout=90,
         autocommit=False,local_infile=False,**kwargs)
    if not cfg.get('socket') and not isinstance(db._sock,ssl.SSLSocket):
        db.close()
        raise ValueError('MySQL TLS is required for local TCP')
    return db

def connect(role='app'):
    return client(options(role))

def autostatus():
    if not config_file().is_file() and not (home()/'private/app.cnf').is_file():return ''
    return status()

def status():
    with connect() as db,db.cursor() as cur:
        cur.execute('SELECT VERSION(),DATABASE(),@@character_set_connection')
        version,name,charset=cur.fetchone()
        return f'MySQL {version} · {name} · {charset}'
