import AppKit
import PDFKit
let dir=URL(fileURLWithPath:".ocr-build/测试样本")
try FileManager.default.createDirectory(at:dir,withIntermediateDirectories:true)
let lines=["中华人民共和国政府和蒙古国政府关于", "两国交通运输合作的协定", "双方同意在平等互利的基础上加强合作。", "日期为二〇二六年十二月二十八日。","Article 12. Both parties agree to cooperate."]
func draw(_ g:CGContext, _ text:[String]){
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current=NSGraphicsContext(cgContext:g,flipped:false)
    NSColor.white.setFill()
    NSRect(x:0,y:0,width:600,height:800).fill()
    for (i,s) in text.enumerated(){
        (s as NSString).draw(at:NSPoint(x:55,y:680-i*62),withAttributes:[.font:NSFont.systemFont(ofSize:21),.foregroundColor:NSColor.black])
    }
    NSGraphicsContext.restoreGraphicsState()
}
func create(_ name:String,_ blank:Bool) {
    var bounds=CGRect(x:0,y:0,width:600,height:800)
    let ctx=CGContext(dir.appendingPathComponent(name+".pdf") as CFURL,mediaBox:&bounds,nil)!
    ctx.beginPDFPage(nil)
    draw(ctx,lines)
    ctx.endPDFPage()
    ctx.beginPDFPage(nil)
    let raster=CGContext(data:nil,width:1800,height:2400,bitsPerComponent:8,bytesPerRow:0,space:CGColorSpaceCreateDeviceGray(),bitmapInfo:0)!
    raster.scaleBy(x:3,y:3)
    draw(raster,lines)
    ctx.draw(raster.makeImage()!,in:bounds)
    ctx.endPDFPage()
    if blank {
        ctx.beginPDFPage(nil)
        draw(ctx,[])
        ctx.endPDFPage()
        ctx.beginPDFPage(nil)
        draw(ctx,["锟斤拷 锟斤拷 锟斤拷 锟斤拷 锟斤拷","????? □□□  乱码测试页。"])
        ctx.endPDFPage()
    }
    ctx.closePDF()
}
create("混合样本",false)
create("质检样本",true)
