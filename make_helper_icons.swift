import AppKit
import Foundation

let initials = CommandLine.arguments[1]
let directory = URL(fileURLWithPath: CommandLine.arguments[2], isDirectory: true)
let variants: [(String, Int)] = [
    ("Icon60x60@2x.png", 120), ("Icon60x60@3x.png", 180),
    ("Icon76x76@2x.png", 152), ("Icon83.5x83.5@2x.png", 167)
]
for (filename, size) in variants {
    let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size,
        bitsPerSample: 8, samplesPerPixel: 3, hasAlpha: false, isPlanar: false,
        colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
    NSColor(calibratedRed: 0.12, green: 0.32, blue: 0.65, alpha: 1).setFill()
    NSBezierPath(rect: NSRect(x: 0, y: 0, width: CGFloat(size), height: CGFloat(size))).fill()
    let attributes: [NSAttributedString.Key: Any] = [
        .font: NSFont.boldSystemFont(ofSize: CGFloat(size) * 0.36),
        .foregroundColor: NSColor.white
    ]
    let title = initials as NSString
    let extent = title.size(withAttributes: attributes)
    title.draw(at: NSPoint(x: (CGFloat(size) - extent.width) / 2,
                          y: (CGFloat(size) - extent.height) / 2), withAttributes: attributes)
    NSGraphicsContext.restoreGraphicsState()
    try bitmap.representation(using: .png, properties: [:])!.write(to: directory.appendingPathComponent(filename))
}
