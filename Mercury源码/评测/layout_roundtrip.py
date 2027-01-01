"""Real OCR and file restoration against generated PDFs. No production records."""
import sys, os, json, subprocess, tempfile, hashlib
from pathlib import Path
import pypdfium2 as pdf
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'Mercury源码'))
from import_plan import profile,prepare,save_mysql,restore,sha,ARTIFACTS
cache=root/'.mercury';cache.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=cache) as folder:
    d=Path(folder)
    (d/'附件').mkdir()
    f=d/'附件/测试_中文本_样例.pdf'
    pdfmetrics.registerFont(TTFont('TestCN',str(root/'Mercury源码/Models/noto.ttf')))
    obj=Canvas(str(f),pagesize=(595,842))
    for i in range(2):
        obj.setFont('TestCN',16)
        for x,y,t in [(208,98,'格式回读测试'),(150,185,'第 一 条  模拟数据使用规则'),(126,240,'    本页只用于测试自动入库、排版与换行。'),(90,490,'甲方代表'),(350,490,'乙方代表'),(236,700,f'— {i+1} —')]:
            obj.drawString(x,842-y,t)
        obj.showPage()
    obj.save()
    subprocess.run([os.environ.get('MERCURY_TEST_APP',root/'Mercury.app/Contents/MacOS/Mercury'),'--batch',f],check=True,stdout=subprocess.DEVNULL)
    r=[dict(title='格式复核样本',source='模拟',url='https://example.invalid/page?a=1&b=2',listing='https://example.invalid/list',text='示例',page=1,fields={'日期':'2024.02.29'},attachments=[dict(label='测试',url='https://example.invalid/original.pdf',path=str(f.relative_to(d)),sha256=sha(f),bytes=f.stat().st_size)])]
    (d/'详情.json').write_text(json.dumps(r,ensure_ascii=False))
    (d/'采集报告.json').write_text(json.dumps(dict(来源='Mercury layout test',目录记录=1,详情成功=1,下载成功=1,失败数=0)))
    q=profile(d)
    prep=prepare(d,q)
    assert prep[0]['assetCount']==4
    receipt=save_mysql(prep,'test')
    restored=restore(receipt['batch'],d,'test')
    for ids,src,h in prep[4]:
        file=restored/'1-1'/src.name
        assert sha(file)==h==sha(src)
        if file.suffix=='.pdf':
            a=pdf.PdfDocument(file)
            assert len(a)==2
            for page in a:
                assert page.get_textpage().get_text_bounded().strip()
                page.render()
        print('OK',file.name,file.stat().st_size)
    from mysql_local import connect
    with connect('test') as db,db.cursor() as c:
        p=receipt['prefix']
        c.execute(f'SELECT source_url,listing_url,file_url,page_no,JSON_LENGTH(line_boxes) FROM {p}records JOIN {p}files USING(batch_id,record_no) JOIN {p}pages USING(batch_id,record_no,file_no) WHERE batch_id=%s ORDER BY page_no',(receipt['batch'],))
        rows=c.fetchall()
        assert len(rows)==2 and all(a==r[0]['url'] and b==r[0]['listing'] and u==r[0]['attachments'][0]['url'] and n>=4 for a,b,u,_,n in rows)
        print('SQL joins and URLs verified',rows)
