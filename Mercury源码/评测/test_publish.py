from test_import import sample
import sys,json,tempfile,uuid,copy,os
from pathlib import Path
from import_plan import profile,prepare,dispatch,save_mysql,sha
from web_rules import html_blocks
from bs4 import BeautifulSoup
from publication import classify
from structure import text
root=Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory(dir=root/'.mercury') as tmp:
 d=Path(tmp);rows,f=sample(d)
 source='<article><h1>示例：资料发布</h1><p>第一行<br>第二行</p><table><tr><th>名称</th><th>内容</th></tr><tr><td rowspan="2">合并项</td><td>甲</td></tr><tr><td>乙</td></tr></table></article>'
 bl=html_blocks(BeautifulSoup(source,'lxml').article)
 rows[0]['web_blocks']=bl[:2]
 rows[0]['title']='  演示文献  '
 rows[0]['attachments'][0]['label']='中文本'
 rows[1]['title']='无附件示例'
 (d/'详情.json').write_text(json.dumps(rows))
 q=json.loads((f/'质检.json').read_text())
 q['pages'][0]['blocks']=bl[2:]
 q['pages'][1]['blocks']=[dict(type='paragraph',lines=['文档附加内容'])]
 (f/'质检.json').write_text(json.dumps(q))
 req=profile(d); assert req['decisions'][0]['enabled']
 assert not classify(rows[0],{'label':'填报说明'},'something')[0]
 req.update(op='dryrun',fieldsConfirmed=True,rulesConfirmed=True)
 req['fields']=[a for a in req['fields'] if a['sql']!='section_name']
 req['fields'].append(dict(id='records/extra_'+str(uuid.uuid4()),table='records',sql='tag',type='TEXT',description='测试默认值',enabled=True,constant='demo',derive=''))
 req['rules'].append(dict(id='custom',op='replace',enabled=True,target='records/title',find='演示',value='示例'))
 def get(prep,t,k):
    return prep[3][t][0][len(prep[3][t][0])-len(prep[2][t])+[v[0] for v in prep[2][t]].index(k)]
 pre=prepare(d,req)
 assert get(pre,'records','title')=='示例文献' and 'demo' in pre[3]['records'][0]
 assert '合并项' in get(pre,'records','body_text')
 assert json.loads(get(pre,'records','body_json'))['sections'][1]['pages'][0]['blocks'][0]['cells'][2]['rowspan']==2
 no=copy.deepcopy(req);no['decisions'][0]['enabled']=False
 nex=prepare(d,no)
 assert get(nex,'files','is_body')==0 and '合并项' not in get(nex,'records','body_text')
 no['rules'][-2]['enabled']=True;no['decisions'][0]['enabled']=True
 assert '合并项' not in get(prepare(d,no),'records','body_text')
 assert get(pre,'files','is_body')==1
 if '--fixture' in sys.argv:
    receipt=save_mysql(pre,'test')
    print(receipt['db'],receipt['batch'])
 print('OK: CRUD, merge 1/0, held, rowspan, web breaks')
