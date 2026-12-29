// Renders the Crimson "Keystone Arch" app icon at every .icns size.
// Usage: swift icon.swift <out_dir>
// Design space is 1024x1024, y pointing down. Each size is rendered from vectors,
// never downsampled, so small sizes can use their own tuned geometry.
import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

func rgb(_ hex: UInt32, _ a: CGFloat = 1) -> CGColor {
    CGColor(srgbRed: CGFloat((hex >> 16) & 0xff) / 255,
            green: CGFloat((hex >> 8) & 0xff) / 255,
            blue: CGFloat(hex & 0xff) / 255, alpha: a)
}

// Brand constants (design space).
let plateRect = CGRect(x: 100, y: 100, width: 824, height: 824)
let plateRadius: CGFloat = 185.4
let C = CGPoint(x: 544, y: 512)          // optical centre of the arch (right of 512: C opens right)

struct Tune {
    var ri: CGFloat = 150, ro: CGFloat = 250       // ring radii
    var kri: CGFloat = 140, kro: CGFloat = 270     // keystone radii
    var joint: CGFloat = 1.4                       // seam between carmine voussoirs, degrees
    var keyJoint: CGFloat = 3.0                    // wider joint either side of the keystone, degrees
    var keyJointsOnly = false
    var noJoints = false
    var aperture: CGFloat = 42
    var glow = true
    var rim: CGFloat = 3
}

func tune(for px: Int) -> Tune {
    var t = Tune()
    switch px {
    case ...16:
        t.ri = 134; t.ro = 262; t.kri = 128; t.kro = 284; t.noJoints = true
        t.aperture = 46; t.glow = false; t.rim = 0
    case ...32:
        t.ri = 142; t.ro = 256; t.kri = 134; t.kro = 278; t.noJoints = true; t.aperture = 44; t.rim = 2
    case ...64:
        t.keyJoint = 6; t.keyJointsOnly = true; t.rim = 2.5
    case ...128:
        t.keyJoint = 4.5; t.keyJointsOnly = true
    default: break
    }
    return t
}

func rad(_ d: CGFloat) -> CGFloat { d * .pi / 180 }

/// Annular sector from a0 to a1 degrees (y-down, clockwise on screen) between radii r0 < r1.
func sector(_ a0: CGFloat, _ a1: CGFloat, _ r0: CGFloat, _ r1: CGFloat) -> CGPath {
    let p = CGMutablePath()
    p.addArc(center: C, radius: r1, startAngle: rad(a0), endAngle: rad(a1), clockwise: false)
    p.addArc(center: C, radius: r0, startAngle: rad(a1), endAngle: rad(a0), clockwise: true)
    p.closeSubpath()
    return p
}

/// Apple continuous-corner rounded rect (the macOS icon "squircle").
func squircle(_ r: CGRect, _ rad: CGFloat) -> CGPath {
    let p = CGMutablePath()
    let (x0, y0, x1, y1) = (r.minX, r.minY, r.maxX, r.maxY)
    let k: [CGFloat] = [1.52866483, 1.08849299, 0.86840701, 0.63149399, 0.07491100, 0.37282400, 0.16905001]
    p.move(to: CGPoint(x: x0 + k[0] * rad, y: y0))
    // top-right
    p.addLine(to: CGPoint(x: x1 - k[0] * rad, y: y0))
    p.addCurve(to: CGPoint(x: x1 - k[3] * rad, y: y0 + k[4] * rad), control1: CGPoint(x: x1 - k[1] * rad, y: y0), control2: CGPoint(x: x1 - k[2] * rad, y: y0))
    p.addCurve(to: CGPoint(x: x1 - k[4] * rad, y: y0 + k[3] * rad), control1: CGPoint(x: x1 - k[5] * rad, y: y0 + k[6] * rad), control2: CGPoint(x: x1 - k[6] * rad, y: y0 + k[5] * rad))
    p.addCurve(to: CGPoint(x: x1, y: y0 + k[0] * rad), control1: CGPoint(x: x1, y: y0 + k[2] * rad), control2: CGPoint(x: x1, y: y0 + k[1] * rad))
    // bottom-right
    p.addLine(to: CGPoint(x: x1, y: y1 - k[0] * rad))
    p.addCurve(to: CGPoint(x: x1 - k[4] * rad, y: y1 - k[3] * rad), control1: CGPoint(x: x1, y: y1 - k[1] * rad), control2: CGPoint(x: x1, y: y1 - k[2] * rad))
    p.addCurve(to: CGPoint(x: x1 - k[3] * rad, y: y1 - k[4] * rad), control1: CGPoint(x: x1 - k[6] * rad, y: y1 - k[5] * rad), control2: CGPoint(x: x1 - k[5] * rad, y: y1 - k[6] * rad))
    p.addCurve(to: CGPoint(x: x1 - k[0] * rad, y: y1), control1: CGPoint(x: x1 - k[2] * rad, y: y1), control2: CGPoint(x: x1 - k[1] * rad, y: y1))
    // bottom-left
    p.addLine(to: CGPoint(x: x0 + k[0] * rad, y: y1))
    p.addCurve(to: CGPoint(x: x0 + k[3] * rad, y: y1 - k[4] * rad), control1: CGPoint(x: x0 + k[1] * rad, y: y1), control2: CGPoint(x: x0 + k[2] * rad, y: y1))
    p.addCurve(to: CGPoint(x: x0 + k[4] * rad, y: y1 - k[3] * rad), control1: CGPoint(x: x0 + k[5] * rad, y: y1 - k[6] * rad), control2: CGPoint(x: x0 + k[6] * rad, y: y1 - k[5] * rad))
    p.addCurve(to: CGPoint(x: x0, y: y1 - k[0] * rad), control1: CGPoint(x: x0, y: y1 - k[2] * rad), control2: CGPoint(x: x0, y: y1 - k[1] * rad))
    // top-left
    p.addLine(to: CGPoint(x: x0, y: y0 + k[0] * rad))
    p.addCurve(to: CGPoint(x: x0 + k[4] * rad, y: y0 + k[3] * rad), control1: CGPoint(x: x0, y: y0 + k[1] * rad), control2: CGPoint(x: x0, y: y0 + k[2] * rad))
    p.addCurve(to: CGPoint(x: x0 + k[3] * rad, y: y0 + k[4] * rad), control1: CGPoint(x: x0 + k[6] * rad, y: y0 + k[5] * rad), control2: CGPoint(x: x0 + k[5] * rad, y: y0 + k[6] * rad))
    p.addCurve(to: CGPoint(x: x0 + k[0] * rad, y: y0), control1: CGPoint(x: x0 + k[2] * rad, y: y0), control2: CGPoint(x: x0 + k[1] * rad, y: y0))
    p.closeSubpath()
    return p
}

func linear(_ ctx: CGContext, _ stops: [(CGFloat, CGColor)], from: CGPoint, to: CGPoint) {
    let g = CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB),
                       colors: stops.map { $0.1 } as CFArray, locations: stops.map { $0.0 })!
    ctx.drawLinearGradient(g, start: from, end: to, options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
}

func radial(_ ctx: CGContext, _ stops: [(CGFloat, CGColor)], at c: CGPoint, r: CGFloat) {
    let g = CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB),
                       colors: stops.map { $0.1 } as CFArray, locations: stops.map { $0.0 })!
    ctx.drawRadialGradient(g, startCenter: c, startRadius: 0, endCenter: c, endRadius: r, options: [])
}

/// The keystone is ivory on the obsidian plate; pass obsidian `keyTop`/`keyBottom` for marks on light paper.
func render(px: Int, plate: Bool = true, keyTop: UInt32 = 0xFFF8EF, keyBottom: UInt32 = 0xE4D2BE) -> CGImage {
    let t = tune(for: px)
    let ctx = CGContext(data: nil, width: px, height: px, bitsPerComponent: 8, bytesPerRow: 0,
                        space: CGColorSpace(name: CGColorSpace.sRGB)!,
                        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    let s = CGFloat(px) / 1024
    ctx.translateBy(x: 0, y: CGFloat(px))
    ctx.scaleBy(x: s, y: -s)            // design space: 1024, y down
    ctx.setShouldAntialias(true)
    ctx.interpolationQuality = .high

    let plateP = squircle(plateRect, plateRadius)
    if plate {
        // 1. Cast shadow under the vessel.
        ctx.saveGState()
        ctx.setShadow(offset: CGSize(width: 0, height: -12 * s), blur: 28 * s, color: rgb(0x000000, 0.42))
        ctx.addPath(plateP); ctx.setFillColor(rgb(0x161214)); ctx.fillPath()
        ctx.restoreGState()

        // 2. Obsidian lacquer body: warm graphite, top to bottom.
        ctx.saveGState(); ctx.addPath(plateP); ctx.clip()
        linear(ctx, [(0, rgb(0x2E2629)), (0.55, rgb(0x1B1618)), (1, rgb(0x110E10))],
               from: CGPoint(x: 512, y: 100), to: CGPoint(x: 512, y: 924))
        // 3. Inner lighting: a low carmine ember behind the arch.
        if t.glow {
            radial(ctx, [(0, rgb(0x9E1630, 0.34)), (0.6, rgb(0x6E0F22, 0.12)), (1, rgb(0x6E0F22, 0))],
                   at: CGPoint(x: C.x - 20, y: C.y + 10), r: 430)
        }
        // 4. Top sheen: lacquer catching the light from above.
        linear(ctx, [(0, rgb(0xFFFFFF, 0.075)), (0.42, rgb(0xFFFFFF, 0))],
               from: CGPoint(x: 512, y: 100), to: CGPoint(x: 512, y: 924))
        ctx.restoreGState()

        // 5. Specular rim: bright on top edge, dying out by mid-height.
        if t.rim > 0 {
            ctx.saveGState()
            ctx.addPath(plateP); ctx.clip()
            ctx.addPath(plateP); ctx.setLineWidth(t.rim * 2); ctx.replacePathWithStrokedPath(); ctx.clip()
            linear(ctx, [(0, rgb(0xFFFFFF, 0.30)), (0.22, rgb(0xFFFFFF, 0.08)), (0.6, rgb(0xFFFFFF, 0.0)),
                         (0.95, rgb(0x000000, 0.0)), (1, rgb(0x000000, 0.35))],
                   from: CGPoint(x: 512, y: 100), to: CGPoint(x: 512, y: 924))
            ctx.restoreGState()
        }
    }

    // 6. The arch. Stones: four carmine voussoirs + one ivory keystone at 9 o'clock.
    let a = t.aperture
    let bounds: [CGFloat] = [a, 104, 164, 196, 256, 360 - a]
    let mark = CGMutablePath()
    var stones: [(CGPath, Bool)] = []
    for i in 0..<5 {
        let isKey = i == 2
        var a0 = bounds[i], a1 = bounds[i + 1]
        if !t.noJoints {
            let jointHere0 = i > 0 && (!t.keyJointsOnly || i == 2 || i == 3)
            let jointHere1 = i < 4 && (!t.keyJointsOnly || i == 1 || i == 2)
            let j0 = (i == 2 || i == 3) ? t.keyJoint : t.joint
            let j1 = (i == 1 || i == 2) ? t.keyJoint : t.joint
            if jointHere0 { a0 += j0 / 2 }
            if jointHere1 { a1 -= j1 / 2 }
        }
        let p = isKey ? sector(a0, a1, t.kri, t.kro) : sector(a0, a1, t.ri, t.ro)
        stones.append((p, isKey))
        if !isKey { mark.addPath(p) }
    }
    // Carmine lacquer: one gradient across all voussoirs so they read as one material.
    ctx.saveGState()
    ctx.addPath(mark); ctx.clip()
    linear(ctx, [(0, rgb(0xF0506A)), (0.45, rgb(0xD12A44)), (1, rgb(0x8C1430))],
           from: CGPoint(x: 512, y: C.y - t.ro), to: CGPoint(x: 512, y: C.y + t.ro))
    ctx.restoreGState()
    // Ivory keystone.
    for (p, isKey) in stones where isKey {
        ctx.saveGState(); ctx.addPath(p); ctx.clip()
        linear(ctx, [(0, rgb(keyTop)), (1, rgb(keyBottom))],
               from: CGPoint(x: 512, y: C.y - t.kro * 0.31), to: CGPoint(x: 512, y: C.y + t.kro * 0.31))
        ctx.restoreGState()
    }
    return ctx.makeImage()!
}

func write(_ img: CGImage, _ path: String) {
    let url = URL(fileURLWithPath: path) as CFURL
    let dst = CGImageDestinationCreateWithURL(url, UTType.png.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(dst, img, nil)
    CGImageDestinationFinalize(dst)
}

let out = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "."
let iconset = out + "/Crimson.iconset"
try? FileManager.default.createDirectory(atPath: iconset, withIntermediateDirectories: true)
for base in [16, 32, 128, 256, 512] {
    write(render(px: base), "\(iconset)/icon_\(base)x\(base).png")
    write(render(px: base * 2), "\(iconset)/icon_\(base)x\(base)@2x.png")
}
write(render(px: 1024), out + "/Crimson-1024.png")
write(render(px: 1024, plate: false), out + "/Crimson-mark-1024.png")
write(render(px: 1024, plate: false, keyTop: 0x3A3034, keyBottom: 0x1E181A), out + "/Crimson-mark-light-1024.png")
for p in [16, 32, 64] { write(render(px: p), out + "/preview-\(p).png") }
