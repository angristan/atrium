// Renders the Atrium ("Glass Atrium + Crimson Heart Chamber") app icon at every .icns size.
// Usage: swift scripts/generate-icon.swift <out_dir>
// Design space is 1024x1024, y pointing down. Each size is rendered from vectors,
// never downsampled, so small sizes use tuned geometry for razor-sharp legibility.
import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

func rgb(_ hex: UInt32, _ a: CGFloat = 1) -> CGColor {
    CGColor(srgbRed: CGFloat((hex >> 16) & 0xff) / 255,
            green: CGFloat((hex >> 8) & 0xff) / 255,
            blue: CGFloat(hex & 0xff) / 255, alpha: a)
}

let plateRect = CGRect(x: 100, y: 100, width: 824, height: 824)
let plateRadius: CGFloat = 185.4

struct Tune {
    var ribWidth: CGFloat = 58
    var apexY: CGFloat = 216
    var footY: CGFloat = 780
    var footHalfW: CGFloat = 252
    var dropTipY: CGFloat = 414
    var dropCenterY: CGFloat = 636
    var dropRadius: CGFloat = 114
    var showFacets = true
    var showSpecular = true
    var glow = true
    var rim: CGFloat = 3.0
}

func tune(for px: Int) -> Tune {
    var t = Tune()
    switch px {
    case ...16:
        t.ribWidth = 78
        t.apexY = 204
        t.footY = 790
        t.footHalfW = 264
        t.dropTipY = 406
        t.dropCenterY = 640
        t.dropRadius = 128
        t.showFacets = false
        t.showSpecular = false
        t.glow = false
        t.rim = 0
    case ...32:
        t.ribWidth = 70
        t.apexY = 210
        t.footY = 786
        t.footHalfW = 258
        t.dropTipY = 410
        t.dropCenterY = 638
        t.dropRadius = 122
        t.showFacets = false
        t.rim = 2.0
    case ...64:
        t.ribWidth = 64
        t.dropRadius = 118
        t.rim = 2.5
    default:
        break
    }
    return t
}

/// Apple continuous-corner rounded rect (macOS icon squircle).
func squircle(_ r: CGRect, _ rad: CGFloat) -> CGPath {
    let p = CGMutablePath()
    let (x0, y0, x1, y1) = (r.minX, r.minY, r.maxX, r.maxY)
    let k: [CGFloat] = [1.52866483, 1.08849299, 0.86840701, 0.63149399, 0.07491100, 0.37282400, 0.16905001]
    p.move(to: CGPoint(x: x0 + k[0] * rad, y: y0))
    p.addLine(to: CGPoint(x: x1 - k[0] * rad, y: y0))
    p.addCurve(to: CGPoint(x: x1 - k[3] * rad, y: y0 + k[4] * rad), control1: CGPoint(x: x1 - k[1] * rad, y: y0), control2: CGPoint(x: x1 - k[2] * rad, y: y0))
    p.addCurve(to: CGPoint(x: x1 - k[4] * rad, y: y0 + k[3] * rad), control1: CGPoint(x: x1 - k[5] * rad, y: y0 + k[6] * rad), control2: CGPoint(x: x1 - k[6] * rad, y: y0 + k[5] * rad))
    p.addCurve(to: CGPoint(x: x1, y: y0 + k[0] * rad), control1: CGPoint(x: x1, y: y0 + k[2] * rad), control2: CGPoint(x: x1, y: y0 + k[1] * rad))
    p.addLine(to: CGPoint(x: x1, y: y1 - k[0] * rad))
    p.addCurve(to: CGPoint(x: x1 - k[4] * rad, y: y1 - k[3] * rad), control1: CGPoint(x: x1, y: y1 - k[1] * rad), control2: CGPoint(x: x1, y: y1 - k[2] * rad))
    p.addCurve(to: CGPoint(x: x1 - k[3] * rad, y: y1 - k[4] * rad), control1: CGPoint(x: x1 - k[6] * rad, y: y1 - k[5] * rad), control2: CGPoint(x: x1 - k[5] * rad, y: y1 - k[6] * rad))
    p.addCurve(to: CGPoint(x: x1 - k[0] * rad, y: y1), control1: CGPoint(x: x1 - k[2] * rad, y: y1), control2: CGPoint(x: x1 - k[1] * rad, y: y1))
    p.addLine(to: CGPoint(x: x0 + k[0] * rad, y: y1))
    p.addCurve(to: CGPoint(x: x0 + k[3] * rad, y: y1 - k[4] * rad), control1: CGPoint(x: x0 + k[1] * rad, y: y1), control2: CGPoint(x: x0 + k[2] * rad, y: y1))
    p.addCurve(to: CGPoint(x: x0 + k[4] * rad, y: y1 - k[3] * rad), control1: CGPoint(x: x0 + k[5] * rad, y: y1 - k[6] * rad), control2: CGPoint(x: x0 + k[6] * rad, y: y1 - k[5] * rad))
    p.addCurve(to: CGPoint(x: x0, y: y1 - k[0] * rad), control1: CGPoint(x: x0, y: y1 - k[2] * rad), control2: CGPoint(x: x0, y: y1 - k[1] * rad))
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

/// Sculpted arterial blood drop / heart chamber centered at x = 512.
func bloodDropPath(cx: CGFloat, tipY: CGFloat, centerY: CGFloat, r: CGFloat) -> CGPath {
    let p = CGMutablePath()
    let leftMid = CGPoint(x: cx - r, y: centerY)
    let rightMid = CGPoint(x: cx + r, y: centerY)
    let bottom = CGPoint(x: cx, y: centerY + r)
    let tip = CGPoint(x: cx, y: tipY)

    p.move(to: tip)
    // Right flank descending smoothly from pointed crest to full rounded arterial lobe.
    p.addCurve(
        to: rightMid,
        control1: CGPoint(x: cx + r * 0.16, y: tipY + (centerY - tipY) * 0.34),
        control2: CGPoint(x: cx + r, y: centerY - r * 0.62)
    )
    // Lower right quadrant.
    p.addCurve(
        to: bottom,
        control1: CGPoint(x: cx + r, y: centerY + r * 0.56),
        control2: CGPoint(x: cx + r * 0.56, y: centerY + r)
    )
    // Lower left quadrant.
    p.addCurve(
        to: leftMid,
        control1: CGPoint(x: cx - r * 0.56, y: centerY + r),
        control2: CGPoint(x: cx - r, y: centerY + r * 0.56)
    )
    // Left flank ascending smoothly back to the apex tip.
    p.addCurve(
        to: tip,
        control1: CGPoint(x: cx - r, y: centerY - r * 0.62),
        control2: CGPoint(x: cx - r * 0.16, y: tipY + (centerY - tipY) * 0.34)
    )
    p.closeSubpath()
    return p
}

/// Architectural peaked atrium "A" frame: twin bold vaulted ribs converging to a crisp apex.
func atriumArchPath(_ t: Tune) -> CGPath {
    let cx: CGFloat = 512
    let p = CGMutablePath()
    let hw = t.footHalfW
    let rw = t.ribWidth
    // Slight outward taper on outer slope, crisp vaulted gothic curve on inner chamber.
    let apexTop = CGPoint(x: cx, y: t.apexY)
    let apexInner = CGPoint(x: cx, y: t.apexY + rw * 1.92)

    p.move(to: apexTop)
    // Outer right roof rib descending to right base.
    p.addCurve(
        to: CGPoint(x: cx + hw, y: t.footY),
        control1: CGPoint(x: cx + hw * 0.44, y: t.apexY + (t.footY - t.apexY) * 0.25),
        control2: CGPoint(x: cx + hw * 0.84, y: t.apexY + (t.footY - t.apexY) * 0.62)
    )
    // Flat architectural plinth foot on the right.
    p.addLine(to: CGPoint(x: cx + hw - rw * 1.18, y: t.footY))
    // Inner right vaulted atrium arch ascending to inner apex.
    p.addCurve(
        to: apexInner,
        control1: CGPoint(x: cx + hw * 0.54, y: t.apexY + (t.footY - t.apexY) * 0.66),
        control2: CGPoint(x: cx + hw * 0.24, y: t.apexY + (t.footY - t.apexY) * 0.34)
    )
    // Inner left vaulted atrium arch descending to left plinth.
    p.addCurve(
        to: CGPoint(x: cx - hw + rw * 1.18, y: t.footY),
        control1: CGPoint(x: cx - hw * 0.24, y: t.apexY + (t.footY - t.apexY) * 0.34),
        control2: CGPoint(x: cx - hw * 0.54, y: t.apexY + (t.footY - t.apexY) * 0.66)
    )
    // Flat architectural plinth foot on the left.
    p.addLine(to: CGPoint(x: cx - hw, y: t.footY))
    // Outer left roof rib ascending to outer apex.
    p.addCurve(
        to: apexTop,
        control1: CGPoint(x: cx - hw * 0.84, y: t.apexY + (t.footY - t.apexY) * 0.62),
        control2: CGPoint(x: cx - hw * 0.44, y: t.apexY + (t.footY - t.apexY) * 0.25)
    )
    p.closeSubpath()
    return p
}

/// Inner glass skylight chamber enclosed by the atrium ribs.
func glassChamberPath(_ t: Tune) -> CGPath {
    let cx: CGFloat = 512
    let hw = t.footHalfW
    let rw = t.ribWidth
    let apexInner = CGPoint(x: cx, y: t.apexY + rw * 1.85)
    let p = CGMutablePath()
    p.move(to: apexInner)
    p.addCurve(
        to: CGPoint(x: cx + hw - rw * 1.14, y: t.footY),
        control1: CGPoint(x: cx + hw * 0.24, y: t.apexY + (t.footY - t.apexY) * 0.34),
        control2: CGPoint(x: cx + hw * 0.54, y: t.apexY + (t.footY - t.apexY) * 0.66)
    )
    p.addLine(to: CGPoint(x: cx - hw + rw * 1.14, y: t.footY))
    p.addCurve(
        to: apexInner,
        control1: CGPoint(x: cx - hw * 0.54, y: t.apexY + (t.footY - t.apexY) * 0.66),
        control2: CGPoint(x: cx - hw * 0.24, y: t.apexY + (t.footY - t.apexY) * 0.34)
    )
    p.closeSubpath()
    return p
}

func render(px: Int, plate: Bool = true, lightModeMark: Bool = false) -> CGImage {
    let t = tune(for: px)
    let ctx = CGContext(data: nil, width: px, height: px, bitsPerComponent: 8, bytesPerRow: 0,
                        space: CGColorSpace(name: CGColorSpace.sRGB)!,
                        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    let s = CGFloat(px) / 1024
    ctx.translateBy(x: 0, y: CGFloat(px))
    ctx.scaleBy(x: s, y: -s)
    ctx.setShouldAntialias(true)
    ctx.interpolationQuality = .high

    let plateP = squircle(plateRect, plateRadius)
    if plate {
        // 1. Cast shadow under the macOS icon tile.
        ctx.saveGState()
        ctx.setShadow(offset: CGSize(width: 0, height: -12 * s), blur: 28 * s, color: rgb(0x000000, 0.45))
        ctx.addPath(plateP); ctx.setFillColor(rgb(0x161013)); ctx.fillPath()
        ctx.restoreGState()

        // 2. Obsidian-burgundy lacquer base.
        ctx.saveGState(); ctx.addPath(plateP); ctx.clip()
        linear(ctx, [(0, rgb(0x2D2126)), (0.52, rgb(0x181114)), (1, rgb(0x0D090B))],
               from: CGPoint(x: 512, y: 100), to: CGPoint(x: 512, y: 924))

        // 3. Deep arterial crimson ambient glow radiating from the heart chamber.
        if t.glow {
            radial(ctx, [(0, rgb(0xC8163A, 0.44)), (0.48, rgb(0x880B24, 0.18)), (1, rgb(0x600618, 0))],
                   at: CGPoint(x: 512, y: 600), r: 420)
            // Cool skylight moonlight falling from the top apex.
            radial(ctx, [(0, rgb(0xFFF3EB, 0.10)), (0.65, rgb(0xFFFFFF, 0))],
                   at: CGPoint(x: 512, y: 200), r: 340)
        }

    // 4. Subtle glass skylight vault glow behind the blood chamber (softly feathered at the base, no hard floor cutoff).
        if t.showFacets {
            let chamber = glassChamberPath(t)
            ctx.saveGState()
            ctx.addPath(chamber); ctx.clip()
            linear(ctx, [
                (0.0, rgb(0xFFFFFF, 0.11)),
                (0.28, rgb(0xE83A5A, 0.055)),
                (0.68, rgb(0xB01230, 0.14)),
                (0.92, rgb(0x880B24, 0.05)),
                (1.0, rgb(0x880B24, 0.0))
            ], from: CGPoint(x: 512, y: t.apexY + 90), to: CGPoint(x: 512, y: t.footY))
            // Delicate upper skylight mullion line fading down toward the blood tip.
            let mullion = CGMutablePath()
            mullion.move(to: CGPoint(x: 512, y: t.apexY + 104))
            mullion.addLine(to: CGPoint(x: 512, y: t.dropTipY - 16))
            ctx.saveGState()
            ctx.addPath(mullion)
            ctx.setLineWidth(3.5)
            ctx.replacePathWithStrokedPath()
            ctx.clip()
            linear(ctx, [(0, rgb(0xFFFFFF, 0.22)), (1, rgb(0xFF889C, 0.04))],
                   from: CGPoint(x: 512, y: t.apexY + 104), to: CGPoint(x: 512, y: t.dropTipY - 16))
            ctx.restoreGState()
            ctx.restoreGState()
        }

        // 5. Top lacquer sheen.
        linear(ctx, [(0, rgb(0xFFFFFF, 0.08)), (0.38, rgb(0xFFFFFF, 0))],
               from: CGPoint(x: 512, y: 100), to: CGPoint(x: 512, y: 924))
        ctx.restoreGState()

        // 6. Specular glass rim around the plate.
        if t.rim > 0 {
            ctx.saveGState()
            ctx.addPath(plateP); ctx.clip()
            ctx.addPath(plateP); ctx.setLineWidth(t.rim * 2); ctx.replacePathWithStrokedPath(); ctx.clip()
            linear(ctx, [(0, rgb(0xFFFFFF, 0.34)), (0.20, rgb(0xFFFFFF, 0.10)), (0.58, rgb(0xFFFFFF, 0.0)),
                         (0.95, rgb(0x000000, 0.0)), (1, rgb(0x000000, 0.38))],
                   from: CGPoint(x: 512, y: 100), to: CGPoint(x: 512, y: 924))
            ctx.restoreGState()
        }
    }

    // 7. Architectural Atrium "A" Frame (warm ivory-glass ribs on dark, obsidian-slate on light).
    let archP = atriumArchPath(t)
    ctx.saveGState()
    if plate {
        ctx.setShadow(offset: CGSize(width: 0, height: -10 * s), blur: 22 * s, color: rgb(0x000000, 0.42))
    }
    ctx.addPath(archP)
    ctx.setFillColor(lightModeMark ? rgb(0x231A1D) : rgb(0xF6ECE4))
    ctx.fillPath()
    ctx.restoreGState()

    ctx.saveGState()
    ctx.addPath(archP); ctx.clip()
    if lightModeMark {
        linear(ctx, [(0, rgb(0x3D3035)), (0.55, rgb(0x231A1D)), (1, rgb(0x161012))],
               from: CGPoint(x: 512, y: t.apexY), to: CGPoint(x: 512, y: t.footY))
    } else {
        linear(ctx, [(0, rgb(0xFFFDFB)), (0.48, rgb(0xEFE1D6)), (0.84, rgb(0xD8BFC0)), (1, rgb(0xC59EA6))],
               from: CGPoint(x: 512, y: t.apexY), to: CGPoint(x: 512, y: t.footY))
        // Subtle crimson uplight reflected on the inner faces of the atrium ribs.
        if t.glow {
            radial(ctx, [(0, rgb(0xE0284B, 0.34)), (0.65, rgb(0xB81838, 0.08)), (1, rgb(0xB81838, 0))],
                   at: CGPoint(x: 512, y: 610), r: 280)
        }
    }
    ctx.restoreGState()

    // Crisp inner glass edge highlight on the arch.
    if t.showSpecular && !lightModeMark {
        ctx.saveGState()
        ctx.addPath(archP); ctx.clip()
        ctx.addPath(archP)
        ctx.setLineWidth(4.5)
        ctx.setStrokeColor(rgb(0xFFFFFF, 0.55))
        ctx.strokePath()
        ctx.restoreGState()
    }

    // 8. The Bloody Heart Chamber (suspended glossy arterial blood drop inside the atrium).
    let dropP = bloodDropPath(cx: 512, tipY: t.dropTipY, centerY: t.dropCenterY, r: t.dropRadius)
    ctx.saveGState()
    if plate {
        ctx.setShadow(offset: CGSize(width: 0, height: -12 * s), blur: 32 * s, color: rgb(0xD91038, 0.62))
    }
    ctx.addPath(dropP)
    ctx.setFillColor(rgb(0xC91638))
    ctx.fillPath()
    ctx.restoreGState()

    ctx.saveGState()
    ctx.addPath(dropP); ctx.clip()
    // Deep dimensional arterial blood lacquer.
    linear(ctx, [
        (0.0, rgb(0xFF5672)),
        (0.32, rgb(0xDE1B3E)),
        (0.74, rgb(0x9E0D2A)),
        (1.0, rgb(0x63061A))
    ], from: CGPoint(x: 470, y: t.dropTipY), to: CGPoint(x: 548, y: t.dropCenterY + t.dropRadius))

    // Rich inner arterial core luminescence (gives a living, glassy blood depth).
    radial(ctx, [(0, rgb(0xFF7B90, 0.62)), (0.48, rgb(0xE81C42, 0.18)), (1, rgb(0x800820, 0))],
           at: CGPoint(x: 478, y: t.dropCenterY - t.dropRadius * 0.22), r: t.dropRadius * 1.15)

    // Warm bounce reflection along the lower-right meniscus.
    radial(ctx, [(0, rgb(0xFF6B84, 0.38)), (0.6, rgb(0xFF3E5E, 0.0))],
           at: CGPoint(x: 548, y: t.dropCenterY + t.dropRadius * 0.62), r: t.dropRadius * 0.72)

    // Delicate tapered specular crescent along the upper-left curve (liquid glass refraction).
    if t.showSpecular {
        let r = t.dropRadius
        let cy = t.dropCenterY
        let glint = CGMutablePath()
        let topPt = CGPoint(x: 512 - r * 0.14, y: t.dropTipY + (cy - t.dropTipY) * 0.34)
        let botPt = CGPoint(x: 512 - r * 0.62, y: cy + r * 0.36)
        glint.move(to: topPt)
        // Outer flank of the crescent (thicker near upper shoulder, tapering to fine points).
        glint.addCurve(
            to: botPt,
            control1: CGPoint(x: 512 - r * 0.56, y: cy - r * 0.42),
            control2: CGPoint(x: 512 - r * 0.84, y: cy - r * 0.02)
        )
        // Inner return curve of the crescent.
        glint.addCurve(
            to: topPt,
            control1: CGPoint(x: 512 - r * 0.68, y: cy - r * 0.02),
            control2: CGPoint(x: 512 - r * 0.40, y: cy - r * 0.34)
        )
        glint.closeSubpath()
        ctx.saveGState()
        ctx.addPath(glint); ctx.clip()
        linear(ctx, [
            (0.0, rgb(0xFFF0F3, 0.58)),
            (0.45, rgb(0xFFD6DF, 0.36)),
            (1.0, rgb(0xFF9EB0, 0.06))
        ], from: topPt, to: botPt)
        ctx.restoreGState()
    }
    ctx.restoreGState()

    // Crisp thin ruby glass rim around the blood chamber.
    if t.showSpecular {
        ctx.saveGState()
        ctx.addPath(dropP)
        ctx.setLineWidth(3.0)
        ctx.setStrokeColor(rgb(0xFF8FA2, 0.32))
        ctx.strokePath()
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
let iconset = out + "/Atrium.iconset"
try? FileManager.default.createDirectory(atPath: iconset, withIntermediateDirectories: true)
for base in [16, 32, 128, 256, 512] {
    write(render(px: base), "\(iconset)/icon_\(base)x\(base).png")
    write(render(px: base * 2), "\(iconset)/icon_\(base)x\(base)@2x.png")
}
write(render(px: 1024), out + "/Atrium-1024.png")
write(render(px: 1024, plate: false), out + "/Atrium-mark-1024.png")
write(render(px: 1024, plate: false, lightModeMark: true), out + "/Atrium-mark-light-1024.png")
