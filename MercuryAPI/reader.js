const $=id=>document.getElementById(id);
function add(parent,tag,value){
 const node=document.createElement(tag);
 if(value!=null)node.textContent=value;
 parent.append(node);return node;
}
function link(parent,name,url){
 if(!url||!/^https:\/\//i.test(url))return;
 const node=add(parent,'a',name);node.href=url;node.target='_blank';node.rel='noopener noreferrer';
}
export function renderBody(parent,body){
 for(const part of body.sections){
   const sec=add(parent,'section');link(sec,part.source==='pdf'?(part.label||'PDF'):'网页原文',part.url);
   for(const p of part.pages){
     add(sec,'small','第 '+p.page+' 页'+(p.pending?' · 待复核':''));
     for(const b of p.blocks){
       if(b.type==='table'){
         const tbl=add(sec,'table'),rows=Array.from({length:b.rows},()=>add(tbl,'tr'));
         for(const c of b.cells){
           const cell=add(rows[c.row],c.header?'th':'td',c.lines.join('\n'));
           cell.rowSpan=c.rowspan;cell.colSpan=c.colspan;
         }
       }else if(b.type==='columns'){
         const cols=add(sec,'div');cols.className='columns';
         for(const t of b.columns)add(cols,'span',t);
       }else{
         const para=add(sec,b.type==='heading'?'h2':'p',b.lines.join('\n'));
         if(b.indent)para.className='indent';
       }
     }
   }
 }
}
let offset=0;
async function get(path,params){
 const res=await fetch('/api/'+path+'?'+new URLSearchParams({demo:$('db').value,...params}));
 if(!res.ok)throw Error('无法读取，请确认批次和数据库连接。');
 return res.json();
}
async function show(id){
 const doc=await get('records/'+id,{batch:$('batch').value});
 const article=$('article');article.replaceChildren();add(article,'h1',doc.title);
 link(article,'来源网页',doc.source_url);link(article,'原始列表',doc.listing_url);
 renderBody(article,doc.body);
}
async function list(){
 $('list').replaceChildren();$('article').replaceChildren();
 $('prev').disabled=$('next').disabled=true;
 if(!$('batch').value){$('status').textContent='尚无已确认的新版批次。';add($('article'),'h1','暂无已发布内容');add($('article'),'p','可选择测试库查看模拟数据，或在 Mercury 中确认入库。');return}
 const r=await get('records',{batch:$('batch').value,q:$('search').value,offset});
 $('status').textContent='共 '+r.total+' 条 · 第 '+(1+offset/20)+' 页';
 $('prev').disabled=!offset;$('next').disabled=offset+20>=r.total;
 for(const item of r.items)add($('list'),'button',item.title).onclick=()=>run(show(item.id));
 if(r.items.length)await show(r.items[0].id);
}
async function reload(){
 offset=0;$('batch').replaceChildren();$('search').value='';
 for(const b of await get('batches',{}))add($('batch'),'option',b.source+' · '+b.batch.slice(0,8)).value=b.batch;
 const wanted=new URLSearchParams(location.search).get('batch');if(wanted&&Array.from($('batch').options).some(o=>o.value.startsWith(wanted)))$('batch').value=Array.from($('batch').options).find(o=>o.value.startsWith(wanted)).value;
 await list();
}
function run(p){p.catch(e=>{$('status').textContent=e.message})}
if($('article') && $('db')){
 $('db').value=new URLSearchParams(location.search).get('demo')==='1'?'1':'0';
 $('db').onchange=()=>run(reload());$('batch').onchange=()=>{offset=0;run(list())};
 document.querySelector('form').onsubmit=e=>{e.preventDefault();offset=0;run(list())};
 $('prev').onclick=()=>{offset-=20;run(list())};$('next').onclick=()=>{offset+=20;run(list())};run(reload());
}
