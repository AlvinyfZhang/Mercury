import SwiftUI
import PDFKit
import UniformTypeIdentifiers

struct FileView:NSViewRepresentable {
    let url:URL
    let page:Int
    let zoom:Double
    final class Display:PDFView {
        var key=""
        var magnification=1.0
    }
    func makeNSView(context:Context)->Display {
        let v=Display()
        v.displayMode = .singlePage
        v.displaysPageBreaks=false
        v.backgroundColor = .clear
        v.autoScales=true
        v.setContentHuggingPriority(.defaultLow,for:.vertical)
        v.setContentHuggingPriority(.defaultLow,for:.horizontal)
        return v
    }
    func updateNSView(_ view:Display,context:Context){
        let token="\(url.path)#\(page)"
        if view.key != token {
            view.key=token
            let single=PDFDocument()
            if let source=PDFDocument(url:url),let p=source.page(at:page-1),let copy=p.copy() as? PDFPage {
                single.insert(copy,at:0)
            }
            view.document=single
            view.autoScales=true
            view.magnification=0
        }
        if view.magnification != zoom {
            view.magnification=zoom
            DispatchQueue.main.async{
                if view.key==token {
                    view.autoScales=zoom==1
                    if zoom != 1{view.scaleFactor=view.scaleFactorForSizeToFit*zoom}
                }
            }
        }
    }
}
struct Panel<Content: View>:View {
    let content:Content
    init(@ViewBuilder body:()->Content){content=body()}
    var body:some View{
        content.frame(maxWidth:.infinity,alignment:.leading).padding(18)
            .background(Color(nsColor:.controlBackgroundColor),in:RoundedRectangle(cornerRadius:14))
            .overlay(RoundedRectangle(cornerRadius:14).stroke(Color.primary.opacity(0.09)))
    }
}

struct MainView:View {
    @ObservedObject var m:Model
    var body:some View{
        VStack(spacing:0){
            HStack(spacing:12){
                Image(nsImage:NSApp.applicationIconImage).resizable().frame(width:54,height:54)
                VStack(alignment:.leading,spacing:2){
                    Text("Mercury").font(.system(size:23,weight:.semibold,design:.rounded))
                    Text(m.l("网页采集与文档识读","Web & document capture")).font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Picker("",selection:$m.tab){
                    Text(m.l("网页采集","Web capture")).tag(0)
                    Text(m.l("文档 OCR","Document OCR")+(m.reviewCount>0 ? "  ·  \(m.reviewCount)" : "")).tag(1)
                    Text(m.l("数据入库","MySQL")).tag(2)
                }.labelsHidden().pickerStyle(.segmented).frame(width:450).controlSize(.large)
                Spacer()
                if m.loading || m.storeWorking {ProgressView().controlSize(.small)}
                if m.busyCount>0 {Text("OCR  \(m.jobs.count-m.busyCount)/\(m.jobs.count)").font(.caption.monospacedDigit())}
                Image(systemName:"globe").foregroundStyle(.secondary)
                Picker("",selection:$m.english){
                    Text("简体中文").tag(false)
                    Text("English").tag(true)
                }.labelsHidden().frame(width:115)
            }.padding(.horizontal,20).padding(.vertical,10)
            Divider()
            if m.tab==0 {WebView(m:m).disabled(m.storeWorking)}else if m.tab==1{Library(m:m).disabled(m.storeWorking)}else{StoreView(m:m)}
        }.frame(minWidth:1120,minHeight:690)
        .background(Color(nsColor:.windowBackgroundColor))
        .tint(teal)
        .onDrop(of:[UTType.fileURL],isTargeted:nil){providers in
            for p in providers{
                _=p.loadObject(ofClass:URL.self){url,_ in
                    if let url{DispatchQueue.main.async{m.add([url])}}
                }
            }
            return true
        }.onChange(of:m.edit){_,v in if !v{m.checkProposal()}}.sheet(isPresented:$m.edit){
            if let j=m.current,let r=j.report,r.pages.indices.contains(m.page-1){
                Correction(m:m,j:j,r:r,p:r.pages[m.page-1])
            }
        }
    }
}
struct WebView:View {
    @ObservedObject var m:Model
    var body:some View{
        HStack(alignment:.top,spacing:20){
            VStack(alignment:.leading,spacing:18){
                Text(m.l("采集公开网页","Capture a public page")).font(.title2.weight(.semibold))
                Text(m.l("在前台浏览器里用四指轻点，或在这里输入 HTTPS 网址。","Tap with four fingers in your browser, or paste a public HTTPS URL.")).foregroundStyle(.secondary).lineSpacing(3)
                TextField("https://…",text:Binding(get:{m.url},set:{m.url=$0;m.mode="auto";m.reset()}))
                    .textFieldStyle(.roundedBorder).controlSize(.large).onSubmit{m.analyze()}.disabled(m.loading)
                VStack(alignment:.leading,spacing:10){
                    Text(m.l("采集方式","Method")).font(.headline)
                    Picker("",selection:$m.mode){
                        ForEach(modes.indices,id:\.self){i in Text(m.english ? labelsEN[i]:labelsZH[i]).tag(modes[i])}
                    }.labelsHidden().onChange(of:m.mode){_,_ in if !m.loading{m.reset()}}
                    Text(m.l("采集范围","Scope")).font(.headline).padding(.top,6)
                    Picker("",selection:$m.maxItems){
                        Text(m.l("全部可达内容","All reachable items")).tag(0)
                        ForEach([5,100,500,1000],id:\.self){i in Text(m.l("前 \(i) 条","First \(i) items")).tag(i)}
                    }.labelsHidden()
                    Toggle(m.l("下载同站 PDF 并自动识读","Download PDFs and start OCR"),isOn:$m.pdfs)
                        .onChange(of:m.pdfs){_,_ in if !m.loading {m.reset()}}.padding(.top,6)
                }.controlSize(.large).disabled(m.loading)
                HStack{
                    Button(m.l("生成配置","Analyze")){m.analyze()}.disabled(m.loading || m.url.isEmpty)
                    Spacer()
                    if m.loading{Button(m.l("停止","Stop")){m.cancel()}}
                    else{Button(m.l("开始采集","Start capture")){m.collect()}.buttonStyle(.borderedProminent).disabled(m.info==nil)}
                }.controlSize(.large)
                if m.loading{ProgressView().progressViewStyle(.linear)}
                if !m.message.isEmpty{Text(m.message).textSelection(.enabled).lineLimit(5)}
                Spacer()
                Divider()
                Toggle(m.l("启用四指轻点","Enable four-finger tap"),isOn:$m.tap).disabled(m.devices<1)
                Text((m.devices>0 ? m.l("已连接触控板","Trackpad connected"):m.l("未连接触控板","Trackpad unavailable"))+(m.shortcut ? "   ·   ⌘ ⇧ ⌥ G":"")).foregroundStyle(.secondary).font(.callout)
            }.frame(width:322,alignment:.leading).padding(22)
            Divider()
            VStack(alignment:.leading,spacing:14){
                HStack{
                    Text(m.l("方案与预览","Plan & preview")).font(.title2.weight(.semibold))
                    Spacer()
                    if let a=m.info{
                        Button(m.l("定位配置","Show config")){NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath:a.config)])}
                        Button(m.l("查看结果","Results")){NSWorkspace.shared.open(URL(fileURLWithPath:a.output))}.disabled(!fm.fileExists(atPath:a.output))
                    }
                }
                if let a=m.info{PlanView(m:m,info:a)}
                else if m.loading {
                    Spacer()
                    HStack{Spacer();ProgressView(m.l("正在读取网站结构…","Analyzing the page…"));Spacer()}
                    Spacer()
                }else{
                    Spacer()
                    HStack{Spacer()
                        VStack(spacing:18){
                            Image(systemName:"rectangle.and.text.magnifyingglass").font(.system(size:46,weight:.light)).foregroundStyle(teal)
                            Text(m.l("先看样例，再决定采集范围","Preview a sample before you collect")).font(.title3.weight(.semibold))
                            Text(m.l("根据链接、分页和正文结构推荐方法。\n只有点击“开始采集”后才会批量下载。","Recommendations use page structure and pagination.\nBulk downloads start only when you choose Start capture.")).multilineTextAlignment(.center).foregroundStyle(.secondary).lineSpacing(4)
                            Button(m.l("填入外交部条约库网址","Use the treaty database URL")){m.reset();m.mode="auto";m.url="https://treaty.mfa.gov.cn/"}
                        }
                        Spacer()}
                    Spacer()
                }
                if !m.details.isEmpty && (m.isCrawl || m.info==nil){
                    ScrollView{Text(m.details).font(.system(size:11,design:.monospaced)).textSelection(.enabled).frame(maxWidth:.infinity,alignment:.leading).padding(9)}
                        .frame(height:85).background(.primary.opacity(0.04),in:RoundedRectangle(cornerRadius:8))
                }
                Divider()
                HStack{
                    Text(m.l("验证时请在浏览器内操作。关闭窗口后，手势继续可用。","Handle verification in the browser. Gestures remain active after closing this window.")).font(.caption).foregroundStyle(.secondary)
                    Spacer()
                    Button(m.l("仅使用 OCR →","OCR only →")){m.tab=1}.buttonStyle(.link)
                }
            }.padding([.top,.trailing,.bottom],22)
        }
    }
}

struct PlanView:View{
    @ObservedObject var m:Model
    var info:Info
    var englishPlan:Plan{
        if info.config.hasSuffix("/treaty.json") || info.kind.contains("条约"){
            return Plan(target:"Treaty records, signing details and language editions",choice:"Treaty database pagination",why:"The directory has \(info.pages) pages. Each entry points to a separate record.",how:"Start at page 1, verify pagination and deduplicate by URL. Existing files are reused.",alternatives:["Use scrolling text to collect the list only.","Open one treaty and choose Article only for an individual record."])
        }
        let data=info.kind=="数据源",list=info.kind.contains("列表") || info.kind.contains("详情")
        let single=info.kind.contains("当前页"),pdf=info.kind=="PDF 文件"
        let target=pdf ? "PDF document":data ? "Structured data":list ? "Linked records and their text":single ? "Current page":m.mode=="site" ? "Related pages":"Dynamically loaded text"
        let why=list ? "Detected \(info.count) links with a repeating structure.":data ? "The source exposes machine-readable records.":pdf ? "The link points to a PDF.":"Capture visible text in the selected scope. Review the sample before downloading."
        let how=list ? "Traverse the list, remove duplicate links and open each detail page.":data ? "Parse records and follow supported next links.":pdf ? "Verify and read the PDF locally.":single ? "Extract the HTML text once.":m.mode=="site" ? "Follow same-host links up to two levels deep.":"Scroll, check for Load more or numbered pages, then merge newly visible text."
        return Plan(target:target,choice:list ? "List & articles":target,why:why,how:how,alternatives:["For the directory text only, use Scroll & collect text.","To read individual records, try Dynamic list & articles."])
    }
    var body:some View{
        let a=info
        let plan=m.english ? englishPlan:a.plan
        ScrollView{
            VStack(alignment:.leading,spacing:14){
                Panel{
                    VStack(alignment:.leading,spacing:10){
                        Label(plan.choice,systemImage:"sparkle.magnifyingglass").font(.title3.bold()).foregroundStyle(teal)
                        Text(plan.target).font(.headline)
                        Text(plan.why).foregroundStyle(.secondary)
                        Text(plan.how).lineSpacing(3)
                        Divider()
                        Text(m.l("其他选择","Alternatives")).font(.subheadline.bold())
                        ForEach(plan.alternatives,id:\.self){alt in Text(alt).font(.callout)}
                    }
                }
                Panel{
                    VStack(alignment:.leading,spacing:9){
                        Text(a.title).font(.headline)
                        ForEach(Array(a.samples.enumerated()),id:\.offset){i,s in
                            Text("\(i+1)    "+s).lineLimit(6).textSelection(.enabled)
                        }
                        if !a.warnings.isEmpty{
                            Divider()
                            Text(m.english ? "Check the preview and crawl limits. Availability depends on the site.":a.warnings.joined(separator:"\n")).foregroundStyle(.secondary).font(.callout)
                        }
                    }
                }
            }.padding(.trailing,6)
        }
    }
}
struct Library:View {
    @ObservedObject var m:Model
    var body:some View {
        VStack(spacing:0) {
            HStack(spacing:12){
                Button{m.pick()}label:{Label(m.l("添加 PDF 或文件夹","Add PDFs or folder"),systemImage:"plus")}.buttonStyle(.borderedProminent)
                if fm.fileExists(atPath:project.appendingPathComponent("条约数据/附件").path){
                    Button(m.l("条约附件","Treaties")){m.add([project.appendingPathComponent("条约数据/附件")])}
                }
                if m.busyCount>0 || m.paused{
                    Button(m.paused ? m.l("继续队列","Resume"):m.l("暂停队列","Pause queue")){m.pause()}
                }
                Spacer()
                Label(m.l("本机离线","On device"),systemImage:"lock").foregroundStyle(.secondary)
                Picker(m.l("识别语种","OCR language"),selection:$m.lang){
                    ForEach(languages.indices,id:\.self){i in Text(m.english ? langsEN[i]:languages[i].1).tag(languages[i].0)}
                }.fixedSize()
            }.controlSize(.large).padding(.horizontal,18).padding(.vertical,12)
            if !m.notice.isEmpty{
                HStack{Text(m.notice);Spacer();Button(m.l("关闭","Dismiss")){m.notice=""}}.padding(8)
            }
            Divider()
            HStack(spacing:0){
                VStack(spacing:10){
                    TextField(m.l("搜索文件名","Find by filename"),text:$m.query).textFieldStyle(.roundedBorder).padding(.horizontal,12)
                    Picker("",selection:$m.filter){
                        Text(m.l("全部","All")+" \(m.jobs.count)").tag(false)
                        Text(m.l("复核","Review")+" \(m.reviewCount)").tag(true)
                    }.labelsHidden().pickerStyle(.segmented).padding(.horizontal,12)
                        .onChange(of:m.filter){_,on in if on, m.current?.flag != true{m.choose(m.jobs.first{$0.flag}?.id)}}
                    ScrollViewReader{proxy in
                        List(m.jobs.filter{j in (!m.filter || j.flag) && (m.query.isEmpty || j.name.localizedCaseInsensitiveContains(m.query))},selection:Binding(get:{m.selected},set:{m.choose($0)})){job in
                            JobRow(m:m,j:job).tag(job.id).id(job.id)
                        }.listStyle(.sidebar).onChange(of:m.selected){_,id in if let id{proxy.scrollTo(id,anchor:.center)}}
                    }
                }.padding(.top,14).frame(width:254)
                Divider()
                Group{
                    if let j=m.current{
                        if let r=j.report,let folder=j.folder, r.pages.indices.contains(m.page-1) {
                            Inspector(m:m,j:j,r:r,p:r.pages[m.page-1],folder:folder)
                        }else if let failure=j.failure{
                            VStack(spacing:16){
                                Image(systemName:"exclamationmark.triangle").font(.largeTitle).foregroundStyle(gold)
                                Text(j.name).font(.headline)
                                Text(failure).textSelection(.enabled).foregroundStyle(.secondary)
                                Button(m.l("重新加载","Reload")){m.add([j.pdf])}
                            }.padding(25)
                        }else{
                            VStack(spacing:14){
                                ProgressView()
                                Text(j.name).font(.headline)
                                Text(j.total>0 ? "\(j.step) / \(j.total)":m.l("等待处理","Queued")).foregroundStyle(.secondary)
                            }.padding(20)
                        }
                    }else{
                        VStack(spacing:17){
                            Image(systemName:"doc.text.viewfinder").font(.system(size:56,weight:.light)).foregroundStyle(teal)
                            Text(m.l("拖入 PDF 或文件夹","Drop PDFs or a folder")).font(.title2.bold())
                            Text(m.l("原件保留，识别结果存放在旁边的 Mercury OCR 文件夹。","Results are saved in a Mercury OCR folder next to the originals.")).foregroundStyle(.secondary)
                            Button(m.l("选择文件…","Choose files…")){m.pick()}.controlSize(.large)
                        }
                    }
                }.frame(maxWidth:.infinity,maxHeight:.infinity)
            }
        }
    }
}
struct JobRow:View {
    @ObservedObject var m:Model
    let j:Job
    var status:String{
        if j.failure != nil{return m.l("失败","Failed")}
        guard let r=j.report else{return j.total>0 ? "\(j.step) / \(j.total)":m.l("排队中","Queued")}
        if r.accepted{return m.l("已确认","Accepted")}
        return j.flag ? m.l("\(r.flagged.count) 页待复核","Check \(r.flagged.count) pages"):m.l("检查通过","Checks passed")
    }
    var body:some View{
        VStack(alignment:.leading,spacing:6){
            Text(j.name).font(.system(size:13,weight:.medium)).lineLimit(3)
            HStack{
                Image(systemName:j.busy ? "clock":j.flag ? "exclamationmark.triangle.fill":"checkmark.circle")
                Text(status)
                Spacer()
                if let r=j.report{Text(m.l("\(r.pages.count) 页","\(r.pages.count) pp."))}
            }.font(.caption).foregroundStyle(j.id==m.selected ? Color.primary:j.flag ? gold:teal)
        }.padding(.vertical,7).help(j.pdf.path)
    }
}
struct Inspector:View {
    @ObservedObject var m:Model
    let j:Job
    let r:Report
    let p:Page
    let folder:URL
    var text:String{
        guard let all=try? String(contentsOf:folder.appendingPathComponent("正文.txt"),encoding:.utf8) else{return ""}
        let pages=all.components(separatedBy:"\n\u{c}\n")
        return pages.indices.contains(p.page-1) ? pages[p.page-1]:""
    }
    var ref:String{[r.reference["date"],r.reference["place"]].compactMap{$0}.joined(separator:" ")}
    var top:some View {
        HStack{
            Text(j.name).font(.headline).lineLimit(2).textSelection(.enabled)
            Spacer()
            Menu(m.l("打开文件","Open")){
                Button(m.l("原始 PDF","Source PDF")){NSWorkspace.shared.open(j.pdf)}
                Divider()
                ForEach(["原版可检索.pdf","文字排版.pdf","版面.html","正文.txt","质检.json"],id:\.self){name in
                    Button(name){NSWorkspace.shared.open(folder.appendingPathComponent(name))}
                }
                Divider()
                Button(m.l("在 Finder 显示","Reveal in Finder")){NSWorkspace.shared.open(folder)}
            }.fixedSize()
        }
    }
    var nav:some View {
        HStack(spacing:8){
            Button{m.page-=1}label:{Image(systemName:"chevron.left")}.disabled(m.page==1)
            Picker("",selection:$m.page){
                ForEach(r.pages,id:\.page){info in
                    Text("\(info.page) / \(r.pages.count)"+(info.warnings.isEmpty ? "":"  ⚠")).tag(info.page)
                }
            }.labelsHidden().frame(width:115)
            Button{m.page+=1}label:{Image(systemName:"chevron.right")}.disabled(m.page==r.pages.count)
            Text(p.method).font(.caption).foregroundStyle(.secondary)
            Spacer()
            Picker("",selection:$m.preview){
                Text(m.l("文字排版","Layout")).tag(0)
                Text(m.l("原版检索","Facsimile")).tag(1)
                Text(m.l("纯文字","Text")).tag(2)
            }.pickerStyle(.segmented).labelsHidden().frame(width:265)
            Button{m.zoom=max(1,m.zoom-0.25)}label:{Image(systemName:"minus.magnifyingglass")}
            Button{m.zoom=min(3.5,m.zoom+0.25)}label:{Image(systemName:"plus.magnifyingglass")}
        }
    }
    var review:some View {
        VStack(alignment:.leading,spacing:6){
            HStack{
                Image(systemName:p.warnings.isEmpty ? "checkmark.circle":"exclamationmark.triangle.fill").foregroundStyle(p.warnings.isEmpty ? teal:gold)
                Text(p.warnings.isEmpty ? m.l("本页未发现明显异常","No obvious problems on this page"):p.warnings.map{m.issue($0)}.joined(separator:"  ·  ")).lineLimit(3).help(p.warnings.map{m.issue($0)}.joined(separator:"\n"))
                Spacer()
                if !r.flagged.isEmpty{
                    Button(m.l("下一处提示","Next issue")){m.page=r.flagged.first{$0>p.page} ?? r.flagged[0]}
                }
            }
            if !p.fields.isEmpty{
                let evidence=p.fields.map{[$0.date,$0.place].filter{!$0.isEmpty}.joined(separator:" ")}.joined(separator:" · ")
                Text(m.l("本页候选  ","Detected  ")+evidence+(ref.isEmpty ? "":m.l("      网页登记  ","      Catalogue  ")+ref))
                    .font(.callout.weight(.medium)).textSelection(.enabled).lineLimit(3)
            }
            if !p.excluded.isEmpty{
                Text(m.l("已排除  ","Excluded  ")+Set(p.excluded.map{m.issue($0.type)}).sorted().joined(separator:" · ")).font(.caption)
            }
        }.padding(10).background((p.warnings.isEmpty ? teal:gold).opacity(0.10),in:RoundedRectangle(cornerRadius:9))
    }
    var spread:some View {
        HSplitView{
            VStack(spacing:7){
                Text(m.l("原始 PDF","Original PDF")).font(.callout.bold())
                FileView(url:j.pdf,page:p.page,zoom:m.zoom)
            }.frame(minWidth:288,maxWidth:.infinity,maxHeight:.infinity)
            VStack(spacing:7){
                Text(m.preview==2 ? m.l("可复制文字","Extracted text"):m.preview==1 ? m.l("保留原页外观 · 可搜索","Original appearance · searchable"):m.l("按行定位 · 文字重排","Reconstructed text layout")).font(.callout.bold())
                if m.preview==2{
                    ScrollView{
                        Text(text).font(.system(size:16*m.zoom)).lineSpacing(6).textSelection(.enabled)
                            .frame(maxWidth:.infinity,alignment:.leading).padding(14)
                    }.id(r.run+String(p.page)).background(Color(nsColor:.textBackgroundColor))
                }else{
                    FileView(url:folder.appendingPathComponent(m.preview==1 ? "原版可检索.pdf":"文字排版.pdf"),page:p.page,zoom:m.zoom)
                        .id(r.run)
                }
            }.frame(minWidth:288,maxWidth:.infinity,maxHeight:.infinity)
        }.background(Color.primary.opacity(0.035))
    }
    var actions:some View{
        HStack{
            Text(m.l("第 \(r.attempt) 次","Run \(r.attempt)")+" · \(p.characters) "+m.l("字符","chars")+(r.accepted ? m.l(" · 已确认"," · Accepted"):""))
                .font(.caption).foregroundStyle(.secondary)
            Spacer()
            Button(m.l("复制本页","Copy page")){
                NSPasteboard.general.clearContents();NSPasteboard.general.setString(text,forType:.string)
            }
            Button(m.l("校订文字与位置","Edit layout")){m.edits.begin(p);m.edit=true}
            if j.flag{
                Button(m.l("整份确认保留","Accept file")){
                    m.submit(j.pdf,op:"accept",token:r.run)
                }.disabled(m.paused)
            }
            Button(m.l("删除并重识别…","Delete & retry…")){m.confirm(j)}.foregroundStyle(gold)
        }
    }
    var body:some View{
        VStack(alignment:.leading,spacing:12){
            top
            nav
            review
            spread
            Divider()
            actions
        }.padding(15)
    }
}
struct Editable:Identifiable {
    let id:UUID
    let index:Int
    var b:Box
}
@MainActor final class EditorState:ObservableObject {
    @Published var lines=[Editable]()
    @Published var focus=0
    func begin(_ p:Page){
        lines=p.boxes.enumerated().map{Editable(id:UUID(),index:$0.offset,b:$0.element)}
        focus=lines.firstIndex{$0.b.alternative != nil} ?? 0
        if lines.isEmpty{insert()}
    }
    func insert(){
        var b=Box(x:0.15,y:0.16,w:0.70,h:0.03,t:"",role:"body",c:1,row:0)
        if lines.indices.contains(focus){let a=lines[focus].b;b.x=a.x;b.y=min(0.96,a.y+a.h*1.3);b.w=a.w;b.h=min(a.h,1-b.y)}
        lines.append(Editable(id:UUID(),index:-1,b:b));focus=lines.count-1
    }
}
struct Correction:View {
    @ObservedObject var m:Model
    let j:Job
    let r:Report
    let p:Page
    var body:some View{LineControls(m:m,e:m.edits,j:j,r:r,p:p)}
}
struct LineControls:View {
    @ObservedObject var m:Model
    @ObservedObject var e:EditorState
    let j:Job
    let r:Report
    let p:Page
    func save(){
        var arr=[[String:Any]]()
        for line in e.lines where !line.b.t.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty{
            let b=line.b
            arr.append(["index":line.index,"x":b.x,"y":b.y,"w":min(b.w,1-b.x),"h":min(b.h,1-b.y),"t":b.t,"role":b.role])
        }
        if arr.isEmpty{return}
        m.edit=false;m.filter=false
        if m.paused{m.pause()}
        m.submit(j.pdf,op:"edit",token:r.run,change:["page":p.page,"lines":arr])
    }
    func axis(_ name:String,_ value:Binding<Double>,_ range:ClosedRange<Double>)->some View{
        HStack{
            Text(name).frame(width:46,alignment:.leading)
            Slider(value:value,in:range)
            Text(String(format:"%.1f%%",value.wrappedValue*100)).monospacedDigit().frame(width:65,alignment:.trailing)
        }
    }
    var body:some View{
        VStack(spacing:14){
            HStack{Text(m.l("校订第 \(p.page) 页","Review page \(p.page)")).font(.title2.bold());Spacer();Text(m.l("原 PDF 保持不变","Source PDF stays intact")).foregroundStyle(.secondary)}
            HStack(spacing:20){
                FileView(url:j.pdf,page:p.page,zoom:1).frame(width:425)
                VStack(alignment:.leading,spacing:9){
                    List(e.lines.indices,id:\.self,selection:Binding<Int?>(get:{e.focus},set:{if let i=$0{e.focus=i}})){i in
                        Text("\(i+1)  "+e.lines[i].b.t).lineLimit(2).tag(i)
                    }.frame(minHeight:160)
                    if e.lines.indices.contains(e.focus){
                        let b=$e.lines[e.focus].b
                        HStack{
                            Button(m.l("补一行","Add line")){e.insert()}
                            Button(m.l("排除此行","Exclude line")){e.lines[e.focus].b.t=""}
                            Picker("",selection:b.role){
                                Text(m.l("正文","Body")).tag("body")
                                Text(m.l("标题","Heading")).tag("heading")
                                Text(m.l("分栏","Column")).tag("column")
                            }.labelsHidden()
                        }
                        TextField(m.l("空白行不会写入","Empty lines will be skipped"),text:b.t,axis:.vertical).textFieldStyle(.roundedBorder).lineLimit(2...4)
                        if let alt=e.lines[e.focus].b.alternative{Text(m.l("其他读法  ","Alternative  ")+alt).textSelection(.enabled).foregroundStyle(.secondary).lineLimit(3)}
                        axis(m.l("左","Left"),b.x,0...0.98)
                        axis(m.l("上","Top"),b.y,0...0.98)
                        axis(m.l("宽","Width"),b.w,0.005...1)
                        axis(m.l("高","Height"),b.h,0.005...1)
                    }
                }
            }
            HStack{
                Text(m.l("保存将更新本份识别文件，空行自动排除。","Saving updates this result and omits blank lines.")).foregroundStyle(.secondary)
                Spacer()
                Button(m.l("取消","Cancel")){m.edit=false}.keyboardShortcut(.cancelAction)
                Button(m.l("保存并复检","Save & check")){save()}.buttonStyle(.borderedProminent)
                    .disabled(!e.lines.contains{!$0.b.t.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty})
            }
        }.padding(20).frame(width:980,height:640)
    }
}
