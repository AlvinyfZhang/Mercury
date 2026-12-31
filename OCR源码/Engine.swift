import Foundation
import PDFKit
import Vision
import CryptoKit

struct Problem: LocalizedError {
    let errorDescription: String?
    init(_ message: String) { errorDescription = message }
}
let fm = FileManager.default
func sha(_ data: Data) -> String {
    SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
}
func fingerprint(_ url: URL) throws -> String {
    let reader = try FileHandle(forReadingFrom: url)
    defer {try? reader.close()}
    var hash = SHA256()
    while let part = try reader.read(upToCount: 1024*1024), !part.isEmpty { hash.update(data: part) }
    return hash.finalize().map {String(format: "%02x",$0)}.joined()
}
struct PageInfo: Codable {
    let page: Int
    let method: String
    let confidence: Double?
    let characters: Int
    let warnings: [String]
}
struct Report: Codable {
    let run: String
    let source: String
    let sourceSHA256: String
    let textSHA256: String
    let created: String
    let seconds: Double
    let language: String
    let attempt: Int
    let pages: [PageInfo]
    var accepted: Bool
    var flagged: [Int] { pages.filter{!$0.warnings.isEmpty}.map{$0.page} }
    var needsReview: Bool { !accepted && !flagged.isEmpty }
}
struct Files {
    let pdf: URL
    var root: URL {pdf.deletingLastPathComponent().appendingPathComponent("OCR结果",isDirectory:true)}
    var dir: URL {
        var stem = String(pdf.deletingPathExtension().lastPathComponent.prefix(57))
        while stem.utf8.count > 185 { stem.removeLast() }
        return root.appendingPathComponent(stem + "-" + sha(Data(pdf.lastPathComponent.utf8)).prefix(10),isDirectory:true)
    }
    var text: URL {dir.appendingPathComponent("正文.txt")}
    var json: URL {dir.appendingPathComponent("质检.json")}
    func checkPaths() throws {
        for url in [root, dir, text, json] {
            if (try? fm.destinationOfSymbolicLink(atPath: url.path)) != nil {
                throw Problem("输出位置含符号链接，已停止写入。")
            }
        }
    }
    func load() throws -> Report {
        try checkPaths()
        return try JSONDecoder().decode(Report.self,from:Data(contentsOf:json))
    }
    func save(_ r: Report) throws {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted,.sortedKeys,.withoutEscapingSlashes]
        try encoder.encode(r).write(to:json,options:.atomic)
    }
    func locked<T>(_ block: () throws -> T) throws -> T {
        let lock = try FileHandle(forReadingFrom: pdf)
        defer {try? lock.close()}
        guard flock(lock.fileDescriptor, LOCK_EX | LOCK_NB)==0 else {throw Problem("此 PDF 正在由另一个任务处理。")}
        defer {flock(lock.fileDescriptor,LOCK_UN)}
        try checkPaths()
        return try block()
    }
    func checked(_ run: String) throws -> Report {
        let previous = try load()
        guard previous.run == run, previous.sourceSHA256 == (try fingerprint(pdf)),
              previous.textSHA256 == (try fingerprint(text)) else {
            throw Problem("原件或结果已变动，请重新导入并核对，未删除。")
        }
        return previous
    }
    func accept(_ run: String) throws -> Report {
        try locked {
            var previous = try checked(run)
            previous.accepted = true
            try save(previous)
            return previous
        }
    }
}

let languages: [(String,String,String)] = [
    ("auto","自动",""), ("chi_sim","简体中文 + 英文","zh-Hans"), ("eng","英文","en-US"),
    ("chi_tra","繁体中文 + 英文","zh-Hant"), ("fra","法文","fr-FR"),("spa","西班牙文","es-ES"),
    ("rus","俄文","ru-RU"),("ara","阿拉伯文","ar-SA"),("por","葡萄牙文","pt-BR"),
    ("dan","丹麦文","da-DK"),("nld","荷兰文","nl-NL"),("nor","挪威文","nb-NO"),
    ("ell","希腊文",""),("fas","波斯文",""),("aze","阿塞拜疆文",""),
    ("bos","波斯尼亚文",""),("hrv","克罗地亚文",""),("isl","冰岛文",""),
    ("kir","吉尔吉斯文",""),("mkd","马其顿文",""),("mon","蒙古文（西里尔）",""),
    ("srp","塞尔维亚文",""),("srp_latn","塞尔维亚文（拉丁）",""),("tgk","塔吉克文",""),
    ("jpn","日文","ja-JP"),("kor","韩文","ko-KR"),("deu","德文","de-DE"),("ita","意大利文","it-IT")
]
func detectLanguage(_ url: URL) -> String {
    let name = url.deletingPathExtension().lastPathComponent
    let labels = ["中文本":"chi_sim","英文本":"eng","法文本":"fra","西文本":"spa","俄文本":"rus",
                  "葡文本":"por","丹麦文本":"dan","荷文本":"nld","挪文本":"nor","希文本":"ell",
                  "波斯文本":"fas","波什尼亚克文本":"bos","克罗地亚文本":"hrv","冰岛文本":"isl",
                  "吉文本":"kir","马其顿文本":"mkd","蒙文本":"mon","塞尔维亚文本":"srp","塔文本":"tgk"]
    if name.contains("_阿文本_") {return name.contains("阿塞拜疆") ? "aze" : "ara"}
    for (key,lang) in labels where name.contains("_"+key+"_") {return lang}
    return "auto"
}
func normalized(_ s: String) -> String {
    s.replacingOccurrences(of:"\r\n",with:"\n").replacingOccurrences(of:"\r",with:"\n")
        .replacingOccurrences(of:"\u{c}",with:"\n").trimmingCharacters(in:.whitespacesAndNewlines)
}
func quality(_ s: String, lang: String, confidence: Double? = nil, low: Int = 0) -> [String] {
    let t = s.unicodeScalars.filter{!$0.properties.isWhitespace}
    if t.isEmpty {return ["没有识别出文字，可能为空白页或图像不清"]}
    var warnings = [String]()
    var bad = 0, words = 0, cjk = 0, latin = 0, cyr = 0, arabic = 0, greek = 0
    for u in t {
        switch u.value {
        case 0xfffd,0xfffc,0x25a1,0x25a0,0x0...0x1f,0x7f...0x9f,0xe000...0xf8ff,0xf0000...0x10fffd: bad += 1
        case 0x3400...0x9fff,0x20000...0x3134f: cjk += 1
        case 0x41...0x5a,0x61...0x7a,0xc0...0x24f: latin += 1
        case 0x400...0x52f: cyr += 1
        case 0x600...0x6ff,0xfb50...0xfdff,0xfe70...0xfeff: arabic += 1
        case 0x370...0x3ff,0x1f00...0x1fff: greek += 1
        default: break
        }
        if CharacterSet.alphanumerics.contains(u) {words += 1}
    }
    if bad > 0 {warnings.append("出现 \(bad) 个替换符、方框或异常编码字符")}
    let suspicious = ["锟斤拷","烫烫烫","屯屯屯","ï¿½","â€™","Ã©","Ã¤","æ–‡","ä¸­","(cid:","???","？？？"]
    if let code = suspicious.first(where:{s.contains($0)}) {warnings.append("疑似乱码片段「\(code)」")}
    if s.range(of:"([^\\s0-9.。…•_-])\\1{6,}",options:.regularExpression) != nil {
        warnings.append("同一字符连续重复 7 次以上")
    }
    if words < 12 {warnings.append("文字过少，可能是签字页或漏识别")}
    if t.count > 12 && words * 100 < t.count * 52 {warnings.append("符号占比异常")}
    let letters = latin + cjk + cyr + arabic + greek
    if letters >= 32 {
        let scripts: [String:Int] = ["chi_sim":cjk,"chi_tra":cjk,"ara":arabic,"fas":arabic,"ell":greek,
            "mon":cyr,"rus":cyr,"mkd":cyr,"kir":cyr,"tgk":cyr,"srp":cyr+latin]
        if !["auto","kor","jpn"].contains(lang), (scripts[lang] ?? latin) * 3 < letters {
            warnings.append("文字种类与所选语种不符")
        }
    }
    if let confidence, confidence < 0.69 {warnings.append("平均识别置信度偏低")}
    if low >= 2 {warnings.append("\(low) 行置信度较低")}
    return warnings
}

func largeImage(_ page: PDFPage) -> Bool {
    guard let d = page.pageRef?.dictionary else {return false}
    var resources: CGPDFDictionaryRef?
    var images: CGPDFDictionaryRef?
    guard CGPDFDictionaryGetDictionary(d, "Resources", &resources), let resources,
          CGPDFDictionaryGetDictionary(resources, "XObject", &images), let images else {return false}
    var found=false
    CGPDFDictionaryApplyFunction(images, {_,obj,p in
        var stream: CGPDFStreamRef?
        guard CGPDFObjectGetValue(obj,.stream,&stream),let stream,let dict=CGPDFStreamGetDictionary(stream) else {return}
        var w=0, h=0
        if CGPDFDictionaryGetInteger(dict,"Width",&w), CGPDFDictionaryGetInteger(dict,"Height",&h),
           Double(w)*Double(h) >= 200000 {
            p?.assumingMemoryBound(to:Bool.self).pointee=true
        }
    }, &found)
    return found
}
struct Reading {
    var text: String
    let method: String
    var confidence: Double?
    var low = 0
    var note: String?
}
func render(_ page: PDFPage, longest: CGFloat, rotate: Int = 0) throws -> CGImage {
    guard let ref = page.pageRef else {throw Problem("无法读取 PDF 页面")}
    let box = ref.getBoxRect(.cropBox)
    let swap = (Int(ref.rotationAngle)+rotate) % 180 != 0
    guard box.width > 0, box.height > 0 else {throw Problem("页面尺寸异常")}
    let scale = longest/max(box.width,box.height)
    let w = max(1,Int(((swap ? box.height:box.width)*scale).rounded()))
    let h = max(1,Int(((swap ? box.width:box.height)*scale).rounded()))
    guard let ctx = CGContext(data:nil,width:w,height:h,bitsPerComponent:8,bytesPerRow:0,
            space:CGColorSpaceCreateDeviceGray(),bitmapInfo:CGImageAlphaInfo.none.rawValue) else {throw Problem("无法建立页面图像")}
    let rect = CGRect(x:0,y:0,width:w,height:h)
    ctx.setFillColor(gray:1,alpha:1)
    ctx.fill(rect)
    ctx.concatenate(ref.getDrawingTransform(.cropBox, rect:rect, rotate:Int32(rotate), preserveAspectRatio:true))
    ctx.interpolationQuality = .high
    ctx.drawPDFPage(ref)
    guard let image=ctx.makeImage() else {throw Problem("页面渲染失败")}
    return image
}
func vision(_ image: CGImage, lang: String, retry: Bool) throws -> Reading {
    let req=VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    let code=languages.first{$0.0==lang}?.2 ?? ""
    if code.isEmpty {
        req.recognitionLanguages=["zh-Hans","en-US","fr-FR","es-ES","ru-RU"]
        req.automaticallyDetectsLanguage=true
    } else {
        req.recognitionLanguages = code=="en-US" ? [code] : [code,"en-US"]
    }
    req.usesLanguageCorrection = true
    req.minimumTextHeight = retry ? 0.003 : 0.005
    try VNImageRequestHandler(cgImage:image,options:[:]).perform([req])
    let lines = (req.results ?? []).compactMap{$0.topCandidates(1).first}
    let text = lines.map{$0.string}.joined(separator:"\n")
    let weight = lines.reduce(0){$0+$1.string.count}
    let sum = lines.reduce(0.0){$0+Double($1.confidence)*Double($1.string.count)}
    return Reading(text:normalized(text),method:"Vision",confidence:sum/Double(max(1,weight)),
                   low:lines.filter{$0.confidence<0.48 && $0.string.count>3}.count)
}

final class LocalReader {
    private var api: OpaquePointer?
    private var active = ""
    deinit {if let api {TessBaseAPIDelete(api)}}
    func tess(_ img: CGImage, lang: String, retry: Bool) throws -> Reading {
        let code = lang=="chi_sim" ? "chi_sim+eng" : lang
        guard let data = img.dataProvider?.data, let buffer = CFDataGetBytePtr(data) else {throw Problem("无可用图像")}
        let path = Bundle.main.resourceURL!.appendingPathComponent("tessdata").path
        if api == nil || active != code {
            if let api {TessBaseAPIDelete(api)}
            active = ""
            api = TessBaseAPICreate()
            guard let api, TessBaseAPIInit3(api,path,code)==0 else {throw Problem("加载离线语言失败 "+code)}
            active=code
        }
        let ctx=api!
        TessBaseAPISetPageSegMode(ctx,retry ? 6:3)
        TessBaseAPISetImage(ctx,buffer,Int32(img.width),Int32(img.height),1,Int32(img.bytesPerRow))
        TessBaseAPISetSourceResolution(ctx,Int32(Double(max(img.width,img.height))/11.7))
        guard let text = TessBaseAPIGetUTF8Text(ctx) else {throw Problem("文字识别失败")}
        defer {TessDeleteText(text)}
        let s=normalized(String(cString:text))
        let confidence=Double(TessBaseAPIMeanTextConf(ctx))/100
        return Reading(text:s,method:"Tesseract",confidence:confidence)
    }
    func read(_ page: PDFPage, lang: String, attempt: Int) throws -> Reading {
        let embedded = normalized(page.string ?? "")
        let healthy = quality(embedded,lang:lang).isEmpty
        let mixed = !embedded.isEmpty && largeImage(page)
        if attempt==1 && healthy && embedded.count>=28 && !mixed {
            return Reading(text:embedded,method:"PDFKit")
        }
        let special = lang != "auto" && languages.first(where:{$0.0==lang})?.2 == ""
        let retry = attempt>1
        let edge: CGFloat = retry ? (attempt%2==0 ? 3100:2450) : (special ? 2380:2000)
        let img = try render(page,longest:edge)
        var r = try special ? tess(img,lang:lang,retry:retry && attempt%2==0)
                            : vision(img,lang:lang,retry:retry)
        if !special && (r.text.isEmpty || (retry && (r.confidence ?? 0)<0.65) || attempt>2),
           !["jpn","kor","deu","ita","chi_tra"].contains(lang) {
            let fallback = lang=="auto" ? "chi_sim" : lang
            if let alt = try? tess(img,lang:fallback,retry:false), alt.text.count>4,
               alt.text.count > r.text.count*2 || (alt.confidence ?? 0) > (r.confidence ?? 0) || attempt>2 {
                r=alt
            }
        }
        if mixed && healthy && attempt==1 {
            let note = "同时有大图和文字层，请对照原图确认有无漏字"
            if r.text.count > embedded.count + 20 {
                r.note=note
                return r
            }
            return Reading(text:embedded,method:"PDFKit",note:note)
        }
        if attempt==1 && !embedded.isEmpty && !healthy && embedded.count>20 {
            r.note="原文字层疑似异常，已用图像重新提取，请核对"
        }
        if attempt==1 && healthy && r.text.count < embedded.count+5 {
            return Reading(text:embedded,method:"PDFKit")
        }
        return r
    }
}

func process(_ url: URL, language: String = "auto", replacing: String? = nil,
             progress: (Int,Int)->Void = {_,_ in}) throws -> Report {
    let f = Files(pdf:url)
    return try f.locked {
        let started = Date()
        let hash = try fingerprint(url)
        let lang = language=="auto" ? detectLanguage(url) : language
        guard let doc = PDFDocument(url:url), !doc.isLocked,doc.pageCount>0 else {
            throw Problem("无法打开此 PDF，请检查文件是否加密或损坏。")
        }
        var attempt=1
        if let runID=replacing {
            let previous = try f.checked(runID)
            attempt=previous.attempt+1
            // Only delete the two app-owned outputs of the explicitly confirmed run.
            try fm.removeItem(at:f.text)
            try fm.removeItem(at:f.json)
        } else if let old=try? f.load(), old.sourceSHA256==hash,
                  old.textSHA256 == (try? fingerprint(f.text)) {return old}
        else if fm.fileExists(atPath:f.text.path), (try? f.load())?.textSHA256 != (try? fingerprint(f.text)) {
            throw Problem("已有正文被修改，请先移走该结果文件夹。")
        }
        try fm.createDirectory(at:f.dir,withIntermediateDirectories:true)
        let engine = LocalReader()
        var texts=[String](), pages=[PageInfo]()
        for i in 0..<doc.pageCount {
            progress(i+1,doc.pageCount)
            autoreleasepool {
                do {
                    guard let page=doc.page(at:i) else {throw Problem("无法读取该页")}
                    let r=try engine.read(page,lang:lang,attempt:attempt)
                    var issues=quality(r.text,lang:lang,confidence:r.confidence,low:r.low)
                    if let note=r.note {issues.append(note)}
                    pages.append(PageInfo(page:i+1,method:r.method,confidence:r.confidence,
                                          characters:r.text.count,warnings:issues))
                    texts.append(r.text)
                } catch {
                    pages.append(PageInfo(page:i+1,method:"失败",confidence:nil,characters:0,
                                          warnings:[error.localizedDescription]))
                    texts.append("")
                }
            }
        }
        let bytes=Data(texts.joined(separator:"\n\u{c}\n").utf8)
        let report=Report(run:UUID().uuidString,source:url.lastPathComponent,sourceSHA256:hash,
                          textSHA256:sha(bytes),created:ISO8601DateFormatter().string(from:Date()),
                          seconds:Date().timeIntervalSince(started),language:lang,attempt:attempt,
                          pages:pages,accepted:false)
        guard try fingerprint(url)==hash else {throw Problem("处理期间原件被替换，请重新导入")}
        try f.checkPaths()
        try bytes.write(to:f.text,options:.atomic)
        try f.save(report)
        return report
    }
}
func inputPDFs(_ paths: [URL]) -> [URL] {
    var urls=[URL]()
    for path in paths {
        var isDir:ObjCBool=false
        if fm.fileExists(atPath:path.path,isDirectory:&isDir),isDir.boolValue {
            urls += ((try? fm.contentsOfDirectory(at:path,includingPropertiesForKeys:nil,
                                                   options:.skipsHiddenFiles)) ?? []).filter{$0.pathExtension.lowercased()=="pdf"}
        } else if path.pathExtension.lowercased()=="pdf" { urls.append(path) }
    }
    var seen=Set<String>()
    return urls.map{$0.standardizedFileURL.resolvingSymlinksInPath()}.filter{seen.insert($0.path).inserted}
        .sorted{$0.lastPathComponent<$1.lastPathComponent}
}
func batch(_ inputs:[String]) -> Int32 {
    let files=inputPDFs(inputs.map{URL(fileURLWithPath:$0)})
    if files.isEmpty {print("没有找到 PDF");return 2}
    let q=OperationQueue()
    q.maxConcurrentOperationCount=3
    let lock=NSLock()
    final class Count {var done=0,fail=0}
    let count=Count()
    let start=Date()
    for file in files {
        q.addOperation {
            autoreleasepool {
                do {
                    let r=try process(file)
                    lock.lock();defer {lock.unlock()}
                    count.done+=1
                    print("\(count.done)/\(files.count)",r.language,r.pages.count,"页",String(format:"%.2fs",r.seconds),"复核",r.flagged,file.lastPathComponent)
                    fflush(stdout)
                } catch {
                    lock.lock();defer {lock.unlock()}
                    count.fail+=1
                    print("失败",file.path,error.localizedDescription)
                }
            }
        }
    }
    q.waitUntilAllOperationsAreFinished()
    print("完成",count.done,"失败",count.fail,"用时",Date().timeIntervalSince(start))
    return count.fail>0 ? 1:0
}
