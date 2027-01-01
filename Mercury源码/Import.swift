import SwiftUI
import AppKit
import UniformTypeIdentifiers

struct SuggestedColumn:Codable,Identifiable {
    let id,table,origin,source,example:String
    let missing,distinct,total:Int
    let locked:Bool
    var sql,type,description:String
    var enabled:Bool
    var derive:String?=nil
    var constant:String?=nil
}
struct SuggestedRule:Codable,Identifiable{
    let id:String
    var label,description,example:String
    var hits:Int
    var enabled:Bool
    var op:String?=nil
    var target:String?=nil
    var find:String?=nil
    var value:String?=nil
}
struct BodyChoice:Codable,Identifiable {
    let id,title,label,reason:String
    var enabled:Bool
}
struct Proposal:Codable{
    let version,root,source:String
    let pending,conflicts,duplicates,assetCount,assetBytes:Int
    let counts:[String:Int]
    var fields:[SuggestedColumn]
    var rules:[SuggestedRule]
    var decisions:[BodyChoice]
}
struct PlanResult:Decodable{
    let batch,prefix,source:String
    let held,assetCount,assetBytes:Int
    let counts,changed:[String:Int]
    let example:[String]
    let duplicate:Bool?
    let db,version:String?
}
let dataTypes=["VARCHAR(255)","TEXT","LONGTEXT","DATE","BIGINT","DECIMAL(38,10)","JSON","BOOLEAN"]
let tableOrder=["records","files","pages","evidence"]
let keyOrder=["record_no","file_no","page_no","evidence_no"]

extension Model {
    func tableName(_ name:String)->String{
        switch name {
        case "records": return l("网页记录","Records")
        case "files":return l("附件","Files")
        case "pages":return l("OCR 页面","OCR pages")
        default:return l("日期地点候选","Field evidence")
        }
    }
    var canPlan:Bool { !loading && !edit && busyCount==0 && !storeWorking }
    func forgetPlan(){
        fieldOK=false;ruleOK=false;storePreview=nil;storeReceipt=nil
        storeProposal=nil;storeMessage="";storePane=0;storeSearch=""
    }
    func queueProposal(_ output:URL) {
        if !pendingFolders.contains(output){pendingFolders.append(output)}
        checkProposal()
    }
    func checkProposal(){
        guard canPlan,!pendingFolders.isEmpty else{return}
        let folder=pendingFolders.removeFirst()
        let failed=jobs.contains{job in job.failure != nil && job.pdf.deletingLastPathComponent().deletingLastPathComponent().standardizedFileURL.path==folder.standardizedFileURL.path}
        if failed{notice=l("本批有失败的 PDF，请先修复识读任务。","Fix failed OCR jobs before analysis.");return}
        analyzeData(folder,automatic:true)
    }
    func pickData(){
        let p=NSOpenPanel()
        p.canChooseDirectories=true;p.canChooseFiles=false;p.allowsMultipleSelection=false
        p.message=l("选择包含详情.json 和采集报告.json 的已完成采集目录。","Choose the completed collection containing 详情.json and 采集报告.json.")
        if p.runModal() == .OK,let path=p.url{analyzeData(path)}
    }
    func analyzeData(_ folder:URL,automatic:Bool=false){
        guard canPlan else{return}
        forgetPlan()
        storeWorking=true
        let language=english
        let token=UUID();storeTask=token
        storeMessage=l("核对网页、附件、OCR 页码和文件指纹…","Checking records, PDFs, page order and file hashes…")
        DispatchQueue.global(qos:.userInitiated).async{
            do{
                let e=try core(["op":"profile","root":folder.path,"english":language])
                guard let p=e.proposal else{throw Issue(msg:"No proposal returned")}
                DispatchQueue.main.async{
                    guard token==self.storeTask else{return}
                    self.storeWorking=false
                    if self.busyCount>0 || self.edit || self.loading{
                        self.queueProposal(folder);return
                    }
                    self.storeProposal=self.restoreDraft(p)
                    self.storeMessage=self.l("已生成建议。请分别确认字段和清洗规则。尚未写入。","Review both selections. No database changes yet.")
                    self.tab=2
                    if automatic{self.show();NSApp.requestUserAttention(.informationalRequest)}
                }
            }catch{
                DispatchQueue.main.async{
                    if self.storeTask==token{
                        self.storeWorking=false;self.storeMessage=error.localizedDescription
                        self.notice=error.localizedDescription
                    }
                }
            }
        }
    }
    func runStore(_ request:[String:Any],label:String){
        guard canPlan else{return}
        storeWorking=true;storeMessage=label
        let key=UUID();storeTask=key
        DispatchQueue.global(qos:.userInitiated).async{
            do{
                let e=try core(request)
                DispatchQueue.main.async{
                    guard self.storeTask==key else{return}
                    self.storeWorking=false
                    if let r=e.planResult{
                        if let repeated=r.duplicate{
                            self.storeReceipt=r
                            self.storeMessage=repeated ? self.l("同一批数据和方案已入库，未重复写入。","This batch was already imported. No duplicate rows."):self.l("已提交事务，行数与版式文件校验通过。","Committed. Row counts and stored files verified.")
                            self.fieldOK=false;self.ruleOK=false
                        }else{
                            self.storePreview=r;self.storePane=2
                            self.storeMessage=self.l("预览完成，仍未写入数据库。","Preview ready. No changes written.")
                        }
                    }else if let status=e.dbstatus{
                        self.storeMessage=status
                        if ["dbstatus","configure"].contains(request["op"] as? String ?? ""){self.connectionInfo=status}
                        if request["op"] as? String=="configure"{self.storePreview=nil;self.fieldOK=false;self.ruleOK=false}
                        if request["op"] as? String=="restore"{NSWorkspace.shared.open(URL(fileURLWithPath:status))}
                    }
                    self.checkProposal()
                }
            }catch{
                DispatchQueue.main.async{
                    if self.storeTask==key{
                        self.storeWorking=false;self.storeMessage=error.localizedDescription
                        self.checkProposal()
                    }
                }
            }
        }
    }
    func previewOrCommit(_ save:Bool){
        guard let p=storeProposal,fieldOK,ruleOK,canPlan else{return}
        do {
            let f=try JSONSerialization.jsonObject(with:JSONEncoder().encode(p.fields))
            let rules=try JSONSerialization.jsonObject(with:JSONEncoder().encode(p.rules))
            let choices=try JSONSerialization.jsonObject(with:JSONEncoder().encode(p.decisions))
            var req:[String:Any]=["decisions":choices,"op":save ? "import":"dryrun","root":p.root,"version":p.version,"fields":f,"rules":rules,"fieldsConfirmed":true,"rulesConfirmed":true]
            if save{
                guard let r=storePreview, storeReceipt==nil else{return}
                let alert=NSAlert()
                alert.messageText=l("按当前选择清洗并写入 MySQL？","Clean and write this batch to MySQL?")
                let destination="MySQL  ·  "+r.prefix
                let count=r.counts["records"] ?? 0
                alert.informativeText=destination+"\n"+p.source+"\n"+l("将写入 \(count) 条记录，保存 \(r.assetCount) 个 OCR 文件。暂缓 \(r.held) 份待复核文档的识读内容。原始文件不会修改。","Write \(count) records and \(r.assetCount) OCR files. Withhold OCR for \(r.held) documents. Source files will stay intact.")
                alert.addButton(withTitle:l("取消","Cancel"))
                alert.addButton(withTitle:l("确认清洗并入库","Confirm import"))
                guard alert.runModal() == .alertSecondButtonReturn,storePreview?.batch==r.batch,fieldOK,ruleOK else{return}
                req["authorize"]=true;req["batch"]=r.batch
            }
            runStore(req,label:save ? l("写入并比对文件指纹…","Writing and verifying…"):l("计算变更和写入数量…","Calculating preview…"))
        }catch{storeMessage=error.localizedDescription}
    }
    func revise(_ column:Bool){
        if column{fieldOK=false}
        ruleOK=false
        storePreview=nil;storeReceipt=nil
        storeMessage=l("草稿已保存，请重新确认。","Draft saved. Confirm your changes.")
        saveDraft()
    }
    func showWorkbench(){
        for app in [URL(fileURLWithPath:"/Applications/MySQL Workbench.app"),project.appendingPathComponent("MySQL Workbench.app")] where fm.fileExists(atPath:app.path){
            NSWorkspace.shared.open(app);return
        }
        storeMessage=l("本机未找到 MySQL Workbench","MySQL Workbench not found.")
    }
}

struct StoreView:View{
    @ObservedObject var m:Model
    func bytes(_ n:Int)->String{ByteCountFormatter.string(fromByteCount:Int64(n),countStyle:.file)}
    var body:some View{
        VStack(spacing:10){
            HStack(spacing:12){
                Image(systemName:"cylinder.split.1x2.fill").font(.title2).foregroundStyle(teal)
                Text("MySQL").font(.title2.bold())
                Button(m.l("配置连接","Connection")){m.setupDatabase()}.disabled(!m.canPlan)
                Button(m.apiProcess==nil ? m.l("启动阅读接口","Start API"):m.l("停止接口","Stop API")){m.toggleService()}
                Spacer()
                Button(m.l("测试连接","Test connection")){m.runStore(["op":"dbstatus"],label:m.l("连接中…","Connecting…"))}.disabled(!m.canPlan)
                Button("Workbench"){m.showWorkbench()}
                Button(m.l("选择采集目录","Open collection")){m.pickData()}.disabled(!m.canPlan)
                if fm.fileExists(atPath:project.appendingPathComponent("条约数据/详情.json").path){
                    Button(m.l("分析条约数据","Analyze treaties")){m.analyzeData(project.appendingPathComponent("条约数据"))}.disabled(!m.canPlan)
                }
            }.controlSize(.large)
            Divider()
            if !m.connectionInfo.isEmpty{Text(m.connectionInfo).font(.caption).textSelection(.enabled)}
            if let p=m.storeProposal{
                HStack(alignment:.top,spacing:16){
                    sidebar(p).frame(width:264)
                    Divider()
                    VStack(spacing:8){
                        Picker("",selection:$m.storePane){
                            Text(m.l("1  字段与关系","1  Fields")).tag(0)
                            Text(m.l("2  附件正文","2  Files")).tag(3)
                            Text(m.l("3  清洗规则","3  Cleaning")).tag(1)
                            Text(m.l("4  写入预览","4  Preview")).tag(2)
                        }.pickerStyle(.segmented).labelsHidden().controlSize(.large)
                        if m.storePane==3{decisions(p)}
                        else if m.storePane==0{columns(p)}
                        else if m.storePane==1{rules(p)}
                        else{result(p)}
                    }.disabled(m.storeWorking)
                }
            }else{
                Spacer()
                Image(systemName:"tablecells.badge.ellipsis").font(.system(size:48,weight:.light)).foregroundStyle(teal)
                Text(m.l("等待采集与识读完成","Waiting for collection and OCR")).font(.title2.bold())
                Text(m.l("任务全部结束后，系统会自动建议字段、关联与清洗方法。\n也可打开已完成的采集目录。只有你确认后才会入库。","When both stages finish, review the suggested schema and cleanup rules.\nYou can also load a completed batch. No writes until you confirm.")).foregroundStyle(.secondary).multilineTextAlignment(.center).lineSpacing(5)
                Spacer()
            }
            Divider()
            HStack(spacing:12){
                if m.storeWorking{ProgressView().controlSize(.small)}
                Text(m.storeMessage).lineLimit(2).textSelection(.enabled).help(m.storeMessage).foregroundStyle(.secondary)
                Spacer()
                if m.storeProposal != nil {
                    if m.storePane==0 || m.storePane==3 {
                        Button(m.fieldOK ? m.l("字段已确认 ✓","Fields confirmed ✓"):m.l("确认字段和附件 →","Confirm fields →")){
                            m.fieldOK=true;m.storePreview=nil;m.storePane=1
                            m.storeMessage=m.l("字段已确认。请检查每条规则后确认。","Check your cleaning rules next.")
                        }.buttonStyle(.borderedProminent).disabled(!m.canPlan || m.storeReceipt != nil)
                    }
                    if m.storePane==1 {
                        Button(m.ruleOK ? m.l("规则已确认 ✓","Rules confirmed ✓"):m.l("确认清洗规则","Confirm rules")){
                            m.ruleOK=true;m.storePreview=nil
                            if m.fieldOK{m.previewOrCommit(false)}else{m.storePane=0;m.storeMessage=m.l("请再确认字段和附件。","Please confirm fields and files.")}
                        }.buttonStyle(.borderedProminent).disabled(!m.canPlan || m.storeReceipt != nil)
                    }
                    Button(m.l("预览清洗结果","Preview changes")){m.previewOrCommit(false)}.disabled(!m.canPlan || !m.fieldOK || !m.ruleOK || m.storeReceipt != nil)
                    Button(m.l("清洗并入库…","Clean & import…")){m.previewOrCommit(true)}.buttonStyle(.borderedProminent)
                        .disabled(!m.canPlan || !m.fieldOK || !m.ruleOK || m.storePreview==nil || m.storeReceipt != nil)
                }
            }.controlSize(.large).frame(minHeight:42)
        }.padding(18)
    }
    func sidebar(_ p:Proposal)->some View{
        ScrollView{
            VStack(alignment:.leading,spacing:12){
                Text(p.source).font(.headline).textSelection(.enabled)
                ForEach(tableOrder,id:\.self){name in
                    if let count=p.counts[name]{
                        HStack{
                            Text(m.tableName(name))
                            Spacer()
                            Text(String(count)).monospacedDigit().bold()
                        }
                    }
                }
                Divider()
                Text(m.l("关联方式","Relationships")).font(.headline)
                Text(m.l("批次 → 网页 → 附件 → 页面 → 候选。每层保留上级编号，支持一对多追溯。","Batch → Record → File → Page → Evidence. Each child keeps its parent key.")).font(.callout).lineSpacing(3)
                Text("batch_id\n+ record_no\n+ file_no\n+ page_no\n+ evidence_no").font(.system(.caption,design:.monospaced)).foregroundStyle(.secondary)
                Divider()
                Text(m.l("网站调用字段","Website fields")).font(.headline)
                Text(m.l("body_json 用于显示换行和表格。body_text 用于搜索。web_text 是网页文字，不含附件。","Render body_json, search body_text. web_text contains only the page text.")).font(.callout)
                Text(m.l("保留版式和网址","Keep layout & URLs")).font(.headline)
                Text(m.l("保留原始链接、行坐标与缩进。按附件存储原版检索 PDF、文字排版 PDF、HTML、TXT 原始字节。","Keep source links, coordinates and indentation. Archive both PDFs, HTML and TXT as original bytes.")).font(.callout).lineSpacing(3)
                Text("\(p.assetCount) "+m.l("个文件","files")+" · "+bytes(p.assetBytes)).foregroundStyle(teal)
                Divider()
                Text(m.l("\(p.pending) 页待复核，\(p.conflicts) 页有目录冲突。重复来源网址 \(p.duplicates) 条。","\(p.pending) pages pending, \(p.conflicts) with conflicts. Repeated URLs: \(p.duplicates).")).font(.callout).foregroundStyle(gold)
                Button(m.l("在 Finder 显示来源","Show source folder")){NSWorkspace.shared.open(URL(fileURLWithPath:p.root))}.buttonStyle(.link)
            }.padding(8)
        }
    }
    func columns(_ p:Proposal)->some View{
        VStack(alignment:.leading,spacing:7){
            HStack{
                Text(m.l("已选 \(p.fields.filter{$0.enabled}.count) / \(p.fields.count) 列","\(p.fields.filter{$0.enabled}.count) of \(p.fields.count) fields")).bold()
                Spacer()
                Menu(m.l("＋ 新增字段","＋ Add field")){
                    ForEach(tableOrder.filter{p.counts[$0] != nil},id:\.self){name in
                        Button(m.tableName(name)){m.newColumn(name)}
                    }
                }.fixedSize()
                Button(m.l("恢复字段","Reset fields")){m.resetDraft()}
                TextField(m.l("查找网页标签或列名","Find field or source label"),text:$m.storeSearch).textFieldStyle(.roundedBorder).frame(width:280)
            }
            Text(m.l("可改列名、类型和说明。锁定项用于来源追溯和版式保留。","Edit names, types and descriptions. Locked fields retain provenance and layout.")).font(.callout).foregroundStyle(.secondary)
            ScrollView{
                LazyVStack(alignment:.leading,spacing:9){
                    ForEach(tableOrder,id:\.self){name in
                        if p.counts[name] != nil{
                            Text(m.tableName(name)+"   ·   "+name).font(.headline).padding(.top,8)
                            ForEach(p.fields){f in
                                let index=p.fields.firstIndex(where:{$0.id==f.id}) ?? 0
                                if f.table==name && (m.storeSearch.isEmpty || (f.sql+f.origin).localizedCaseInsensitiveContains(m.storeSearch)){
                                    column(f,index)
                                }
                            }
                        }
                    }
                }.padding(.trailing,5)
            }
        }
    }
    func column(_ f:SuggestedColumn,_ index:Int)->some View{
        let cb=Binding<SuggestedColumn>(get:{m.storeProposal?.fields.first{$0.id==f.id} ?? f},set:{v in
            guard let index=m.storeProposal?.fields.firstIndex(where:{$0.id==f.id}) else{return}
            m.storeProposal?.fields[index]=v;m.revise(true)
        })
        return VStack(alignment:.leading,spacing:6){
            HStack{
                Toggle("",isOn:cb.enabled).labelsHidden().disabled(f.locked)
                if f.locked{Image(systemName:"lock.fill").foregroundStyle(.secondary)}
                Text(f.origin).lineLimit(2).font(.headline).help(f.id)
                Spacer()
                TextField("SQL",text:cb.sql).frame(width:193).textFieldStyle(.roundedBorder)
                Picker("",selection:cb.type){
                    ForEach(dataTypes,id:\.self){Text($0).tag($0)}
                }.labelsHidden().frame(width:165).disabled(f.locked)
            }
                if f.id.contains("/extra_"){
                    HStack{
                        Picker(m.l("取值","Source"),selection:Binding(get:{cb.wrappedValue.derive ?? ""},set:{cb.wrappedValue.derive=$0})){
                            Text(m.l("固定值或空值","Constant or NULL")).tag("")
                            ForEach((m.storeProposal?.fields ?? []).filter{$0.table==f.table && !$0.id.contains("/extra_")}){s in Text(s.origin).tag(s.id)}
                        }
                        if (f.derive ?? "").isEmpty{
                            TextField(m.l("默认值，留空即 NULL","Default, blank for NULL"),text:Binding(get:{cb.wrappedValue.constant ?? ""},set:{cb.wrappedValue.constant=$0})).textFieldStyle(.roundedBorder)
                        }
                    }
                }
            TextField(m.l("字段含义和用途","Meaning and purpose"),text:cb.description).textFieldStyle(.roundedBorder)
            if !f.locked{
                Button(m.l("删除此字段","Remove field"),role:.destructive){m.removeColumn(f.id)}.buttonStyle(.link)
            }
            Text(f.source+"  ·  "+m.l("缺失 \(f.missing)/\(f.total)  ·  非空唯一值 \(f.distinct)","Missing \(f.missing)/\(f.total)  ·  Distinct \(f.distinct)")+"   ·   "+f.example).lineLimit(2).font(.callout).foregroundStyle(.secondary).help(f.example)
        }.padding(11).background(Color(nsColor:.controlBackgroundColor),in:RoundedRectangle(cornerRadius:10)).disabled(m.storeReceipt != nil)
    }
    func decisions(_ p:Proposal)->some View{
        VStack(alignment:.leading,spacing:8){
            Text(m.l("选中 = 1，拼入正文。未选 = 0，只保留附件。不同语种分段，暂缓规则优先。","Checked = 1, included in body. Unchecked = 0, file only. Hold overrides inclusion.")).font(.callout)
            HStack{
                Text(m.l("正文附件","Included")+"  "+String(p.decisions.filter{$0.enabled}.count)+" / "+String(p.decisions.count)).bold()
                Spacer()
                Button(m.l("全选","All")){m.markFiles(1)}
                Button(m.l("只选中文本","Chinese only")){m.markFiles(2)}
                Button(m.l("都不拼入","None")){m.markFiles(0)}
                Button(m.l("恢复自动判断","Use automatic")){m.storeProposal?.decisions=m.originalPlan?.decisions ?? [];m.revise(true)}
            }
            ScrollView{
                LazyVStack(alignment:.leading,spacing:12){
                    ForEach(p.decisions){f in
                        HStack{
                            Toggle("",isOn:Binding(get:{m.storeProposal?.decisions.first{$0.id==f.id}?.enabled ?? f.enabled},set:{v in
                                if let i=m.storeProposal?.decisions.firstIndex(where:{$0.id==f.id}){m.storeProposal?.decisions[i].enabled=v;m.revise(true)}
                            })).labelsHidden()
                            VStack(alignment:.leading){
                                Text(f.title).lineLimit(2)
                                Text(f.id+" · "+f.label+" · "+f.reason).font(.caption).foregroundStyle(.secondary)
                            }
                        }
                        Divider()
                    }
                }
            }
        }.disabled(m.storeReceipt != nil)
    }
    func rules(_ p:Proposal)->some View{
        VStack(alignment:.leading,spacing:10){
            HStack{
                Text(m.l("勾选才执行，按从上到下的顺序处理。确认后先看预览，不会直接写库。","Checked rules run top to bottom. Confirm to preview only.")).font(.callout)
                Spacer()
                Button(m.l("＋ 新增规则","＋ Add rule")){m.addRule()}
                Button(m.l("恢复建议规则","Reset rules")){m.storeProposal?.rules=m.originalPlan?.rules ?? [];m.revise(false)}
            }
            ScrollView{
                VStack(spacing:10){
                    ForEach(p.rules){a in RuleCard(m:m,item:a)}
                }.padding(.trailing,6)
            }
        }.disabled(m.storeReceipt != nil)
    }
    @ViewBuilder func result(_ p:Proposal)->some View{
        if let r=m.storeReceipt ?? m.storePreview{
            ScrollView{
                Panel{
                    VStack(alignment:.leading,spacing:10){
                        Text(m.storeReceipt==nil ? m.l("待写入 • 尚未提交","Preview • Not committed"):m.l("本批已在库中","Batch stored")).font(.title3.bold())
                        Text("MySQL  /  "+r.prefix+"…").monospaced().textSelection(.enabled)
                        Text("ID  "+r.batch).font(.system(.caption,design:.monospaced)).textSelection(.enabled)
                        ForEach(tableOrder,id:\.self){table in
                            if let n=r.counts[table]{Text(m.tableName(table)+"   "+String(n))}
                        }
                        Text(m.l("版式文件 \(r.assetCount) 份，暂缓 \(r.held) 份文档的 OCR 内容。","\(r.assetCount) layout files. OCR withheld from \(r.held) documents.")+"  "+bytes(r.assetBytes))
                        if p.pending>0 && r.held==0{Text(m.l("包含待复核页。原始版式和未确认文字一并入库，保留复核标记。","Pending pages will be stored with review flags and original layout.")).foregroundStyle(gold)}
                        Divider()
                        ForEach(r.changed.keys.sorted(),id:\.self){k in
                            Text((p.rules.first{$0.id==k}?.label ?? k)+"   "+String(r.changed[k] ?? 0))
                        }
                        ForEach(Array(r.example.enumerated()),id:\.offset){_,s in Text(s).textSelection(.enabled)}
                        if m.storeReceipt != nil && r.assetCount>0 {
                            Button(m.l("从 MySQL 还原版式文件到新目录","Restore files from MySQL to new folder")){
                                m.runStore(["op":"restore","root":p.root,"batch":r.batch],label:m.l("正在读回并比对文件…","Restoring files…"))
                            }
                        }
                    }
                }
            }
        }else{
            Spacer()
            Text(m.l("请先分别确认字段和规则，再点击“预览清洗结果”。","Confirm the fields and rules separately, then preview the changes.")).foregroundStyle(.secondary)
            Spacer()
        }
    }
}

extension Model {
    func draftURL(_ p:Proposal)->URL { URL(fileURLWithPath:p.root).appendingPathComponent("Mercury-入库草稿.json") }
    func saveDraft(){
        guard let p=storeProposal else{return}
        do{try JSONEncoder().encode(p).write(to:draftURL(p),options:.atomic)}
        catch{notice=error.localizedDescription;storeMessage=error.localizedDescription}
    }
    func restoreDraft(_ fresh:Proposal)->Proposal {
        originalPlan=fresh;openRule=nil
        guard let data=try? Data(contentsOf:draftURL(fresh)),
              let stored=try? JSONDecoder().decode(Proposal.self,from:data),stored.version==fresh.version else{return fresh}
        var p=fresh
        let live=Dictionary(uniqueKeysWithValues:fresh.fields.map{($0.id,$0)})
        p.fields=stored.fields.map{ saved in
            guard var f=live[saved.id] else{return saved}
            f.enabled=saved.enabled;f.sql=saved.sql;f.type=saved.type;f.description=saved.description
            return f
        }
        p.rules=stored.rules;p.decisions=stored.decisions
        return p
    }
    func resetDraft(){
        guard let p=originalPlan else{return}
        storeProposal?.fields=p.fields
        let valid=Set(p.fields.map{$0.id})
        storeProposal?.rules.removeAll{rule in
            guard let target=rule.target,!target.isEmpty else{return false}
            return !valid.contains(target)
        }
        storeSearch="";openRule=nil;revise(true)
    }
    func markFiles(_ mode:Int){
        guard var p=storeProposal else{return}
        for i in p.decisions.indices{p.decisions[i].enabled=mode==1 || (mode==2 && p.decisions[i].label.contains("中文"))}
        storeProposal=p;revise(true)
    }
    func newColumn(_ table:String){
        let key=UUID().uuidString
        let f=SuggestedColumn(id:table+"/extra_"+key,table:table,origin:l("自定义字段","Custom field"),source:"Custom",example:"—",missing:0,distinct:0,total:storeProposal?.counts[table] ?? 0,locked:false,sql:"extra_"+String(key.prefix(6)),type:"TEXT",description:l("用户自定义字段","Custom field"),enabled:true,derive:"",constant:"")
        storeProposal?.fields.insert(f,at:0);storeSearch=f.origin;revise(true)
    }
    func removeColumn(_ id:String){
        storeProposal?.fields.removeAll{$0.id==id && !$0.locked}
        storeProposal?.rules.removeAll{$0.target==id}
        revise(true)
    }
    func addRule(){
        let id=UUID().uuidString
        let target=storeProposal?.fields.first{$0.enabled && !$0.locked && $0.type.contains("TEXT")}?.id ?? ""
        let r=SuggestedRule(id:id,label:l("自定义清洗","Custom rule"),description:"",example:"",hits:0,enabled:true,op:"replace",target:target,find:"",value:"")
        storeProposal?.rules.insert(r,at:0);openRule=id;revise(false)
    }
}
struct RuleCard:View{
    @ObservedObject var m:Model
    let item:SuggestedRule
    var binding:Binding<SuggestedRule>{
        Binding(get:{m.storeProposal?.rules.first{$0.id==item.id} ?? item},set:{v in
            if let i=m.storeProposal?.rules.firstIndex(where:{$0.id==item.id}){
                m.storeProposal?.rules[i]=v;m.revise(false)
            }
        })
    }
    let names=["trim","empty","date","nfc","lf","replace","fill","prefix","suffix","upper","lower","hold"]
    let cn=["删去两端空格","空白变成未知值","完整日期转标准形式","合并等价字符","统一换行记号","文字查找替换","缺失值填充","加前缀","加后缀","转大写","转小写","暂缓待复核文档"]
    let en=["Trim","Blank to NULL","ISO date","Unicode NFC","Line endings","Replace text","Fill blanks","Prefix","Suffix","Uppercase","Lowercase","Hold unreviewed"]
    func opt(_ key:WritableKeyPath<SuggestedRule,String?>,_ fallback:String="")->Binding<String>{
        Binding(get:{binding.wrappedValue[keyPath:key] ?? fallback},set:{v in
            var r=binding.wrappedValue
            r[keyPath:key]=v
            if key == \.op && v=="hold"{r.target=""}
            r.hits = -1;r.example=""
            binding.wrappedValue=r
        })
    }
    var body:some View{
        let op=item.op ?? item.id
        VStack(alignment:.leading,spacing:8){
            HStack{
                Toggle(item.label,isOn:binding.enabled).font(.headline)
                Spacer()
                Text(item.hits<0 || item.op != nil ? m.l("预览时计算","Preview to count"):String(item.hits)+" "+(op=="hold" ? m.l("份文档","files"):m.l("处","values"))).foregroundStyle(teal)
                Button(m.l("编辑","Edit")){m.openRule=m.openRule==item.id ? nil:item.id}
                Button(m.l("删除","Delete"),role:.destructive){m.storeProposal?.rules.removeAll{$0.id==item.id};m.revise(false)}
            }
            if item.op==nil {Text(item.description).foregroundStyle(.secondary)}
            else{Text((names.firstIndex(of:op).map{m.english ? en[$0]:cn[$0]} ?? op)+"  ·  "+((item.target ?? "").isEmpty ? m.l("适用字段","Eligible fields"):(item.target ?? "")))}
            if !item.example.isEmpty{Text(item.example).font(.system(.callout,design:.monospaced)).lineLimit(2)}
            if m.openRule==item.id{
                Divider()
                TextField(m.l("规则名称","Name"),text:binding.label).textFieldStyle(.roundedBorder)
                Picker(m.l("操作","Operation"),selection:opt(\.op,item.id)){
                    ForEach(names.indices,id:\.self){i in Text(m.english ? en[i]:cn[i]).tag(names[i])}
                }
                if op != "hold"{
                    Picker(m.l("应用到","Target"),selection:opt(\.target)){
                        Text(m.l("全部适用字段","All eligible fields")).tag("")
                        ForEach((m.storeProposal?.fields ?? []).filter{$0.enabled && !$0.locked}){f in Text(f.origin+" · "+f.sql).tag(f.id)}
                    }
                }
                if ["replace","prefix","suffix","fill","upper","lower"].contains(op){
                    Text(m.l("请为此操作指定一个字段。查找替换按字面匹配，不执行 SQL。","Choose a specific field. Replacements use literal text.")).font(.caption)
                }
                if op=="replace"{TextField(m.l("要查找的原文字","Find"),text:opt(\.find)).textFieldStyle(.roundedBorder)}
                if ["replace","fill","prefix","suffix"].contains(op){
                    TextField(m.l("新文字 / 填充值","Replacement or value"),text:opt(\.value)).textFieldStyle(.roundedBorder)
                }
                HStack{
                    Button(m.l("上移","Up")){move(-1)}
                    Button(m.l("下移","Down")){move(1)}
                    Spacer()
                    Button(m.l("完成编辑","Done")){m.openRule=nil}
                }
            }
        }.padding(12).background(Color(nsColor:.controlBackgroundColor),in:RoundedRectangle(cornerRadius:10))
    }
    func move(_ delta:Int){
        guard let i=m.storeProposal?.rules.firstIndex(where:{$0.id==item.id}),m.storeProposal?.rules.indices.contains(i+delta)==true else{return}
        m.storeProposal?.rules.swapAt(i,i+delta);m.revise(false)
    }
}

extension Model {
    func connectOnLaunch() {
        let key=storeTask
        DispatchQueue.global(qos:.utility).async{
            let result:String
            do{result=try core(["op":"autostatus"]).dbstatus ?? ""}
            catch{result="MySQL · "+error.localizedDescription}
            DispatchQueue.main.async{if self.storeTask==key{self.connectionInfo=result}}
        }
    }
    func setupDatabase() {
        let panel=NSAlert()
        panel.messageText=l("连接本机 MySQL","Local MySQL")
        panel.informativeText=l("TCP 使用 127.0.0.1。填写套接字时优先使用该路径。测试成功后密码存入系统钥匙串，启动时自动检查连接。","TCP uses 127.0.0.1. A socket path takes priority. Password stored in Keychain after verification. Reconnects on startup.")
        let view=NSView(frame:NSRect(x:0,y:0,width:390,height:176))
        var entries=[NSTextField]()
        let labels=[l("数据库名","Database"),l("用户名","User"),l("密码","Password"),l("端口","Port"),"Socket"]
        for i in 0..<5{
            let y=144-34*i
            let label=NSTextField(labelWithString:labels[i])
            label.frame=NSRect(x:0,y:y,width:94,height:25)
            view.addSubview(label)
            let entry:NSTextField=i==2 ? NSSecureTextField():NSTextField()
            entry.frame=NSRect(x:98,y:y,width:290,height:26)
            if i==0{entry.stringValue="mercury_store"}
            if i==3{entry.stringValue="3306"}
            if i==4{entry.placeholderString="/tmp/mysql.sock"}
            entries.append(entry);view.addSubview(entry)
        }
        panel.accessoryView=view
        panel.addButton(withTitle:l("测试并保存","Test and save"))
        panel.addButton(withTitle:l("取消","Cancel"))
        if panel.runModal() == .alertFirstButtonReturn{
            runStore(["op":"configure","database":entries[0].stringValue,"user":entries[1].stringValue,"password":entries[2].stringValue,"port":entries[3].stringValue,"socket":entries[4].stringValue],label:l("测试中","Testing"))
        }
    }
    func toggleService(){
        if let p=apiProcess{p.terminate();apiProcess=nil;return}
        do {
            let p=Process(),input=Pipe()
            p.executableURL=assets.appendingPathComponent("Core/MercuryCore")
            p.standardInput=input
            p.standardOutput=FileHandle.nullDevice
            p.standardError=FileHandle.nullDevice
            var env=ProcessInfo.processInfo.environment
            env["MERCURY_RESOURCES"]=assets.path
            env["MERCURY_WORKSPACE"]=project.path
            p.environment=env
            p.terminationHandler={proc in DispatchQueue.main.async{
                if self.apiProcess===proc{self.apiProcess=nil;self.storeMessage=self.l("服务已停止，请核对 8765 端口。","Server stopped. Check port 8765.")}
            }}
            try p.run()
            apiProcess=p
            try input.fileHandleForWriting.write(contentsOf:Data("{\"op\":\"serve\"}\n".utf8))
            try input.fileHandleForWriting.close()
            storeMessage="http://127.0.0.1:8765/"
        }catch{storeMessage=error.localizedDescription}
    }
}
