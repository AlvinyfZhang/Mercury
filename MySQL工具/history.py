"""Retrieve a previously approved batch without touching the source or changing MySQL records."""
import sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'Mercury源码'))
from mysql_local import connect
from import_plan import restore

def main():
    with connect() as db, db.cursor() as c:
        c.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='mercury_batches'")
        if not c.fetchone()[0]:
            print("正式库中尚无入库批次。")
            return
        c.execute("SELECT batch_id, imported_at, source_name, table_prefix FROM mercury_batches ORDER BY imported_at DESC")
        rows=c.fetchall()
    if not rows:
        print('正式库中尚无已提交批次。')
        return
    for i,(batch,when,source,prefix) in enumerate(rows,1):
        print(i,when,source,prefix,batch)
    raw=input('要还原哪一批？输入对应序号，直接回车退出 > ').strip()
    if not raw:return
    if not raw.isdecimal() or not 1<=int(raw)<=len(rows):
        print('无效序号，未还原。');return
    print('还原并验证完成。文件夹为',restore(rows[int(raw)-1][0],root))
if __name__=='__main__':main()
