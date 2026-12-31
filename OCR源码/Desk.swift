import SwiftUI
import UniformTypeIdentifiers
import PDFKit

private let ink = Color(nsColor:NSColor(name:nil,dynamicProvider:{ a in
    a.bestMatch(from:[.darkAqua,.aqua]) == .darkAqua
    ? NSColor(red:0.23,green:0.78,blue:0.69,alpha:1) : NSColor(red:0.05,green:0.42,blue:0.40,alpha:1)
}))
private let amber = Color(red:0.79,green:0.41,blue:0.04)

struct Job: Identifiable {
    let url: URL
    var id: String {url.path}
    var progress = "等待处理"
    var result: Report?
    var error: String?
    var busy: Bool {result==nil && error==nil}
    var flagged: Bool {result?.needsReview==true || error != nil}
    var name: String {
        url.deletingPathExtension().lastPathComponent.replacingOccurrences(of:"_[a-f0-9]{24}$",with:"",options:.regularExpression)
    }
    var status: String {
        if error != nil {return "处理失败"}
        guard let report=result else {return progress}
        if report.accepted {return "已确认保留"}
        return flagged ? "\(report.flagged.count) 页待复核" : "未发现明显异常"
    }
}

@MainActor final class Desk: ObservableObject {
    @Published var jobs = [Job]()
    @Published var selected: String?
    @Published var search = ""
    @Published var onlyIssues = false
    @Published var page = 1
    @Published var content = [String]()
    @Published var language = "auto"
    @Published var paused = false
    @Published var zoom:CGFloat = 16
    @Published var notice = ""
    weak var window:NSWindow?
    let queue = OperationQueue()
    private var alerted = false
    var active: Job? {jobs.first{$0.id==selected}}
    var pending: Int {jobs.filter{$0.flagged}.count}
    var remaining: Int {jobs.filter{$0.busy}.count}
    var filtered: [Job] {jobs.filter{(!onlyIssues || $0.flagged) && (search.isEmpty || $0.name.localizedCaseInsensitiveContains(search))}}
    init(){
        queue.maxConcurrentOperationCount = 3
        queue.qualityOfService = .userInitiated
    }
    func choose(){
        let panel=NSOpenPanel()
        panel.canChooseDirectories=true
        panel.canChooseFiles=true
        panel.allowedContentTypes=[.pdf]
        panel.allowsMultipleSelection=true
        panel.prompt="加入识别"
        panel.message="选择 PDF 或包含 PDF 的文件夹。结果保存在原件旁的「OCR结果」中。"
        if panel.runModal() == .OK {add(panel.urls)}
    }
    func add(_ urls:[URL]){
        let targets=inputPDFs(urls)
        if targets.isEmpty {notice="所选位置没有找到 PDF。请选择直接存放 PDF 的文件夹。";return}
        notice=""
        if remaining==0 && pending==0 {alerted=false}
        var known=Dictionary(uniqueKeysWithValues:jobs.enumerated().map{($1.id,$0)})
        for url in targets {
            if let index=known[url.path] {
                if jobs[index].busy {continue}
                jobs[index]=Job(url:url)
            } else {
                known[url.path]=jobs.count
                jobs.append(Job(url:url))
            }
            submit(url)
        }
        if selected==nil || targets.count==1 && remaining==1 && pending==0 {
            select(targets[0].path)
        }
    }
    func select(_ id:String?){
        selected=id
        content=[]
        page=1
        guard let job=active, let r=job.result else {return}
        page=r.flagged.first ?? 1
        do {
            let data=try Data(contentsOf:Files(pdf:job.url).text)
            guard sha(data)==r.textSHA256 else {throw Problem("正文已更改，请重新导入。")}
            content=String(decoding:data,as:UTF8.self).components(separatedBy:"\n\u{c}\n")
        } catch {notice=error.localizedDescription}
    }
    func submit(_ url:URL, replacing: String?=nil, language:String?=nil){
        let code=language ?? (detectLanguage(url) == "auto" ? self.language : "auto")
        let work=BlockOperation { [weak self] in
            do {
                let r=try process(url,language:code,replacing:replacing) {i,total in
                    DispatchQueue.main.async { [weak self] in
                        guard let self,let k=self.jobs.firstIndex(where:{$0.url==url}) else {return}
                        self.jobs[k].progress="正在处理  \(i) / \(total) 页"
                    }
                }
                DispatchQueue.main.async { [weak self] in self?.finish(url,r,nil) }
            } catch {
                DispatchQueue.main.async { [weak self] in self?.finish(url,nil,error.localizedDescription) }
            }
        }
        if replacing != nil {work.queuePriority = .veryHigh}
        queue.addOperation(work)
    }
    func finish(_ url:URL,_ r:Report?,_ error:String?){
        guard let k=jobs.firstIndex(where:{$0.url==url}) else {return}
        jobs[k].result=r
        jobs[k].error=error
        if selected==url.path {select(selected)}
        if jobs[k].flagged && !alerted {
            alerted=true
            search=""
            select(url.path)
            NSApp.activate(ignoringOtherApps:true)
            window?.makeKeyAndOrderFront(nil)
            NSApp.requestUserAttention(.informationalRequest)
        }
        NSApp.dockTile.badgeLabel=pending>0 ? String(pending) : nil
        if pending==0 {alerted=false}
    }
    func accept(_ job:Job){
        guard let r=job.result,let k=jobs.firstIndex(where:{$0.id==job.id}) else {return}
        do {
            jobs[k].result=try Files(pdf:job.url).accept(r.run)
            NSApp.dockTile.badgeLabel=pending>0 ? String(pending) : nil
            if pending==0 {alerted=false}
            if let next=jobs.first(where:{$0.flagged}) {search="";select(next.id)}
            else {onlyIssues=false}
        } catch {notice=error.localizedDescription}
    }
    func confirm(_ job:Job){
        guard let report=job.result else {return}
        let dialog=NSAlert()
        dialog.alertStyle = .warning
        dialog.messageText="确认有误，删除本次结果并重新识别？"
        dialog.informativeText=job.url.lastPathComponent+"\n\n将直接删除这份 PDF 的整份正文和质检报告，再从原件重新识别全部 \(report.pages.count) 页。原始 PDF 和其他文件保留。此操作无法撤销。"
        let picker=NSPopUpButton(frame:NSRect(x:0,y:0,width:260,height:28))
        picker.addItems(withTitles:languages.map{$0.1})
        picker.selectItem(at:languages.firstIndex{$0.0==report.language} ?? 0)
        dialog.accessoryView=picker
        dialog.addButton(withTitle:"取消")
        dialog.addButton(withTitle:"删除结果并重识别").hasDestructiveAction=true
        guard dialog.runModal() == .alertSecondButtonReturn,
              let k=jobs.firstIndex(where:{$0.url==job.url}),jobs[k].result?.run==report.run else {return}
        content=[]
        onlyIssues=false
        jobs[k]=Job(url:job.url,progress:"等待重新识别")
        select(job.id)
        if paused {pause()}
        if pending==0 {alerted=false}
        submit(job.url,replacing:report.run,language:languages[picker.indexOfSelectedItem].0)
    }
    func pause(){paused.toggle();queue.isSuspended=paused}
}

// A page-specific preview never changes page independently of the text pane.
struct PagePreview: NSViewRepresentable {
    let url: URL
    let page: Int
    final class Canvas: NSImageView {
        var token = ""
    }
    func makeNSView(context:Context)->Canvas {
        let view=Canvas()
        view.imageScaling = .scaleProportionallyUpOrDown
        view.setContentCompressionResistancePriority(.defaultLow, for:.horizontal)
        view.setContentCompressionResistancePriority(.defaultLow, for:.vertical)
        view.setContentHuggingPriority(.defaultLow,for:.horizontal)
        view.setContentHuggingPriority(.defaultLow,for:.vertical)
        return view
    }
    func updateNSView(_ v:Canvas,context:Context) {
        let key=url.path+"#"+String(page)
        if key==v.token { return }
        v.token=key
        v.image=nil
        DispatchQueue.global(qos:.userInitiated).async { [v] in
            guard let doc=PDFDocument(url:url),let p=doc.page(at:page-1) else {return}
            let b=p.bounds(for:.cropBox)
            let size=CGSize(width:1800*b.width/max(1,b.width,b.height),height:1800*b.height/max(1,b.width,b.height))
            let image=p.thumbnail(of:size,for:.cropBox)
            DispatchQueue.main.async { [weak v] in
                guard let v, v.token==key else {return}
                v.image=image
            }
        }
    }
}

struct DeskView:View {
    @ObservedObject var desk:Desk
    var body:some View{
        VStack(spacing:0) {
            header
            Divider()
            if !desk.notice.isEmpty {
                HStack{Image(systemName:"info.circle");Text(desk.notice);Spacer();Button("关闭"){desk.notice=""}}
                    .padding(12).background(amber.opacity(0.12))
            }
            HStack(spacing:0){
                sidebar.frame(width:292)
                Divider()
                Group {
                    if let job=desk.active {
                        if let r=job.result {detail(job,r)}
                        else if let error=job.error {
                            VStack(spacing:18) {
                                Image(systemName:"exclamationmark.triangle").font(.largeTitle).foregroundStyle(amber)
                                Text(job.name).font(.headline)
                                Text(error).textSelection(.enabled)
                                Button("重新载入"){desk.add([job.url])}
                            }.padding()
                        } else {
                            VStack(spacing:14) {
                                ProgressView()
                                Text(job.name).font(.headline).lineLimit(3)
                                Text(job.progress).foregroundStyle(.secondary)
                            }.padding()
                        }
                    } else {
                        VStack(spacing:18) {
                            Image(systemName:"doc.text.viewfinder").font(.system(size:55,weight:.light)).foregroundStyle(ink)
                            Text("拖入 PDF 或文件夹").font(.title2.weight(.semibold))
                            Text("逐页提取文字，自动检查乱码与漏识别。\n结果保存在原件旁的「OCR结果」文件夹。")
                                .foregroundStyle(.secondary).multilineTextAlignment(.center).lineSpacing(5)
                            Button("选择本地文件…"){desk.choose()}.buttonStyle(.borderedProminent).controlSize(.large)
                        }
                    }
                }.frame(maxWidth:.infinity,maxHeight:.infinity)
            }
        }.frame(minWidth:1030,minHeight:620).tint(ink)
        .onDrop(of:[UTType.fileURL],isTargeted:nil){providers in
            for item in providers {
                _=item.loadObject(ofClass:URL.self){url,_ in
                    if let url {DispatchQueue.main.async {desk.add([url])}}
                }
            }
            return true
        }
    }
    var header:some View{
        HStack(spacing:15){
            Image(systemName:"doc.text.viewfinder").font(.system(size:26)).foregroundStyle(ink)
            VStack(alignment:.leading,spacing:3){
                Text("纸页 OCR").font(.system(size:17,weight:.bold))
                Text("本机离线识别").font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
            if desk.remaining>0 {
                Text("\(desk.jobs.count-desk.remaining) / \(desk.jobs.count) 份已处理").monospacedDigit()
                Button(desk.paused ? "继续队列":"暂停队列"){desk.pause()}
            }
            Picker("导入语种",selection:$desk.language){
                ForEach(languages,id:\.0){lang in Text(lang.1).tag(lang.0)}
            }.fixedSize().help("用于下一次导入。默认按外交部文件名或自动判断。")
            Button{desk.choose()} label:{Label("添加文件",systemImage:"plus")}
                .buttonStyle(.borderedProminent).controlSize(.large).keyboardShortcut("o",modifiers:.command)
        }.padding(.horizontal,20).padding(.vertical,14)
    }
    var sidebar:some View{
        VStack(spacing:10) {
            TextField("搜索文件名",text:$desk.search).textFieldStyle(.roundedBorder).padding(.horizontal,12)
            Picker("",selection:$desk.onlyIssues){
                Text("全部 \(desk.jobs.count)").tag(false)
                Text("待复核 \(desk.pending)").tag(true)
            }.labelsHidden().pickerStyle(.segmented).padding(.horizontal,12)
             .onChange(of:desk.onlyIssues){_,on in
                if on, desk.active?.flagged != true {desk.select(desk.filtered.first?.id)}
             }
            ScrollViewReader { proxy in
                List(desk.filtered,selection:Binding(get:{desk.selected},set:{desk.select($0)})){j in
                    VStack(alignment:.leading,spacing:7){
                        Text(j.name).lineLimit(3).font(.system(size:13,weight:.medium)).lineSpacing(2)
                        HStack{
                            Image(systemName:j.busy ? "clock":j.flagged ? "exclamationmark.triangle.fill":"checkmark.circle")
                            Text(j.status)
                            Spacer()
                            if let r=j.result {Text("\(r.pages.count) 页")}
                        }.font(.caption).foregroundStyle(desk.selected==j.id ? Color.primary : j.flagged ? amber:j.busy ? Color.secondary:ink)
                    }.padding(.vertical,8).tag(j.id).id(j.id)
                }.listStyle(.sidebar)
                    .onChange(of:desk.selected){_,id in if let id {proxy.scrollTo(id,anchor:.center)}}
            }
        }.padding(.top,14).background(Color(nsColor:.controlBackgroundColor))
    }
    @ViewBuilder func detail(_ job: Job,_ r:Report)->some View {
        let i=max(0,min(desk.page-1,r.pages.count-1))
        if !r.pages.isEmpty {
            let p=r.pages[i]
            let reason = p.warnings.isEmpty ? "当前页未发现明显异常" : p.warnings.joined(separator:"，")
            let summary = (r.accepted ? "已保留  " : "") + String(r.flagged.count) + " 页提示  ·  " + reason
            VStack(alignment:.leading,spacing:12){
                HStack(spacing:12){
                    Text(job.name).font(.headline).lineLimit(2).textSelection(.enabled).help(job.url.path)
                    Spacer()
                    Button("查看结果文件"){NSWorkspace.shared.activateFileViewerSelecting([Files(pdf:job.url).text])}
                }
                HStack(spacing:10){
                    Button{desk.page-=1}label:{Image(systemName:"chevron.left")}.disabled(i==0)
                    Picker("",selection:$desk.page){
                        ForEach(r.pages,id:\.page){n in
                            Text("第 \(n.page) 页"+(n.warnings.isEmpty ? "":"  ⚠")).tag(n.page)
                        }
                    }.labelsHidden().frame(width:114)
                    Text("/ \(r.pages.count)").foregroundStyle(.secondary)
                    Button{desk.page+=1}label:{Image(systemName:"chevron.right")}.disabled(i>=r.pages.count-1)
                    Spacer()
                    Text(p.method+"   ·   \(p.characters) 字符").foregroundStyle(.secondary)
                    if let c=p.confidence {Text("置信度 \(Int(c*100))%").help("引擎给出的估计值，并非正确率")}
                }
                if !r.flagged.isEmpty {
                    HStack{
                        Image(systemName:r.accepted ? "checkmark.circle":"exclamationmark.triangle.fill")
                        Text(summary)
                            .fixedSize(horizontal:false,vertical:true)
                        Spacer()
                        Button("下一处提示"){desk.page=r.flagged.first{$0>desk.page} ?? r.flagged[0]}
                    }.padding(12).background(amber.opacity(0.13),in:RoundedRectangle(cornerRadius:8))
                }
                HSplitView {
                    VStack{
                        HStack{Text("PDF 原页").bold();Spacer();Button("打开原件"){NSWorkspace.shared.open(job.url)}}.padding(.horizontal,8)
                        PagePreview(url:job.url,page:i+1).id(r.run).background(Color.primary.opacity(0.05))
                    }.frame(minWidth:265,maxWidth:.infinity,maxHeight:.infinity)
                    VStack{
                        HStack{Text("提取文字").bold();Spacer()
                            Button("A−"){desk.zoom=max(11,desk.zoom-1)}
                            Button("A+"){desk.zoom=min(28,desk.zoom+1)}
                            Button("复制本页"){
                                if desk.content.indices.contains(i) {
                                    NSPasteboard.general.clearContents()
                                    NSPasteboard.general.setString(desk.content[i],forType:.string)
                                }
                            }
                        }.padding(.horizontal,8)
                        ScrollView {
                            Text(desk.content.indices.contains(i) && !desk.content[i].isEmpty ? desk.content[i] : "本页没有可显示的文字")
                                .font(.system(size:desk.zoom)).lineSpacing(6).textSelection(.enabled)
                                .frame(maxWidth:.infinity,alignment:.leading).padding(16)
                        }.id(job.id+String(i)).background(Color(nsColor:.textBackgroundColor))
                    }.frame(minWidth:265,maxWidth:.infinity,maxHeight:.infinity)
                }
                Divider()
                HStack{
                    Text("第 \(r.attempt) 次  ·  "+String(format:"%.1f 秒",r.seconds)+"  ·  "+job.status).foregroundStyle(.secondary)
                    Spacer()
                    if r.needsReview {Button("本份无误，保留"){desk.accept(job)}.controlSize(.large)}
                    Button("有误，删除并重识别…"){desk.confirm(job)}.controlSize(.large)
                        .buttonStyle(.borderedProminent).tint(r.needsReview ? amber : ink)
                }
            }.padding(17)
        }
    }
}
