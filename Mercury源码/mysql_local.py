"""Project-local MySQL. Credentials and the server never enter the application bundle."""
from pathlib import Path
import fcntl, os, json, subprocess, time, stat, re
import pymysql
def home():
    return Path(os.environ.get('MERCURY_WORKSPACE',Path(__file__).resolve().parents[1]))/'.mercury-mysql'

def paths():
    base=home()
    if base.is_symlink() or not (base/'server/bin/mysqld').is_file():
        raise ValueError('本机项目没有 MySQL 实例，请从已安装数据库的项目目录运行。 / Local MySQL installation missing.')
    if base.stat().st_uid!=os.getuid() or base.stat().st_mode & 0o077:
        raise ValueError('请检查 MySQL 私有目录权限 / Check private directory permissions')
    return base,base/'run/db.sock'

def start():
    b,sock=paths()
    import socket
    with (b/'run/start.lock').open('a+') as fp:
        fcntl.flock(fp,fcntl.LOCK_EX)
        with socket.socket(socket.AF_UNIX) as s:
            try:s.connect(str(sock));return
            except (FileNotFoundError,ConnectionRefusedError):pass
        cmd=[str(b/'server/bin/mysqld'),'--no-defaults','--daemonize','--skip-networking','--mysqlx=OFF',
             '--secure-file-priv=NULL','--local-infile=OFF','--innodb-buffer-pool-size=128M',
             '--max-connections=25','--skip-log-bin','--character-set-server=utf8mb4','--collation-server=utf8mb4_0900_as_cs',
             '--basedir='+str(b/'server'),'--datadir='+str(b/'data'),'--socket='+str(sock),
             '--pid-file='+str(b/'run/mysql.pid'),'--tmpdir='+str(b/'tmp'),'--log-error='+str(b/'log/mysql.log')]
        with (b/'log/start.log').open('ab') as log:
            done=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=log,stderr=log,timeout=60,start_new_session=True,close_fds=True)
        if done.returncode:raise RuntimeError('启动 MySQL 失败，请查看 .mercury-mysql/log/ / MySQL failed to start.')
def connect(role='app'):
    b,sock=paths()
    access={'viewer':('mercury_viewer','mercury_store'),'app':('mercury_app','mercury_store'),'test':('mercury_test','mercury_fixture'),'admin':('root',None)}
    user,db=access[role]
    file=b/'private'/(role+'.cnf')
    if file.is_symlink() or file.stat().st_mode&0o077 or file.stat().st_uid!=os.getuid():raise ValueError('Check private connection permissions.')
    pw=re.search('^password=([A-Za-z0-9_-]+)$',file.read_text(),re.M)[1]
    start()
    return pymysql.connect(unix_socket=str(sock),user=user,password=pw,database=db,
                charset='utf8mb4',binary_prefix=True,connect_timeout=8,read_timeout=60,write_timeout=60,autocommit=False,local_infile=False)
def status():
    with connect() as db,db.cursor() as c:
        c.execute("SELECT @@version_with_update, DATABASE(), @@skip_networking,@@local_infile,@@character_set_server")
        version,schema,offline,local,charset=c.fetchone()
        if not offline or local or charset!='utf8mb4':raise ValueError('Unexpected MySQL configuration')
        c.execute('SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE()')
        return f'MySQL {version}   ·   {schema}   ·   {charset}   ·   Unix socket   ·   {c.fetchone()[0]} tables'

if __name__=='__main__':
    import sys
    if 'stop' in sys.argv:
        b,s=paths()
        if s.exists():
            with connect('admin') as db,db.cursor() as c:c.execute('SHUTDOWN')
            for _ in range(80):
                if not s.exists():break
                time.sleep(.15)
        print('Stopped' if not s.exists() else 'Stopping')
    else:print(status())
