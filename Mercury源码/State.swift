import AppKit
import SwiftUI
import CryptoKit
import PDFKit
import UniformTypeIdentifiers

let fm=FileManager.default
let assets=Bundle.main.resourceURL!
let appURL=Bundle.main.bundleURL
let project:URL={
    let folder=appURL.deletingLastPathComponent()
    if fm.fileExists(atPath:folder.appendingPathComponent("treaty.json").path) {return folder}
    return fm.urls(for:.documentDirectory,in:.userDomainMask).first!.appendingPathComponent("Mercury")
}()
let teal=Color(nsColor:NSColor(name:nil,dynamicProvider:{a in
    a.bestMatch(from:[.darkAqua,.aqua]) == .darkAqua ? NSColor(red:0.13,green:0.69,blue:0.70,alpha:1) : NSColor(red:0.02,green:0.39,blue:0.44,alpha:1)
}))
let gold=Color(red:0.83,green:0.48,blue:0.09)
let browsers=["com.apple.Safari","com.apple.SafariTechnologyPreview","com.google.Chrome","com.microsoft.edgemac","com.brave.Browser","com.vivaldi.Vivaldi","org.chromium.Chromium"]
let modes=["auto","dynamic-list","feed","site","single","whole","list","data"]
let labelsZH=["自动判断 · 连续翻页","动态列表及详情","滚动与翻页正文","同站链接 · 两层","单页正文 · 静态","单页全部 · 静态","静态列表 · 最多 10 页","JSON / RSS / XML / CSV"]
let labelsEN=["Automatic · follow pages","Dynamic list & articles","Scroll & collect text","Same site · two levels","Article only · static","Whole page · static","Static list · up to 10 pages","JSON / RSS / XML / CSV"]
let langsEN=["Auto","Simplified Chinese + English","English","Traditional Chinese + English","French","Spanish","Russian","Arabic","Portuguese","Danish","Dutch","Norwegian","Greek","Persian","Azerbaijani","Bosnian","Croatian","Icelandic","Kyrgyz","Macedonian","Mongolian (Cyrillic)","Serbian","Serbian (Latin)","Tajik","Japanese","Korean","German","Italian"]
let issues:[String:(String,String)]=[
 "consensus":("多次局部读法与首次识别有差异","Multiple local readings disagree with first pass"),"reference":("地名有目录辅助候选，请核对原图","Check gazetteer-assisted place against original"),"emptyRegion":("空区","Empty region"),"footnote":("脚注","Footnote"),"folio":("页码","Page number"),"seal":("印章区域，核对压字","Seal area, check obscured text"),"signature":("疑似签名","Possible signature"),
 "mixed":("大图与文字层并存","Image and text layer"),"encoding":("可疑编码或乱码","Suspicious characters"),"empty":("没有可读文字","Empty page"),
 "sparse":("文字较少","Sparse text"),"symbols":("符号较多","Many symbols"),"script":("语种不匹配","Script mismatch"),"low":("低置信度文字","Low confidence"),
 "overlap":("文字框重叠","Overlapping blocks"),"bounds":("文字超出页面","Outside page"),"density":("字宽比例异常","Unusual spacing"),
 "columns":("核对多栏对齐和阅读顺序","Check columns and reading order"),"table":("核对表格与单元格","Check table cells"),
 "offset":("文字位置偏移","Text position mismatch"),"roundtrip":("导出的文字长度有偏差","PDF text length differs"),
 "coverage":("检测到疑似漏行或补行","Possible omitted or recovered line"),"disagree":("识别引擎结果不一致","Engines disagree"),
 "split":("疑似断开的单字","Split words"),"visual":("原版渲染差异","Source rendering differs"),
 "field":("核对日期及地点","Check date and place"),"conflict":("落款与目录记载不一致","Record differs from page"),
 "edited":("本页已手工修改，请核对","Manual edits pending review")]
struct Plan:Decodable {let target:String;let choice:String;let why:String;let how:String;let alternatives:[String]}
struct Info:Decodable {
    let config,output,title,kind,rule:String
    let samples,warnings:[String]
    let pages,count:Int
    let plan:Plan
}
struct Box:Codable {
    var x,y,w,h:Double
    var t,role:String
    var c:Double
    var alternative:String?
    var row:Int
}
struct Field:Decodable {let date,place,evidence:String}
struct Exclusion:Decodable {let type:String;let box:[Double]}
struct Page:Decodable {
    let page,characters:Int
    let method:String
    let width,height,visualMAE:Double
    let warnings:[String]
    let fields:[Field]
    let boxes:[Box]
    let excluded:[Exclusion]
    let offsetLines:[Int]
    let revised:Bool
}
struct Report:Decodable {
    let source,run,sourceSHA256,language:String
    let reference:[String:String]
    let attempt,version:Int
    let seconds:Double
    let accepted:Bool
    let hashes:[String:String]
    let pages:[Page]
    var flagged:[Int]{ pages.filter{!$0.warnings.isEmpty}.map{$0.page} }
}
struct Event:Decodable {
    var proposal:Proposal?
    var planResult:PlanResult?
    var dbstatus:String?
    var analysis:Info?
    var folder:String?
    var page,total:Int?
    var summary:[Int]?
    var stop,error:String?
    var ready:[String]?
}
struct Job:Identifiable {
    var pdf:URL
    var id:String{pdf.path}
    var name:String {pdf.deletingPathExtension().lastPathComponent.replacingOccurrences(of:"_[a-z0-9]{24}$",with:"",options:.regularExpression)}
    var folder:URL?
    var report:Report?
    var failure:String?
    var step:Int=0, total:Int=0
    var busy:Bool{report==nil && failure==nil}
    var flag:Bool{failure != nil || (report?.accepted==false && report?.pages.contains(where:{!$0.warnings.isEmpty})==true)}
}
struct Issue:LocalizedError {let msg:String;var errorDescription:String?{msg}}
func digestFile(_ f:URL)throws->String {
    let h=try FileHandle(forReadingFrom:f)
    defer{try? h.close()}
    var sha=SHA256()
    while let bytes=try h.read(upToCount:1024*1024),!bytes.isEmpty {sha.update(data:bytes)}
    return sha.finalize().map{String(format:"%02x",$0)}.joined()
}
func cache(_ pdf:URL)->(URL,Report)? {
    let name=pdf.lastPathComponent.precomposedStringWithCanonicalMapping
    let prefix=String(name.dropLast(4).unicodeScalars.prefix(32))
    let key=SHA256.hash(data:Data(name.utf8)).prefix(8).map{String(format:"%02x",$0)}.joined()
    let dir=pdf.deletingLastPathComponent().appendingPathComponent("Mercury OCR").appendingPathComponent(prefix+"-"+key)
    guard let data=try? Data(contentsOf:dir.appendingPathComponent("质检.json")),
          let result=try? JSONDecoder().decode(Report.self,from:data), result.version==5, !result.pages.isEmpty,
          (try? digestFile(pdf))==result.sourceSHA256 else{return nil}
    for n in ["正文.txt","原版可检索.pdf","文字排版.pdf","版面.html"] {
        guard let hash=result.hashes[n],(try? digestFile(dir.appendingPathComponent(n)))==hash else{return nil}
    }
    return (dir,result)
}
func core(_ req:[String:Any],launched:(Process)->Void={_ in},update:(Event,String)->Void={_,_ in})throws->Event {
    let p=Process(),input=Pipe(),out=Pipe()
    p.executableURL=assets.appendingPathComponent("Core/MercuryCore")
    p.currentDirectoryURL=assets
    var env=ProcessInfo.processInfo.environment
    env["MERCURY_BROWSER"]=assets.appendingPathComponent("Chromium.app/Contents/MacOS/Chromium").path
    env["MERCURY_SCAN"]=assets.appendingPathComponent("NativeScan").path
    env["MERCURY_RESOURCES"]=assets.path
    env["MERCURY_TESS"]=assets.appendingPathComponent("tessdata").path
    env["MERCURY_WORKSPACE"]=project.path
    env["PLAYWRIGHT_BROWSERS_PATH"]=assets.appendingPathComponent("browsers").path
    env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
    env["PYTHONUTF8"]="1"
    p.environment=env
    p.standardInput=input;p.standardOutput=out;p.standardError=out
    let payload=try JSONSerialization.data(withJSONObject:req)
    try p.run()
    launched(p)
    try input.fileHandleForWriting.write(contentsOf:payload+Data([10]))
    try input.fileHandleForWriting.close()
    var pending=Data(),last=Event(),message=""
    while true{
        let data=out.fileHandleForReading.availableData
        if data.isEmpty{break}
        pending.append(data)
        while let i=pending.firstIndex(of:10){
            let line=String(decoding:pending[..<i],as:UTF8.self)
            pending.removeSubrange(...i)
            if line.hasPrefix("@Mercury@"),let e=try? JSONDecoder().decode(Event.self,from:Data(line.dropFirst(9).utf8)){
                last=e;update(e,"")
            }else if !line.isEmpty{
                message=String(line.prefix(380));update(Event(),message)
            }
        }
    }
    p.waitUntilExit()
    if let err=last.error{throw Issue(msg:err)}
    if p.terminationStatus != 0 && last.summary==nil{throw Issue(msg:message.isEmpty ? "MercuryCore \(p.terminationStatus)":message)}
    return last
}

@MainActor final class Model: ObservableObject {
    @Published var english=UserDefaults.standard.bool(forKey:"MercuryEnglish") {
        didSet{UserDefaults.standard.set(english,forKey:"MercuryEnglish")}
    }
    @Published var storeProposal:Proposal?
    var originalPlan:Proposal?
    @Published var openRule:String?
    @Published var storePreview:PlanResult?
    @Published var storeReceipt:PlanResult?
    @Published var fieldOK=false
    @Published var ruleOK=false
    @Published var storeWorking=false
    @Published var connectionInfo=""
    @Published var apiProcess:Process?
    @Published var storePane=0
    @Published var storeSearch=""
    @Published var storeMessage=""
    var storeTask=UUID()
    var pendingFolders=[URL]()
    @Published var tab=0
    @Published var url=""
    @Published var mode="auto"
    @Published var maxItems=0
    @Published var pdfs=true
    @Published var info:Info?
    @Published var devices=0
    @Published var shortcut=false
    @Published var tap=true
    @Published var loading=false
    @Published var message=""
    @Published var details=""
    @Published var isCrawl=false
    @Published var jobs=[Job]()
    @Published var selected:String?
    @Published var page=1
    @Published var filter=false
    @Published var query=""
    @Published var lang="auto"
    @Published var paused=false
    @Published var preview=0
    @Published var zoom=1.0
    @Published var notice=""
    @Published var edit=false
    private var firstAlert=false, stop=false
    let queue=OperationQueue()
    let edits=EditorState()
    var webProcess:Process?
    weak var window:NSWindow?
    var lastTap=Date.distantPast
    var current:Job?{jobs.first{$0.id==selected}}
    var reviewCount:Int{jobs.filter{$0.flag}.count}
    var busyCount:Int{jobs.filter{$0.busy}.count}
    func l(_ cn:String,_ en:String)->String{english ? en:cn}
    func issue(_ key:String)->String {if let pair=issues[key]{return l(pair.0,pair.1)};return key}
    init(){queue.maxConcurrentOperationCount=3;queue.qualityOfService = .userInitiated}
    func show(){NSApp.activate(ignoringOtherApps:true);window?.makeKeyAndOrderFront(nil)}
    func trigger(_ key:Bool){
        guard !loading,!edit,!storeWorking,key || tap, Date().timeIntervalSince(lastTap)>1 else{return}
        guard let id=NSWorkspace.shared.frontmostApplication?.bundleIdentifier,browsers.contains(id) else{
            if key {tab=0;show();message=l("在浏览器中触发，或粘贴公开网址。","Trigger in a browser or paste a public URL.")}
            return
        }
        lastTap=Date()
        let target=id.hasPrefix("com.apple.Safari") ? "URL of current tab of front window":"URL of active tab of front window"
        let getter=NSAppleScript(source:"tell application id \"\(id)\" to return \(target)")
        var error:NSDictionary?
        let address=getter?.executeAndReturnError(&error).stringValue
        tab=0;show()
        guard let address,address.hasPrefix("https://") else{
            info=nil;message=l("无法读取 HTTPS 地址。可粘贴网址或检查自动化授权。","Paste a public HTTPS URL or check Automation permissions.");return
        }
        url=address;mode="auto";analyze()
    }
    func reset(){info=nil;message="";details=""}
    func analyze(){
        let address=url.trimmingCharacters(in:.whitespacesAndNewlines)
        guard address.hasPrefix("https://") else {message=l("请输入公开 HTTPS 网址","Please enter a public HTTPS URL");return}
        reset()
        runWeb(["op":"analyze","url":address,"mode":mode,"pdfs":pdfs],crawl:false)
    }
    func collect(){
        guard let info else{return}
        runWeb(["op":"crawl","config":info.config,"limit":maxItems],crawl:true)
    }
    func runWeb(_ req:[String:Any],crawl:Bool){
        guard !loading,!storeWorking else{return}
        if crawl {forgetPlan()}
        let output=info?.output
        loading=true;isCrawl=crawl;stop=false;details="";message=""
        DispatchQueue.global(qos:.userInitiated).async{
            do {
                let result=try core(req,launched:{p in DispatchQueue.main.async{self.webProcess=p;if self.stop{p.interrupt()}}},update:{e,s in
                    DispatchQueue.main.async {
                        if let urls=e.ready {self.add(urls.map{URL(fileURLWithPath:$0)},auto:true)}
                        if s.contains("需要验证"){self.message=self.l("请在浏览器里完成验证，完成后自动继续。","Complete verification in the browser to resume.")}
                        if !s.isEmpty {self.details=String((self.details+s+"\n").suffix(6000))}
                    }
                })
                DispatchQueue.main.async{
                    self.loading=false;self.webProcess=nil
                    if let a=result.analysis{self.info=a;self.message=""}
                    if let n=result.summary,n.count==3{
                        if n[2]==0 && !self.stop,let path=output {self.queueProposal(URL(fileURLWithPath:path))}

                        self.message=self.l("记录 \(n[0]) · 附件 \(n[1]) · 失败 \(n[2])","Records \(n[0]) · Files \(n[1]) · Failed \(n[2])")
                    }
                }
            }catch{DispatchQueue.main.async{
                self.loading=false;self.webProcess=nil
                self.message=self.stop ? self.l("采集已停止","Stopped") : error.localizedDescription
            }}
        }
    }
    func cancel(){stop=true;webProcess?.interrupt()}
    func pick(){
        let panel=NSOpenPanel()
        panel.canChooseDirectories=true;panel.canChooseFiles=true;panel.allowsMultipleSelection=true
        panel.allowedContentTypes=[.pdf]
        panel.prompt=l("导入","Import")
        if panel.runModal() == .OK{add(panel.urls)}
    }
    func add(_ urls:[URL],auto:Bool=false){
        var inputs=[URL]()
        for u in urls{
            var dir:ObjCBool=false
            if fm.fileExists(atPath:u.path,isDirectory:&dir),dir.boolValue{
                inputs+=(try? fm.contentsOfDirectory(at:u,includingPropertiesForKeys:nil,options:.skipsHiddenFiles)) ?? []
            }else{inputs.append(u)}
        }
        let list=inputs.filter{$0.pathExtension.lowercased()=="pdf"}.map{$0.resolvingSymlinksInPath()}.sorted{$0.lastPathComponent<$1.lastPathComponent}
        if !auto{tab=1}
        if list.isEmpty {notice=l("未找到 PDF，请选择直接存放原件的文件夹。","Choose a folder that directly contains PDFs.");return}
        notice=""
        if busyCount==0 && !auto{firstAlert=false}
        var ix=Dictionary(uniqueKeysWithValues:jobs.enumerated().map{($1.id,$0)})
        var changed=jobs
        var additions=[URL]()
        for u in list{
            if let k=ix[u.path]{
                if changed[k].busy{continue}
                changed[k]=Job(pdf:u)
            }else{ix[u.path]=changed.count;changed.append(Job(pdf:u))}
            additions.append(u)
        }
        jobs=changed
        if selected==nil || (!auto && list.count==1 && !edit){filter=false;query="";choose(list[0].path)}
        for pdf in additions{submit(pdf,code:auto ? "auto":lang)}
        if !auto && urls.count==1 && urls[0].lastPathComponent=="附件" {
            let folder=urls[0].deletingLastPathComponent()
            if fm.fileExists(atPath:folder.appendingPathComponent("详情.json").path) {queueProposal(folder)}
        }
    }
    func choose(_ id:String?){
        selected=id;page=current?.report?.flagged.first ?? 1
    }
    func submit(_ pdf:URL,op:String="read",code:String="auto",token:String?=nil,change:[String:Any]?=nil){
        if let i=jobs.firstIndex(where:{$0.pdf==pdf}),op != "read"{
            jobs[i]=Job(pdf:pdf)
            if let root=storeProposal?.root, pdf.path.hasPrefix(root+"/"){
                forgetPlan()
                pendingFolders=[URL(fileURLWithPath:root)]
            }
        }
        let task=BlockOperation{
            do {
                if op=="read",let (folder,r)=cache(pdf) {
                    DispatchQueue.main.async {self.finish(pdf,folder,r,nil)}
                    return
                }
                var req:[String:Any]=["op":op,"pdf":pdf.path,"language":code]
                if let token{req["token"]=token}
                if let change{req["change"]=change}
                let event=try core(req,update:{ e,_ in
                    if let n=e.page,let total=e.total{DispatchQueue.main.async{
                        guard let i=self.jobs.firstIndex(where:{$0.pdf==pdf}) else{return}
                        self.jobs[i].step=n;self.jobs[i].total=total
                    }}
                })
                guard let path=event.folder else{throw Issue(msg:"No output folder")}
                let folder=URL(fileURLWithPath:path)
                let r=try JSONDecoder().decode(Report.self,from:Data(contentsOf:folder.appendingPathComponent("质检.json")))
                DispatchQueue.main.async{self.finish(pdf,folder,r,nil)}
            }catch{DispatchQueue.main.async{self.finish(pdf,nil,nil,error.localizedDescription)}}
        }
        if op != "read"{task.queuePriority = .veryHigh}
        queue.addOperation(task)
    }
    func finish(_ pdf:URL,_ folder:URL?,_ r:Report?,_ err:String?){
        guard let i=jobs.firstIndex(where:{$0.pdf==pdf}) else{return}
        jobs[i].folder=folder;jobs[i].report=r;jobs[i].failure=err
        if selected==pdf.path && !edit{page=min(max(1,page),r?.pages.count ?? 1);if r?.attempt==1 && r?.pages.contains(where:{$0.revised}) != true {page=r?.flagged.first ?? 1}}
        if jobs[i].flag && !firstAlert && !edit{
            firstAlert=true;tab=1;query="";choose(pdf.path);show();NSApp.requestUserAttention(.informationalRequest)
        }
        if reviewCount==0{firstAlert=false}
        checkProposal()
        NSApp.dockTile.badgeLabel=reviewCount>0 ? String(reviewCount):nil
        if r?.accepted==true && selected==pdf.path{
            if let next=jobs.first(where:{$0.flag}) {choose(next.id)}else{filter=false}
        }
    }
    func confirm(_ j:Job){
        guard let r=j.report else{return}
        let a=NSAlert()
        a.alertStyle = .warning
        a.messageText=l("确认删除本次 Mercury 结果并重识别？","Delete this Mercury result and run OCR again?")
        a.informativeText=j.pdf.lastPathComponent+"\n\n"+l("开始前会直接删除这份文件的正文、排版、可检索 PDF 和报告（含手工修改）。原 PDF 和其他文件保留。","All Mercury outputs for this document, including corrections, will be permanently removed before retry. Your original PDF and other files will stay intact.")
        let picker=NSPopUpButton(frame:NSRect(x:0,y:0,width:280,height:30))
        picker.addItems(withTitles:english ? langsEN:languages.map{$0.1})
        picker.selectItem(at:languages.firstIndex{$0.0==r.language} ?? 0)
        a.accessoryView=picker
        a.addButton(withTitle:l("取消","Cancel"))
        a.addButton(withTitle:l("删除并重识别","Delete and retry")).hasDestructiveAction=true
        if a.runModal() == .alertSecondButtonReturn{
            filter=false;firstAlert=false
            if paused{pause()}
            submit(j.pdf,op:"retry",code:languages[picker.indexOfSelectedItem].0,token:r.run)
        }
    }
    func pause(){paused.toggle();queue.isSuspended=paused}
}
