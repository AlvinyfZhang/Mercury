import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from browser_reader import Browser,browse
from unittest.mock import patch
from types import SimpleNamespace
from web_rules import public_url
from data_reader import read_data

base='https://unit.example/'
class Mock:
    delay=0
    def __init__(self,mode):
        self.errors=[]
        self.cfg=dict(name='测试',allowed_hosts=['unit.example'],sources=[dict(url=base)],
                  visible=False,mode=mode,wait_ms=130,follow_pages=True,max_steps=20,title_selector='h1',
                  body_selector='body',item_selector='article a[href]',attachment_selector='a[href]')
    def check(self,url):
        assert url.startswith(base)
    def get(self,url):
        return SimpleNamespace(content=self.pages[url].encode(),headers={})

def simulate(source,mode='feed',**opts):
    m=Mock(mode)
    m.cfg.update(opts)
    def guard(_b,route):
        url=route.request.url
        html=source if isinstance(source,str) else source.get(url,'<p>Other</p>')
        route.fulfill(status=200,content_type='text/html; charset=utf-8',body=html)
    with patch.object(Browser,'guard',guard):
        out,s=browse(m,None)
        print(s)
        assert not m.errors,m.errors
        return out

class Tests(unittest.TestCase):
    def test_only_numbers(self):
        content="""<main id="result">第一组材料</main><div><button onclick="show(1)">1</button><button onclick="show(2)">2</button><button onclick="show(3)">3</button><button onclick="show(4)">4</button></div>
        <script>function show(i){document.querySelector('main').textContent='第'+i+'组材料'}</script>"""
        text=simulate(content)[0]['text']
        for s in ('第一组','第2组','第3组','第4组'):self.assertIn(s,text)
    def test_number_links(self):
        pages={}
        for i in range(1,5):
            pages[base+('' if i==1 else str(i))]=f'<main>内容{i}</main><div>'+''.join(
                f'<span>{n}</span>' if n==i else f'<a href="/{n}">{n}</a>' for n in range(1,5))+'</div>'
        text=simulate(pages)[0]['text']
        for n in range(1,5):self.assertIn('内容'+str(n),text)
    def test_list(self):
        pages={base:"""<article><a href="/a">文章 A</a></article>
        <div><button onclick="go(1)">1</button><button onclick="go(2)">2</button><button onclick="go(3)">3</button></div>
        <script>function go(n){document.querySelector('article').innerHTML='<a href="/'+n+'">文章 '+n+'</a>'}</script>"""}
        for n in ['a','2','3']:pages[base+n]=f'<h1>article {n}</h1><p>text {n}</p>'
        rows=simulate(pages,'dynamic-list')
        self.assertEqual([r['title'] for r in rows],['article a','article 2','article 3'])
    def test_scroll_more(self):
        html="""<main style="height:160px;overflow-y:auto" onscroll="if(this.scrollTop>100 && !this.dataset.added){this.dataset.added=1;this.insertAdjacentHTML('beforeend','<p>滚出文字</p>')}">
        <div style="height:400px">初始内容</div></main>
        <button onclick="this.outerHTML='<p>最后内容</p>'">加载更多</button>"""
        text=simulate(html)[0]['text']
        for s in ('初始内容','滚出文字','最后内容'):self.assertIn(s,text)
    def test_window_from_middle(self):
        html="""<main></main><nav id="nums"></nav><script>
        function show(i){
          document.querySelector("main").innerText='page-text-'+i;
          const choices=[...new Set([1,Math.max(i-1,1),i,Math.min(7,i+1)])];
          document.getElementById('nums').innerHTML=choices.map(n=>n===i?'<span aria-current="page">'+n+'</span>':'<button onclick="show('+n+')">'+n+'</button>').join('');
        }show(3)</script>"""
        text=simulate(html)[0]['text']
        for i in range(1,8):self.assertIn('page-text-'+str(i),text)

    def test_body_numbers(self):
        text=simulate("""<main>首屏</main><button>1</button><button onclick="document.querySelector('main').innerText='下屏'">2</button>""")[0]['text']
        self.assertIn('下屏',text)

    def test_links_next(self):
        pages={base:'<p>第一条新闻</p><a href="/next">下一页</a>',base+'next':'<p>第二条新闻</p>'}
        self.assertIn('第二条新闻',simulate(pages)[0]['text'])

    def test_automatic_scroll(self):
        html="""<main style="height:1200px">开始</main><script>let i=0;window.onscroll=()=>{if(i<3 && scrollY+innerHeight>document.body.scrollHeight-30){document.body.insertAdjacentHTML('beforeend','<p style="height:300px">追加内容'+(++i)+'</p>')}}</script>"""
        self.assertIn('追加内容3',simulate(html)[0]['text'])

    def test_static_data_formats(self):
        m=Mock('data')
        m.pages={base:'<urlset><url><loc>'+base+'post</loc></url></urlset>',base+'post':'<html><body><h1>新闻</h1><p>文章</p></body></html>'}
        self.assertIn('文章',read_data(m,None)[0][0]['text'])

    def test_bfs(self):
        pages={base:'<a href="/other">相关资料</a><a href="https://other.example/">外站链接</a>',base+'other':'<p>第二页文字</p>'}
        self.assertEqual(len(simulate(pages,'site')),2)

    def test_frame(self):
        html="""<main>主页面</main><iframe src="/child"></iframe>"""
        text=simulate({base:html,base+'child':'<article>嵌入页面</article>'})[0]['text']
        self.assertIn('嵌入页面',text)

    def test_verification_wait(self):
        # Synthetic interstitial clears itself, without clicks or credentials.
        page="""<main>安全验证</main><script>setTimeout(()=>document.querySelector('main').innerText='已开放的材料',700)</script>"""
        text=simulate(page,visible=True)[0]['text']
        self.assertIn('已开放的材料',text)
        self.assertNotIn('安全验证',text)

    def test_no_live_write(self):
        from tempfile import TemporaryDirectory
        from public_crawler import Archive,run,save_json,ROOT
        from argparse import Namespace
        with TemporaryDirectory(dir=ROOT) as tmp:
            path=Path(tmp)/'site.json'
            cfg=Mock('feed').cfg
            cfg.update(output='result',profile='web',export_txt=True,engine='browser')
            save_json(path,cfg)
            def guard(_b,route):
                route.fulfill(status=200,content_type='text/html; charset=utf-8',body='<main>网页正文</main>')
            with patch.object(Archive,'robots',lambda *a:None),patch.object(Browser,'guard',guard):
                result=run(Namespace(config=path,offline=False,all=True,limit=10,refresh=True,no_ocr=True,refresh_files=False))
            self.assertEqual(result,0)
            out=Path(tmp)/'result'
            self.assertIn('网页正文',(out/'打开目录.html').read_text())
            self.assertEqual(next((out/'网页正文').glob('*.txt')).read_text(),'网页正文')

    def test_identical_spans(self):
        html='''<main>初始文字</main><div id="pg"><span>1</span><span>2</span><span>3</span><span>4</span></div><script>
          document.getElementById("pg").addEventListener("click",e=>document.querySelector("main").innerText="段落"+e.target.innerText);
        </script>'''
        text=simulate(html)[0]['text']
        self.assertIn('段落4',text)
        self.assertIn('初始文字',text)

    def test_data(self):
        m=Mock('data')
        m.pages={base:'{"items":[{"title":"First"}],"next":"/2"}',base+'2':'{"items":[{"title":"Last"}]}'}
        self.assertEqual(len(read_data(m,None)[0]),2)
        m.pages={base:'<rss><channel><item><title>abc</title></item></channel></rss>'}
        self.assertEqual(read_data(m,None)[0][0]['title'],'abc')
    def test_scope(self):
        for u in ('https://www.example.org/?token=x','http://a.example/','https://name:pwd@www.example.org/'):
            with self.assertRaises(ValueError):public_url(u)
if __name__=='__main__':unittest.main(verbosity=2)
