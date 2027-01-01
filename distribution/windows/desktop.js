'use strict'
const $=id=>document.getElementById(id)
let en=false,config=null,page=null,profile=null,section='fields',batch=null
const docs=new Map()
const t=(zh,english)=>en?english:zh
const go=(op,more={})=>{if(op!=='poll')$('error').textContent='';return window.mercury({...more,op})}
const click=(id,f)=>$(id).onclick=f
function node(tag,text='',cls=''){const n=document.createElement(tag);n.textContent=text;n.className=cls;return n}
function select(el,items,value){
 el.replaceChildren(...items.map(x=>new Option(x[1],x[0])))
 if(items.some(x=>x[0]===value))el.value=value
}
function tab(id){
 for(const [key,name] of Object.entries({web:'capture',pdf:'documents',sql:'database'})){
   $(name).hidden=key!==id;$(key).classList.toggle('selected',id===key)
 }
}
function confirmAction(question,f){
 $('question').textContent=question
 const d=$('confirm');d.returnValue='no'
 d.onclose=()=>{if(d.returnValue==='yes')f()};d.showModal()
}
for(const id of ['web','pdf','sql'])click(id,()=>tab(id))
function translate(){
 for(const el of document.querySelectorAll('[data-en]')){
   el.dataset.zh??=el.textContent;el.textContent=t(el.dataset.zh,el.dataset.en)
 }
 $('lang').textContent=t('English','简体中文')
 select($('mode'),['auto','dynamic-list','feed','site','single','whole','list','data'].map((key,i)=>[key,t(['自动判断与翻页','动态列表与详情','滚动正文','同站两层','单页正文','整页','静态列表','JSON / CSV / RSS'][i],key)]),$('mode').value)
 select($('language'),'auto chi_sim eng chi_tra fra spa rus ara por dan nld nor ell fas aze bos hrv isl kir mkd mon srp srp_latn tgk jpn kor deu ita'.split(' ').map((id,i)=>[id,t('自动 简中 英语 繁中 法语 西班牙语 俄语 阿拉伯语 葡萄牙语 丹麦语 荷兰语 挪威语 希腊语 波斯语 阿塞拜疆语 波黑语 克罗地亚语 冰岛语 吉尔吉斯语 马其顿语 蒙古语 塞尔维亚语 塞尔维亚语拉丁 塔吉克语 日语 韩语 德语 意大利语'.split(' ')[i],id)]),$('language').value)
 if(profile)render(section)
}
click('lang',()=>{en=!en;translate()})
$('gesture').onchange=()=>go('gesture',{enabled:$('gesture').checked})
function reset(){config=null;$('crawl').disabled=true;$('advice').textContent=''}
for(const key of ['url','mode','pdfs'])$(key).oninput=reset
click('analyze',()=>{reset();go('analyze',{url:$('url').value.trim(),mode:$('mode').value,pdfs:$('pdfs').checked})})
click('crawl',()=>{
 if(!config)return
 const limit=Number($('limit').value)
 if(!Number.isSafeInteger(limit)||limit<0)return
 go('crawl',{config:config.config,limit,ocr:$('ocr').checked,pdfs:$('pdfs').checked,english:en})
})
click('stop',()=>go('stop'));click('output',()=>go('results'))
click('pick',()=>go('pick',{language:$('language').value}))
click('folder',()=>{if($('doc').value)go('results',{id:$('doc').value})})
function review(index=0){
 const id=$('doc').value
 if(!id||index<0||index>=docs.get(id).total)return
 go('review',{id,index})
}
$('doc').onchange=()=>review()
click('prev',()=>review(page.index-1));click('next',()=>review(page.index+1))
click('issue',()=>{const w=docs.get(page.id).warnings;if(w.length)review((w.find(i=>i>page.index+1)||w[0])-1)})
function edit(op){
 const req={pdf:page.id,token:page.token,language:$('language').value}
 if(op==='edit')req.change={page:page.index+1,lines:page.page.boxes.map((b,index)=>({...b,index,t:$('lines').children[index].value}))}
 if(op==='retry')confirmAction(t('删除这份 PDF 的本次识读结果并重试？原件会保留。','Delete these OCR results and retry? The original is retained.'),()=>go(op,{...req,confirmed:true}))
 else go(op,req)
}
click('retry',()=>edit('retry'));click('accept',()=>edit('accept'));click('save',()=>edit('edit'))
click('connect',()=>{$('credentials').hidden=!$('credentials').hidden})
click('configure',()=>{
 invalidate()
 go('configure',{database:$('dbname').value,user:$('account').value,password:$('pass').value,port:$('port').value})
 $('pass').value=''
})
click('test',()=>go('dbstatus'));click('service',()=>go('api'))
click('directory',()=>go('directory',{english:en}))
function state(){
 $('fieldOK').classList.toggle('selected',!!profile?.fieldsConfirmed)
 $('ruleOK').classList.toggle('selected',!!profile?.rulesConfirmed)
 $('preview').disabled=!(profile?.rulesConfirmed&&profile.fieldsConfirmed)
 $('commit').disabled=!batch||$('preview').disabled
}
function invalidate(){
 if(profile)profile.fieldsConfirmed=profile.rulesConfirmed=false
 batch=null;$('result').textContent='';$('restore').hidden=true;state()
}
click('fieldOK',()=>{profile.fieldsConfirmed=true;state();render('rules')})
click('ruleOK',()=>{profile.rulesConfirmed=true;state()})
click('preview',()=>{batch=null;state();go('dryrun',profile)})
click('commit',()=>{const key=batch;confirmAction(t('确认向已配置的本机数据库写入这批数据？','Import this preview into the configured local database?'),()=>{
 if(key&&key===batch)go('import',{...profile,batch:key,authorize:true})
})})
function input(row,x,key,options,placeholder=''){
 const e=node(options?'select':'input')
 if(options)select(e,options,x[key]||'')
 else if(key==='enabled'){e.type='checkbox';e.checked=x[key]}
 else{e.value=x[key]??'';e.placeholder=placeholder;e.title=placeholder;e.className='grow'}
 e.disabled=!!x.locked&&['enabled','type'].includes(key)
 e.oninput=()=>{x[key]=key==='enabled'?e.checked:e.value;invalidate()}
 row.append(e)
}
function render(key){
 section=key
 for(const k of ['fields','decisions','rules'])$(k).classList.toggle('selected',key===k)
 $('add').hidden=key==='decisions';$('rows').replaceChildren()
 for(const x of profile[key]){
  const box=node('div','','entry'),row=node('div','','row');box.append(row)
  input(row,x,'enabled')
  if(key==='fields'){
   row.append(node('b',x.table+'  ·  '+(x.origin||t('自定义','Custom'))))
   input(row,x,'sql',null,t('列名','Column'))
   input(row,x,'type',['TEXT','LONGTEXT','VARCHAR(255)','BIGINT','BOOLEAN','DATE','DECIMAL(38,10)','JSON'].map(k=>[k,k]))
   input(row,x,'description',null,t('含义','Meaning'))
   if(x.id.includes('/extra_')){
    input(row,x,'derive',[['',t('使用常量','Constant')],...profile.fields.filter(f=>!f.id.includes('/extra_')&&f.table===x.table).map(f=>[f.id,f.sql])])
    input(row,x,'constant',null,t('常量','Constant'))
   }else box.append(node('small',t('缺少 ','Missing ')+x.missing+' / '+x.total+'   ·   '+x.example))
  }else if(key==='decisions'){
   row.append(node('b',x.title+' · '+x.label));box.append(node('small',x.reason))
  }else{
   row.append(node('b',x.label||t('自定义规则','Custom rule')))
   const custom=['replace','fill','upper','lower','prefix','suffix']
   input(row,x,'target',[['',t('适用的所有列','All eligible fields')],...profile.fields.filter(f=>!f.locked&&f.enabled).map(f=>[f.id,f.table+'.'+f.sql])])
   if(x.op&&custom.includes(x.op)){
    input(row,x,'op',custom.map((k,i)=>[k,t(['替换','填空','大写','小写','加前缀','加后缀'][i],k)]))
    input(row,x,'find',null,t('查找文字','Find'));input(row,x,'value',null,t('值','Value'))
    box.append(node('small',t('须选择目标列。替换使用查找文字和值，填空或加前后缀只填值。','Select a field. Replace needs both inputs. Fill, prefix and suffix use only Value.')))
   }else box.append(node('small',x.description+'  ·  '+t('初步估计影响 ','Estimated edits ')+x.hits+'  '+x.example))
  }
  if(!x.locked&&key!=='decisions'){
   const del=node('button',t('删除','Delete'));del.onclick=()=>{profile[key]=profile[key].filter(i=>i!==x);invalidate();render(key)};row.append(del)
  }
  $('rows').append(box)
 }
}
for(const key of ['fields','decisions','rules'])click(key,()=>render(key))
click('add',()=>{
 const id=crypto.randomUUID()
 if(section==='fields'){
   const box=node('div','','row')
   const s=node('select');select(s,Object.keys(profile.counts).map(n=>[n,n]))
   const add=node('button',t('添加到所选表','Add to table'))
   add.onclick=()=>{profile.fields.unshift({id:s.value+'/extra_'+id,enabled:true,table:s.value,type:'TEXT',sql:'',description:''});invalidate();render(section)}
   box.append(s,add);$('rows').prepend(box)
 }else{profile.rules.unshift({id,op:'replace',enabled:true});invalidate();render(section)}
 $('rows').scrollTop=0
})
function update(e){
 if(e.error)$('error').textContent=e.error
 if(e.status)$('status').textContent=e.status
 if(e.dbstatus){$('dbstatus').textContent=e.dbstatus;$('credentials').hidden=true}
 if('api' in e)$('endpoint').textContent=e.api?'http://127.0.0.1:8765/':''
 if('busy' in e){$('status').textContent=e.busy?t('处理中…','Working…'):t('就绪','Ready');$('analyze').disabled=e.busy;$('crawl').disabled=e.busy||!config}
 if(e.capture){tab('web');reset();$('url').value='';$('mode').value='auto';$('pdfs').checked=true}
 if(e.url)$('url').value=e.url
 if(e.analysis){
   config=e.analysis;const a=config.plan
   $('advice').textContent=[config.title,a.target,a.choice,a.why,a.how,...a.alternatives,...config.warnings,...config.samples,config.output].join('\n\n')
   $('crawl').disabled=false
 }
 if(e.summary)$('advice').textContent+='\n'+t('详情 / 下载 / 失败   ','Pages / Files / Errors   ')+e.summary.join(' / ')
 if(e.doc){
   const d=e.doc;docs.set(d.id,d)
   select($('doc'),[...docs].map(([id,z])=>[id,(z.accepted?'✓ ':z.warnings.length?'⚠ '+z.warnings.length+'  ':'')+z.name]),d.id)
   if(d.warnings.length)tab('pdf')
   review((d.warnings[0]||1)-1)
 }
 if(e.review&&e.review.id===$('doc').value){
   page=e.review;$('reader').hidden=false
   $('number').textContent=(page.index+1)+' / '+docs.get(page.id).total
   $('warnings').textContent=page.page.warnings.join(' · ')
   $('original').src='data:image/png;base64,'+page.image
   $('lines').replaceChildren(...page.page.boxes.map(b=>{const n=node('input');n.value=b.t;n.title=b.alternative||b.t;return n}))
 }
 if(e.proposal){
   profile=e.proposal;invalidate();tab('sql');$('plan').hidden=false
   $('source').textContent=profile.source+' · '+Object.entries(profile.counts).map(v=>v.join(' ')).join('   →   ')+t(' · 待复核 ',' · Review ')+profile.pending
   render('fields')
 }
 if(e.planResult){
   const p=e.planResult,done='duplicate' in p
   $('result').textContent=(done?t('已处理','Processed'):t('仅预览 · 尚未写入','Preview only'))+'   '+p.prefix+'   '+JSON.stringify(p.counts)+'\n'+p.example.join('\n')
   batch=done?null:p.batch
   if(done){$('restore').hidden=false;click('restore',()=>go('restore',{batch:p.batch}));profile.fieldsConfirmed=profile.rulesConfirmed=false}
   state()
 }
}
async function poll(){try{for(const event of await go('poll'))update(event)}finally{setTimeout(poll,320)}}
tab('web');translate();poll()
