import Foundation
// Only the generated sample is copied into this isolated directory. Never use production data.
@main struct Tests {
    static func main() throws {
        _ = setMsgSeverity(6)
        let base=URL(fileURLWithPath:".ocr-build/测试样本")
        let root=base.appendingPathComponent(UUID().uuidString)
        try fm.createDirectory(at:root,withIntermediateDirectories:true)
        defer {try? fm.removeItem(at:root)}
        let url=root.appendingPathComponent("测试.pdf")
        let original=base.appendingPathComponent("质检样本.pdf")
        try fm.copyItem(at:original,to:url)
        let f=Files(pdf:url)
        let hash=try fingerprint(url)
        let first=try process(url)
        precondition(first.pages.map{$0.method}.prefix(2)==["PDFKit","Vision"])
        precondition(first.flagged.contains(3) && first.flagged.contains(4))
        let txt=try String(contentsOf:f.text,encoding:.utf8).components(separatedBy:"\n\u{c}\n")
        precondition(txt[0]==txt[1] && txt[0].contains("Article 12"))
        let cached=try process(url)
        precondition(cached.run==first.run)
        let saved=try f.accept(first.run)
        precondition(!saved.needsReview && saved.accepted)
        let other=f.dir.appendingPathComponent("用户笔记.txt")
        try Data("test".utf8).write(to:other)
        var deleted=false
        let second=try process(url,replacing:saved.run){i,_ in
            if i==1 {deleted = !fm.fileExists(atPath:f.text.path) && !fm.fileExists(atPath:f.json.path)}
        }
        let after=try fingerprint(url)
        precondition(deleted && after==hash && fm.fileExists(atPath:other.path))
        precondition(second.run != first.run && second.attempt==2 && second.needsReview)
        do {
            _ = try process(url,replacing:first.run)
            fatalError("stale approval must not work")
        } catch is Problem {}
        try Data("edited".utf8).write(to:f.text)
        do {
            _ = try process(url,replacing:second.run)
            fatalError("edits should remain intact")
        } catch is Problem {}
        for bad in ["锟斤拷","abc�文字","□□□□","????","ä¸­","aaaaaaa","\u{e001}"] {
            precondition(!quality("这是一个包含一些正常文字的样本。"+bad,lang:"auto").isEmpty)
        }
        print("PASS mixed, known text, garbage, blank, cache, accept, delete before retry, preserve original, changed-file protection")
    }
}
