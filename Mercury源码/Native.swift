import Foundation
import Vision

struct Line: Encodable {
    var x:Double
    var y:Double
    var w:Double
    var h:Double
    var t:String
    var c:Double
}
func recognize(_ data:Data, _ w:Int, _ h:Int, _ lang:String, _ alt:Bool, _ api:OpaquePointer?) throws -> [Line] {
    if let api {
        TessBaseAPISetPageSegMode(api,alt ? 6:3)
        data.withUnsafeBytes { ptr in TessBaseAPISetImage(api,ptr.bindMemory(to:UInt8.self).baseAddress,Int32(w),Int32(h),1,Int32(w)) }
        TessBaseAPISetSourceResolution(api,Int32(max(w,h)/11))
        guard let txt=TessBaseAPIGetTsvText(api,0) else {return []}
        defer{TessDeleteText(txt)}
        var lines=[Line](),key=""
        for row in String(cString:txt).split(separator:"\n") {
            let v=row.split(separator:"\t",omittingEmptySubsequences:false).map(String.init)
            guard v.count>=12,v[0]=="5",!v[11].isEmpty,
                  let x=Double(v[6]),let y=Double(v[7]),let dx=Double(v[8]),let dy=Double(v[9]) else{continue}
            let a=Line(x:x,y:y,w:dx,h:dy,t:v[11],c:(Double(v[10]) ?? 0)/100)
            let k=v[1...4].joined(separator:":")
            if k==key,var p=lines.last, x-(p.x+p.w)<3*max(p.h,dy){
                lines.removeLast()
                let xx=min(x,p.x),yy=min(y,p.y)
                p.w=max(p.x+p.w,x+dx)-xx;p.h=max(p.y+p.h,y+dy)-yy;p.x=xx;p.y=yy
                p.c=(p.c*Double(p.t.count)+a.c*Double(a.t.count))/Double(p.t.count+a.t.count)
                p.t+=" "+a.t
                lines.append(p)
            }else{lines.append(a)}
            key=k
        }
        return lines
    }
    guard let provider=CGDataProvider(data:data as CFData),let img=CGImage(width:w,height:h,bitsPerComponent:8,
        bitsPerPixel:8,bytesPerRow:w,space:CGColorSpaceCreateDeviceGray(),bitmapInfo:[],provider:provider,decode:nil,
        shouldInterpolate:false,intent:.defaultIntent) else {return []}
    let req=VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    let code=languages.first{$0.0==lang}?.2 ?? ""
    if code.isEmpty {
        req.recognitionLanguages=["zh-Hans","en-US","fr-FR","es-ES","ru-RU"]
        req.automaticallyDetectsLanguage=true
    } else {req.recognitionLanguages=code=="en-US" ? [code] : [code,"en-US"]}
    req.minimumTextHeight=alt ? 0.002 : 0.0035
    req.usesLanguageCorrection=true
    try VNImageRequestHandler(cgImage:img,options:[:]).perform([req])
    return (req.results ?? []).compactMap { obs in
        guard let v=obs.topCandidates(1).first else{return nil}
        let bb=obs.boundingBox
        return Line(x:bb.minX*Double(w),y:(1-bb.maxY)*Double(h),w:bb.width*Double(w),h:bb.height*Double(h),
                    t:v.string,c:Double(v.confidence))
    }
}
@main struct NativeScan {
    static func main() {
        guard CommandLine.arguments.count==4 else {exit(2)}
        _ = setMsgSeverity(6)
        let code=CommandLine.arguments[1]
        let lang=code.hasPrefix("tess:") ? String(code.dropFirst(5)):code
        let alt=CommandLine.arguments[2]=="1"
        var api:OpaquePointer?
        if code.hasPrefix("tess:") || (lang != "auto" && languages.first(where:{$0.0==lang})?.2 == "") {
            api=TessBaseAPICreate()
            guard let api,TessBaseAPIInit3(api,CommandLine.arguments[3],lang)==0 else {exit(3)}
        }
        defer{if let api{TessBaseAPIDelete(api)}}
        let input=FileHandle.standardInput
        while true {
            let head=input.readData(ofLength:8)
            if head.count != 8 {break}
            let w=head.withUnsafeBytes{Int($0.loadUnaligned(as:UInt32.self))}
            let h=head.withUnsafeBytes{Int($0.loadUnaligned(fromByteOffset:4,as:UInt32.self))}
            if w<1 || h<1 || w>12000 || h>12000 || w*h>48000000 {exit(4)}
            let data=input.readData(ofLength:w*h)
            if data.count != w*h {break}
            autoreleasepool {
                do {
                    let lines=try recognize(data,w,h,lang,alt,api)
                    let json=try JSONEncoder().encode(lines)
                    FileHandle.standardOutput.write(json)
                    FileHandle.standardOutput.write(Data([10]))
                } catch {print("null");fflush(stdout)}
            }
        }
    }
}
