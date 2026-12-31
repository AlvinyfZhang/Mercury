import AppKit
let fm=FileManager.default
let output = URL(fileURLWithPath:".ocr-build/Paper.iconset")
try fm.createDirectory(at:output,withIntermediateDirectories:true)
for base in [16,32,128,256,512] {
    for factor in [1,2] {
        let edge=base*factor
        let image=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:edge,pixelsHigh:edge,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        let g=NSGraphicsContext(bitmapImageRep:image)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current=g
        let c=g.cgContext
        c.scaleBy(x:CGFloat(edge)/1024,y:CGFloat(edge)/1024)
        let path=NSBezierPath(roundedRect:NSRect(x:80,y:80,width:864,height:864),xRadius:204,yRadius:204)
        NSGradient(starting:NSColor(red:0.045,green:0.22,blue:0.29,alpha:1),ending:NSColor(red:0.055,green:0.57,blue:0.50,alpha:1))!.draw(in:path,angle:60)
        NSColor.white.setFill()
        NSBezierPath(roundedRect:NSRect(x:281,y:212,width:462,height:600),xRadius:54,yRadius:54).fill()
        NSColor(red:0.03,green:0.30,blue:0.34,alpha:1).setFill()
        for (y,w) in [(664,184),(569,314),(474,306),(379,238)] {
            NSBezierPath(roundedRect:NSRect(x:353,y:y,width:w,height:44),xRadius:18,yRadius:18).fill()
        }
        NSColor(red:0.96,green:0.76,blue:0.35,alpha:1).setFill()
        NSBezierPath(roundedRect:NSRect(x:169,y:290,width:686,height:48),xRadius:24,yRadius:24).fill()
        NSGraphicsContext.restoreGraphicsState()
        let name = "icon_\(base)x\(base)" + (factor==2 ? "@2x":"") + ".png"
        try image.representation(using:.png,properties:[:])!.write(to:output.appendingPathComponent(name))
    }
}
