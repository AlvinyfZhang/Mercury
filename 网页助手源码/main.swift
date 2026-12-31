import AppKit

let root=Bundle.main.bundleURL.deletingLastPathComponent()
let browsers=[
 "com.apple.Safari":"Safari","com.apple.SafariTechnologyPreview":"Safari Technology Preview",
 "com.google.Chrome":"Google Chrome","com.microsoft.edgemac":"Microsoft Edge",
 "com.brave.Browser":"Brave Browser","com.vivaldi.Vivaldi":"Vivaldi","org.chromium.Chromium":"Chromium"]
let modeKeys=["auto","dynamic-list","feed","site","single","whole","list","data"]
let modes=["自动判断 · 连续翻页","动态列表及详情","滚动与翻页正文","同站链接 · 最多两层","仅当前页正文 · 静态","仅当前页整页 · 静态","静态列表 · 最多 10 页","JSON / RSS / XML / CSV"]
func gesture(){ DispatchQueue.main.async { assistant.trigger(false) } }
func hotkey(){ DispatchQueue.main.async { assistant.trigger(true) } }

struct Plan:Decodable {
    let target:String
    let choice:String
    let why:String
    let how:String
    let alternatives:[String]
}
struct Analysis:Decodable {
    let plan:Plan
    let config:String
    let output:String
    let title:String
    let samples:[String]
    let warnings:[String]
    let pages:Int
    let count:Int
    let kind:String
    let rule:String
}
final class Assistant:NSObject,NSApplicationDelegate,NSWindowDelegate,NSTextFieldDelegate {
    var win:NSWindow!
    var bar:NSStatusItem!
    var body:NSView!
    var url=NSTextField(), mode=NSPopUpButton(), amount=NSPopUpButton()
    var pdf=NSButton(), triggerToggle=NSButton()
    var preview=NSTextView()
    var message=NSTextField(labelWithString:"")
    var start=NSButton(),configButton=NSButton(),folder=NSButton(),analyzeButton=NSButton(),stop=NSButton()
    var analysis:Analysis?
    var process:Process?
    var stopping=false
    var status=""
    var last=Date.distantPast
    var working:Bool { process != nil }
    let teal=NSColor(calibratedRed:0.03,green:0.47,blue:0.43,alpha:1)

    @discardableResult func put<T:NSView>(_ v:T,_ x:Int,_ y:Int,_ w:Int,_ h:Int)->T {
        v.frame=NSRect(x:x,y:y,width:w,height:h)
        body.addSubview(v);return v
    }
    func label(_ s:String,_ x:Int,_ y:Int,_ w:Int,_ size:CGFloat=13,_ bold:Bool=false){
        let v=NSTextField(labelWithString:s)
        v.font = .systemFont(ofSize:size,weight:bold ? .semibold : .regular)
        v.textColor=bold ? .labelColor : .secondaryLabelColor
        put(v,x,y,w,Int(size)+9)
    }
    func button(_ s:String,_ which:Selector,_ x:Int,_ y:Int,_ w:Int)->NSButton{
        let b=NSButton(title:s,target:self,action:which)
        b.controlSize = .large
        b.bezelStyle = .rounded
        return put(b,x,y,w,36)
    }
    func applicationDidFinishLaunching(_ notification:Notification){
        let main=NSMenu()
        let app=NSMenu()
        main.addItem(withTitle:"网页采集助手",action:nil,keyEquivalent:"").submenu=app
        app.addItem(withTitle:"显示窗口",action:#selector(show),keyEquivalent:"0").target=self
        app.addItem(withTitle:"隐藏",action:#selector(NSApplication.hide(_:)),keyEquivalent:"h")
        app.addItem(withTitle:"退出网页采集助手",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        let edit=NSMenu()
        main.addItem(withTitle:"编辑",action:nil,keyEquivalent:"").submenu=edit
        for (t,a,k) in [("撤销","undo:","z"),("剪切","cut:","x"),("复制","copy:","c"),("粘贴","paste:","v"),("全选","selectAll:","a")]{
            edit.addItem(withTitle:t,action:NSSelectorFromString(a),keyEquivalent:k)
        }
        NSApp.mainMenu=main
        win=NSWindow(contentRect:NSRect(x:0,y:0,width:790,height:610),
            styleMask:[.titled,.closable,.miniaturizable],backing:.buffered,defer:false)
        win.title="网页采集助手"
        win.isReleasedWhenClosed=false
        win.delegate=self
        body=win.contentView!
        let n=startTrackpad(gesture)
        let key=startShortcut(hotkey)
        status=(n>0 ? "已接入触控板":"未接入触控板，可粘贴网址") + (key==0 ? "   ·   快捷键  ⌘ ⇧ ⌥ G":"   ·   快捷键不可用")
        let icon = Bundle.main.url(forResource:"WebCollector",withExtension:"icns")
            .flatMap { NSImage(contentsOf:$0) } ?? NSApp.applicationIconImage!
        let badge=NSImageView(image:icon)
        badge.imageScaling = .scaleProportionallyUpOrDown
        put(badge,20,517,66,66)
        label("网页采集助手",94,550,300,23,true)
        triggerToggle=NSButton(checkboxWithTitle:"启用四指轻点",target:self,action:#selector(toggle))
        triggerToggle.state=n>0 ? .on : .off
        triggerToggle.isEnabled=n>0
        put(triggerToggle,629,553,140,26)
        label(status+"   ·   切到浏览器触发，或在这里粘贴公开网址。",95,520,670)
        url.placeholderString="https://…"
        url.controlSize = .large
        url.delegate=self
        url.target=self;url.action = #selector(analyze)
        url.bezelStyle = .roundedBezel
        put(url,26,470,599,36)
        analyzeButton=button("生成配置",#selector(analyze),637,470,130)
        label("采集方式",27,431,210,13,true)
        label("条数上限",305,431,150,13,true)
        mode.addItems(withTitles:modes)
        mode.target=self;mode.action = #selector(clear)
        mode.controlSize = .large
        put(mode,22,394,260,36)
        amount.addItems(withTitles:["全部可达内容","先试 5 条","前 100 条","前 500 条","前 1000 条"])
        amount.controlSize = .large
        put(amount,299,394,177,36)
        pdf=NSButton(checkboxWithTitle:"下载同站 PDF 并自动 OCR",target:self,action:#selector(clear))
        pdf.state = .on
        put(pdf,502,398,262,30)
        label("采集建议与内容预览",27,350,240,14,true)
        configButton=button("定位配置",#selector(locate),647,344,120)
        let box=NSScrollView()
        box.hasVerticalScroller=true;box.borderType = .bezelBorder
        put(box,26,123,738,211)
        preview=NSTextView(frame:NSRect(x:0,y:0,width:box.contentSize.width,height:box.contentSize.height))
        preview.isEditable=false;preview.isSelectable=true
        preview.isHorizontallyResizable=false;preview.isVerticallyResizable=true
        preview.autoresizingMask=[.width]
        preview.textContainer?.widthTracksTextView=true
        preview.textContainerInset=NSSize(width:12,height:11)
        preview.font = .systemFont(ofSize:14)
        box.documentView=preview
        message.lineBreakMode = .byTruncatingTail
        message.font = .systemFont(ofSize:13,weight:.medium)
        put(message,26,83,738,26)
        folder=button("查看结果",#selector(reveal),20,26,124)
        stop=button("停止",#selector(cancel),517,26,95)
        start=button("开始采集",#selector(collect),620,26,149)
        start.bezelColor=teal
        label("关闭窗口后仍可使用手势。按 ⌘Q 完全退出。",154,31,368,12)
        bar=NSStatusBar.system.statusItem(withLength:NSStatusItem.squareLength)
        let mini=icon.copy() as! NSImage
        mini.size=NSSize(width:20,height:20)
        mini.accessibilityDescription="网页采集助手"
        bar.button?.image=mini
        bar.button?.toolTip="网页采集助手"
        bar.button?.target=self;bar.button?.action = #selector(show)
        win.center()
        clear()
        show()
    }
    @objc func show(){NSApp.activate(ignoringOtherApps:true);win.makeKeyAndOrderFront(nil)}
    func applicationShouldHandleReopen(_ sender:NSApplication,hasVisibleWindows:Bool)->Bool{show();return true}
    @objc func toggle(){message.stringValue=triggerToggle.state == .on ? "四指轻点已启用":"手势已暂停，仍可使用快捷键"}
    func trigger(_ key:Bool){
        if working || (!key && triggerToggle.state != .on) || Date().timeIntervalSince(last)<1 {return}
        guard let id=NSWorkspace.shared.frontmostApplication?.bundleIdentifier,let name=browsers[id] else {
            if key {show();message.stringValue="请将浏览器切到前台，或者在地址框粘贴公开网址。"}
            return
        }
        last=Date()
        let query=id.hasPrefix("com.apple.Safari") ? "URL of current tab of front window":"URL of active tab of front window"
        var error:NSDictionary?
        let script=NSAppleScript(source:"tell application id \"\(id)\" to return \(query)")
        let current=script?.executeAndReturnError(&error).stringValue
        show()
        guard let link=current,link.lowercased().hasPrefix("https://") else {
            clear()
            message.stringValue="未取得 \(name) 的 HTTPS 网址。可粘贴网址，或检查系统设置里的“自动化”授权。"
            return
        }
        url.stringValue=link
        mode.selectItem(at:0)
        analyze()
    }
    func controls() {
        for field in [mode,amount,url,pdf,analyzeButton] as [NSControl] {field.isEnabled = !working}
        start.isEnabled=analysis != nil && !working
        stop.isEnabled=working
        configButton.isEnabled=analysis != nil && !working
        folder.isEnabled=analysis.map{FileManager.default.fileExists(atPath:$0.output)} ?? false
    }
    func display(_ text:String){
        preview.string=text
        preview.scrollToBeginningOfDocument(nil)
    }
    @objc func clear(){
        analysis=nil
        controls()
        message.stringValue="仅分析公开页面。点击“开始采集”才会批量下载。"
        display("""
        1    在 Safari、Chrome 或 Edge 中打开公开网页，四指同时轻点一次。
        2    核对预览。默认会尝试滚动、加载更多、下一页和纯数字页码。
        3    选择条数并开始。首次访问陌生网站，建议先试 5 条。

        动态模式使用独立浏览器。网站需要验证时，请在浏览器里操作。
        “全部可达内容”受页面结构、访问权限与安全上限限制，结果中会显示停止原因。
        """)
    }
    func controlTextDidChange(_ obj:Notification){if !working {mode.selectItem(at:0);clear()}}
    @objc func analyze(){
        guard !working else{return}
        let link=url.stringValue.trimmingCharacters(in:.whitespacesAndNewlines)
        guard link.hasPrefix("https://") else {message.stringValue="请粘贴以 https:// 开头的公开网址。";return}
        clear()
        var args=["auto_config.py","--mode",modeKeys[mode.indexOfSelectedItem]]
        if pdf.state == .off {args.append("--no-pdf")}
        run(args,link)
    }
    @objc func collect(){
        guard !working,let a=analysis else {return}
        let limit=[0,5,100,500,1000][amount.indexOfSelectedItem]
        var args=["public_crawler.py","--config",a.config]
        args += limit==0 ? ["--all"]:["--limit",String(limit)]
        if !a.config.hasSuffix("/treaty.json"){args.append("--refresh")}
        run(args,nil)
    }
    @objc func cancel(){
        stopping=true
        process?.interrupt()
        message.stringValue="正在停止，已写入磁盘的文件保留。"
    }
    @objc func locate(){
        if let a=analysis{NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath:a.config)])}
    }
    @objc func reveal(){if let a=analysis{NSWorkspace.shared.open(URL(fileURLWithPath:a.output))}}
    func run(_ args:[String],_ input:String?){
        let p=Process()
        p.currentDirectoryURL=root
        p.executableURL=root.appendingPathComponent(".venv/bin/python")
        p.arguments=["-u"]+args
        let pipe=Pipe(),source=Pipe()
        p.standardOutput=pipe;p.standardError=pipe;p.standardInput=source
        let analyzing=input != nil
        self.process=p
        stopping=false
        controls()
        message.stringValue=analyzing ? "正在分析页面和分页结构…":"正在采集，遇到验证请查看浏览器窗口。"
        display(analyzing ? "正在生成配置，请稍候。":"采集任务已开始。")
        do {try p.run()}catch{
            self.process=nil
            message.stringValue="启动失败，请把应用放回爬虫脚本文件夹。"
            display(error.localizedDescription); controls();return
        }
        if let input {source.fileHandleForWriting.write(Data((input+"\n").utf8))}
        try? source.fileHandleForWriting.close()
        DispatchQueue.global(qos:.userInitiated).async{
            var output=Data()
            while true {
                let piece=pipe.fileHandleForReading.availableData
                if piece.isEmpty {break}
                output.append(piece)
                if output.count>128000 {output=Data(output.suffix(64000))}
                let current=String(decoding:output.suffix(5000),as:UTF8.self)
                DispatchQueue.main.async {
                    if !analyzing || current.contains("需要验证") {self.display(current);self.preview.scrollToEndOfDocument(nil)}
                }
            }
            p.waitUntilExit()
            let log=String(decoding:output,as:UTF8.self)
            DispatchQueue.main.async {
                self.process=nil
                defer {self.controls()}
                if self.stopping {self.message.stringValue="任务已停止。";return}
                if analyzing,let line=log.split(separator:"\n").last {
                    let data=Data(line.utf8)
                    if let info=try? JSONDecoder().decode(Analysis.self,from:data){
                        self.analysis=info
                        let range=info.pages>0 ? "页数 \(info.pages)":"自动滚动或翻页，按停止条件结束"
                        let plan=info.plan
                        let head=["推测目标　"+plan.target,"推荐方式　"+plan.choice,"推荐理由　"+plan.why,"执行步骤　"+plan.how]
                        let alternatives=["","其他选择（在上方切换采集方式后重新生成）"]+plan.alternatives
                        let detail=["",info.title,info.kind+"   ·   "+range]+info.samples
                        self.display((head+alternatives+detail+info.warnings+["","配置文件　"+info.config]).joined(separator:"\n"))
                        self.message.stringValue="已配置「"+info.kind+"」。核对建议和样例，再点击“开始采集”。"
                        return
                    }
                    if let failure=try? JSONDecoder().decode([String:String].self,from:data),let e=failure["error"]{
                        self.display(e)
                    }else{self.display(log)}
                }
                self.message.stringValue=p.terminationStatus==0 ? "本次采集结束，请核对统计与停止原因。":"任务未全部完成，请检查提示或失败清单。"
            }
        }
    }
    func applicationShouldTerminate(_ sender:NSApplication)->NSApplication.TerminateReply{
        if working {cancel();return .terminateCancel}
        return .terminateNow
    }
}
let application=NSApplication.shared
let assistant=Assistant()
application.setActivationPolicy(.regular)
application.delegate=assistant
application.run()
