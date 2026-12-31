import SwiftUI
import AppKit

@MainActor final class AppDelegate: NSObject,NSApplicationDelegate,NSWindowDelegate {
    let desk=Desk()
    var window:NSWindow!
    func applicationWillFinishLaunching(_ notification: Notification) {
        let menu=NSMenu()
        let file=NSMenu()
        let main=NSMenu()
        let edit=NSMenu()
        let top=menu.addItem(withTitle:"纸页 OCR",action:nil,keyEquivalent:"")
        top.submenu=main
        main.addItem(withTitle:"关于纸页 OCR",action:#selector(NSApplication.orderFrontStandardAboutPanel(_:)),keyEquivalent:"")
        main.addItem(withTitle:"隐藏纸页 OCR",action:#selector(NSApplication.hide(_:)),keyEquivalent:"h")
        main.addItem(withTitle:"退出纸页 OCR",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        menu.addItem(withTitle:"文件",action:nil,keyEquivalent:"").submenu=file
        file.addItem(withTitle:"添加文件…",action:#selector(choose),keyEquivalent:"o").target=self
        file.addItem(withTitle:"关闭窗口",action:#selector(NSWindow.performClose(_:)),keyEquivalent:"w")
        menu.addItem(withTitle:"编辑",action:nil,keyEquivalent:"").submenu=edit
        for (n,s,k) in [("剪切","cut:","x"),("复制","copy:","c"),("粘贴","paste:","v"),("全选","selectAll:","a")] {
            edit.addItem(withTitle:n,action:NSSelectorFromString(s),keyEquivalent:k)
        }
        NSApp.mainMenu=menu
        window=NSWindow(contentRect:NSRect(x:0,y:0,width:1260,height:790),
                        styleMask:[.titled,.closable,.miniaturizable,.resizable],backing:.buffered,defer:false)
        window.title="纸页 OCR"
        window.isReleasedWhenClosed=false
        window.delegate=self
        desk.window=window
        window.contentView=NSHostingView(rootView:DeskView(desk:desk))
        if let area=NSScreen.main?.visibleFrame {
            window.setContentSize(NSSize(width:min(1260,area.width-36),height:min(790,area.height-56)))
        }
        window.center()
    }
    @objc func choose(){desk.choose()}
    func applicationDidFinishLaunching(_ notification:Notification){
        window.makeKeyAndOrderFront(nil)
        if desk.jobs.isEmpty {NSApp.activate(ignoringOtherApps:true)}
    }
    func application(_ application:NSApplication,open urls:[URL]) {
        desk.add(urls)
        if !window.isVisible {window.orderFront(nil)}
    }
    func applicationShouldHandleReopen(_ sender:NSApplication,hasVisibleWindows:Bool)->Bool {
        window.makeKeyAndOrderFront(nil)
        return true
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool {desk.remaining==0}
    func applicationShouldTerminate(_ sender:NSApplication)->NSApplication.TerminateReply {
        if desk.remaining==0 {return .terminateNow}
        let dialog=NSAlert()
        dialog.messageText="还有 \(desk.remaining) 份文件未处理完成"
        dialog.informativeText="退出会停止本次队列。已保存的结果会保留，稍后重新导入同一文件夹可以继续。"
        dialog.addButton(withTitle:"继续处理")
        dialog.addButton(withTitle:"退出")
        return dialog.runModal() == .alertSecondButtonReturn ? .terminateNow:.terminateCancel
    }
}
_ = setMsgSeverity(6)
if CommandLine.arguments.dropFirst().first=="--batch" {
    exit(batch(Array(CommandLine.arguments.dropFirst(2))))
}
MainActor.assumeIsolated {
let application=NSApplication.shared
let delegate=AppDelegate()
application.setActivationPolicy(.regular)
application.delegate=delegate
withExtendedLifetime(delegate) {application.run()}
}
