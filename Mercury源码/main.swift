import AppKit
import SwiftUI

func tapAction(){DispatchQueue.main.async{(NSApp.delegate as? MercuryDelegate)?.model.trigger(false)}}
func keyAction(){DispatchQueue.main.async{(NSApp.delegate as? MercuryDelegate)?.model.trigger(true)}}
@MainActor final class MercuryDelegate:NSObject,NSApplicationDelegate,NSWindowDelegate {
    var model=Model()
    var window:NSWindow!
    var status:NSStatusItem!
    var observation:Any?
    func applicationWillFinishLaunching(_ notification:Notification) {
        let w=NSWindow(contentRect:NSRect(x:0,y:0,width:1300,height:820),styleMask:[.titled,.closable,.miniaturizable,.resizable],backing:.buffered,defer:false)
        w.title="Mercury";w.isReleasedWhenClosed=false;w.delegate=self
        window=w;model.window=w
        model.devices=Int(startTrackpad(tapAction))
        model.tap=model.devices>0
        model.shortcut=startShortcut(keyAction)==0
        w.contentView=NSHostingView(rootView:MainView(m:model))
        if let area=NSScreen.main?.visibleFrame {w.setContentSize(NSSize(width:min(1320,area.width-18),height:min(855,area.height-50)))}
        w.center()
        status=NSStatusBar.system.statusItem(withLength:NSStatusItem.squareLength)
        let mini=NSApp.applicationIconImage.copy() as! NSImage
        mini.size=NSSize(width:21,height:21)
        status.button?.image=mini;status.button?.toolTip="Mercury"
        status.button?.target=self;status.button?.action = #selector(show)
        menus()
        observation=model.$english.sink{_ in DispatchQueue.main.async{self.menus()}}
    }
    func menus(){
        let menu=NSMenu(),app=NSMenu(),file=NSMenu(),edit=NSMenu()
        menu.addItem(withTitle:"Mercury",action:nil,keyEquivalent:"").submenu=app
        app.addItem(withTitle:model.l("关于 Mercury","About Mercury"),action:#selector(NSApplication.orderFrontStandardAboutPanel(_:)),keyEquivalent:"")
        app.addItem(withTitle:model.l("显示窗口","Show window"),action:#selector(show),keyEquivalent:"0").target=self
        app.addItem(withTitle:model.l("隐藏 Mercury","Hide Mercury"),action:#selector(NSApplication.hide(_:)),keyEquivalent:"h")
        app.addItem(withTitle:model.l("退出 Mercury","Quit Mercury"),action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        menu.addItem(withTitle:model.l("文件","File"),action:nil,keyEquivalent:"").submenu=file
        file.addItem(withTitle:model.l("网页采集","Web capture"),action:#selector(web),keyEquivalent:"1").target=self
        file.addItem(withTitle:model.l("文档识读","Document OCR"),action:#selector(docs),keyEquivalent:"2").target=self
        file.addItem(withTitle:model.l("数据入库","MySQL"),action:#selector(store),keyEquivalent:"3").target=self
        file.addItem(withTitle:model.l("打开 PDF…","Open PDF…"),action:#selector(pick),keyEquivalent:"o").target=self
        file.addItem(withTitle:model.l("关闭窗口","Close window"),action:#selector(NSWindow.performClose(_:)),keyEquivalent:"w")
        menu.addItem(withTitle:model.l("编辑","Edit"),action:nil,keyEquivalent:"").submenu=edit
        for (cn,en,sel,key) in [("撤销","Undo","undo:","z"),("剪切","Cut","cut:","x"),("复制","Copy","copy:","c"),("粘贴","Paste","paste:","v"),("全选","Select all","selectAll:","a")]{
            edit.addItem(withTitle:model.l(cn,en),action:NSSelectorFromString(sel),keyEquivalent:key)
        }
        NSApp.mainMenu=menu
    }
    @objc func web(){model.tab=0;show()}
    @objc func docs(){model.tab=1;show()}
    @objc func store(){model.tab=2;show()}
    @objc func pick(){model.pick()}
    @objc func show(){model.show()}
    func applicationDidFinishLaunching(_ notification:Notification){show();model.connectOnLaunch()}
    func application(_ application:NSApplication,open urls:[URL]){
        let docs=urls.filter{$0.pathExtension != "mercurybatch"}
        if !docs.isEmpty{model.add(docs);show()}
        for u in urls where u.pathExtension=="mercurybatch" && u.lastPathComponent=="采集完成.mercurybatch" {
            model.queueProposal(u.deletingLastPathComponent())
        }
    }
    func applicationShouldHandleReopen(_ sender:NSApplication,hasVisibleWindows:Bool)->Bool {show();return true}
    func applicationShouldTerminate(_ sender:NSApplication)->NSApplication.TerminateReply{
        if model.busyCount>0 || model.loading || model.edit || model.storeWorking {
            let a=NSAlert()
            a.messageText=model.l("Mercury 还有正在处理的任务或未保存的校订。","Tasks or corrections are still in progress.")
            a.informativeText=model.l("请先保存或取消校订，并等待队列结束再退出。窗口可关闭到菜单栏。","Complete edits and wait for the queue to finish. You can close the window to the menu bar.")
            a.runModal()
            return .terminateCancel
        }
        model.apiProcess?.terminate()
        return .terminateNow
    }
}
if CommandLine.arguments.dropFirst().first=="--batch" {
    var failures=0
    var urls=[URL]()
    for arg in CommandLine.arguments.dropFirst(2){
        let path=URL(fileURLWithPath:arg)
        if path.hasDirectoryPath{urls+=((try? fm.contentsOfDirectory(at:path,includingPropertiesForKeys:nil)) ?? []).filter{$0.pathExtension.lowercased()=="pdf"}}
        else{urls.append(path)}
    }
    for url in urls{
        do{
            let result=try core(["op":"read","pdf":url.path,"language":detectLanguage(url)])
            print(result.folder ?? "")
        }catch{failures+=1;print(error.localizedDescription)}
    }
    exit(urls.isEmpty ? 2:failures==0 ? 0:1)
}
MainActor.assumeIsolated{
    let app=NSApplication.shared
    let delegate=MercuryDelegate()
    app.setActivationPolicy(.regular)
    app.delegate=delegate
    withExtendedLifetime(delegate){app.run()}
}
