import AppKit
let folder = URL(fileURLWithPath:CommandLine.arguments[1])
for size in [16,32,128,256,512] {
 for factor in [1,2] {
    let w = size * factor
    let image = NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:w,pixelsHigh:w,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep:image)
    let scale = CGFloat(w) / 1024
    NSGraphicsContext.current!.cgContext.scaleBy(x:scale,y:scale)
    let bg = NSBezierPath(roundedRect:NSRect(x:96,y:96,width:832,height:832),xRadius:189,yRadius:189)
    NSGradient(colors:[NSColor(red:0.10,green:0.25,blue:0.44,alpha:1),NSColor(red:0.018,green:0.05,blue:0.115,alpha:1)])!.draw(in:bg,angle:-65)
    NSColor.white.withAlphaComponent(0.18).setStroke()
    bg.lineWidth=8
    bg.stroke()
    let blue = NSColor(red:0.26,green:0.72,blue:1,alpha:1)
    let green = NSColor(red:0.23,green:0.98,blue:0.78,alpha:1)
    let path = NSBezierPath()
    path.move(to:NSPoint(x:295,y:360))
    path.line(to:NSPoint(x:295,y:491))
    path.line(to:NSPoint(x:729,y:491))
    path.line(to:NSPoint(x:729,y:360))
    path.move(to:NSPoint(x:512,y:490))
    path.line(to:NSPoint(x:512,y:671))
    path.lineJoinStyle = .round
    path.lineWidth=53
    blue.setStroke()
    path.stroke()
    for (x,y,c) in [(512,686,green),(295,337,blue),(729,337,green)] {
        let shape = NSBezierPath(roundedRect:NSRect(x:x-104,y:y-104,width:208,height:208),xRadius:64,yRadius:64)
        c.setFill()
        shape.fill()
        NSColor(red:0.04,green:0.13,blue:0.24,alpha:1).setFill()
        NSBezierPath(ovalIn:NSRect(x:x-41,y:y-41,width:82,height:82)).fill()
    }
    let file="icon_\(size)x\(size)"+(factor==2 ? "@2x":"")+".png"
    try image.representation(using:.png,properties:[:])!.write(to:folder.appendingPathComponent(file))
 }
}
