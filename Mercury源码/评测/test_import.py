"""Only generated fictitious records may be written, and only to mercury_fixture."""
from pathlib import Path
import sys, tempfile, unittest, hashlib, json, copy, os
import_plan_dir=Path(__file__).resolve().parents[1];sys.path.insert(0,str(import_plan_dir))
from import_plan import profile,prepare,save_mysql,dispatch,sha
from mysql_local import connect
def write(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False),encoding='utf8')
def sample(d):
    (d/'附件').mkdir()
    f=d/'附件/demo.pdf'
    f.write_bytes(b'%PDF-1.4\nMercury synthetic demo only\n%%EOF')
    meta={'label':'测试','url':'https://example.invalid/file.pdf','path':'附件/demo.pdf','sha256':sha(f),'bytes':f.stat().st_size}
    rs=[dict(title='  示例一 🧪  ',url='https://example.invalid/1',source='测试',page=1,
             listing='https://example.invalid/list',fields={'我国签署时间':'2021.02.03','签署地点':'','外部编号':'007'},text='A\r\n  B',attachments=[meta]),
        dict(title="示例二 O'Brien",url='https://example.invalid/2',source='测试',page=1,
             listing='https://example.invalid/list',fields={'我国签署时间':'','签署地点':'样本城','外部编号':'008'},text='C',attachments=[])]
    write(d/'详情.json',rs)
    write(d/'采集报告.json',{'来源':'Mercury synthetic sample','目录记录':2,'详情成功':2,'失败数':0,'下载成功':1})
    folder=d/'附件/Mercury OCR'/('demo-'+hashlib.sha256(f.name.encode()).hexdigest()[:16])
    folder.mkdir(parents=True)
    for n in ['正文.txt','版面.html','文字排版.pdf','原版可检索.pdf']:(folder/n).write_text('  Hello\n\f\n  world',encoding='utf8')
    o={'source':f.name,'sourceSHA256':sha(f),'language':'eng','accepted':False,'hashes':{p.name:sha(p) for p in folder.iterdir()},
       'pages':[{'page':1,'warnings':[],'method':'test','boxes':[],'fields':[{'date':'2021-02-03','place':'样本城','evidence':'day'}]},
                {'page':2,'warnings':['conflict'],'method':'test','boxes':[],'fields':[{'date':'2021-02-04','place':'测试城','evidence':'other'}]}]}
    write(folder/'质检.json',o)
    return rs,folder
class ImportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=import_plan_dir.parents[0]/'.mercury')
        self.d=Path(self.temp.name)
        self.rows,self.folder=sample(self.d)
        self.req=profile(self.d)
        self.req.update(op='dryrun',fieldsConfirmed=True,rulesConfirmed=True)
    def tearDown(self):self.temp.cleanup()
    def test_approval(self):
        for key in ('fieldsConfirmed','rulesConfirmed'):
            with self.assertRaises(ValueError):dispatch({**self.req,key:False})
        with self.assertRaises(ValueError):dispatch({**self.req,'op':'import','authorize':False})
        with self.assertRaises(ValueError):dispatch({**self.req,'op':'import','authorize':True,'batch':'old'})
    def test_ocr_gate(self):
        (self.folder/'质检.json').unlink()
        with self.assertRaises(ValueError):profile(self.d)
    def test_incomplete(self):
        write(self.d/'采集报告.json',{'失败数':1})
        with self.assertRaises(ValueError):profile(self.d)
    def test_stale(self):
        self.rows[0]['title']='changed';write(self.d/'详情.json',self.rows)
        with self.assertRaises(ValueError):dispatch(self.req)
    def test_names(self):
        self.req['fields'][0]['sql']='two words'
        with self.assertRaises(ValueError):dispatch(self.req)
    def test_flags(self):
        self.req['rules'][-1]['enabled']=True
        summary=dispatch(self.req)['planResult']
        self.assertEqual(summary['counts'],{'records':2,'files':1,'pages':0,'evidence':0})
        self.assertEqual(summary['held'],1)
        self.req['rules'][-1]['enabled']=False
        self.assertEqual(dispatch(self.req)['planResult']['counts']['evidence'],2)
    def test_mysql_local(self):
        self.req['fields'][0]['sql']='document_title'
        prep=prepare(self.d,self.req)
        s,plan,cols,rows,assets=prep
        self.assertEqual(s['source'],'Mercury synthetic sample')
        self.assertIn('007',rows['records'][0])
        self.assertIn('2021-02-03',rows['records'][0])
        self.assertIn('  Hello',rows['pages'][0])
        self.assertIn('  world',rows['pages'][1])
        receipt=save_mysql(prep,'test')
        self.assertTrue(save_mysql(prep,'test')['duplicate'])
        self.assertEqual(receipt['db'],'mercury_fixture')
        prefix=receipt['prefix']
        with connect('test') as db,db.cursor() as cur:
            cur.execute(f'SELECT document_title,china_signed_on,signed_at FROM {prefix}records WHERE record_no=1 AND batch_id=%s',(receipt['batch'],))
            a,b,c=cur.fetchone()
            self.assertEqual((a,str(b),c),('示例一 🧪','2021-02-03',None))
            cur.execute(f'SELECT count(*) FROM {prefix}records JOIN {prefix}files USING(batch_id,record_no) JOIN {prefix}pages USING(batch_id,record_no,file_no) JOIN {prefix}evidence USING(batch_id,record_no,file_no,page_no) WHERE batch_id=%s',(receipt['batch'],))
            self.assertEqual(cur.fetchone()[0],2)
        self.req['rules'][-1]['enabled']=True
        prep2=prepare(self.d,self.req)
        with self.assertRaises(RuntimeError):save_mysql(prep2,'test',True)
        with connect('test') as db,db.cursor() as c:
            for t in ['mercury_batches',prefix+'records']:
                c.execute('SELECT count(*) FROM '+t+' WHERE batch_id=%s',(prep2[0]['batch'],))
                self.assertEqual(c.fetchone()[0],0)
        from import_plan import restore
        target=restore(receipt['batch'],self.d,'test')
        for f in assets:
            self.assertEqual((target/'1-1'/f[1].name).read_bytes(),f[1].read_bytes())
        print('TEST ONLY:',receipt)
if __name__=='__main__':unittest.main(verbosity=2)
