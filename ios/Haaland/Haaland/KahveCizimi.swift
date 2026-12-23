import SwiftUI
import HaalandCore

// Kahve sayfasinin renkleri ve fincan cizimi. Renkler panelin belirtecleri, acik / koyu cift olarak; kahve tonu
// ("krema") yalniz bu cihazda ve yalniz fincanin icinden / makinenin
// "hazir, hazirlaniyor" anlarindan gelir.

/// Acik / koyu renk cifti; sayfanin kokunde `colorScheme`e gore secilir.
struct KahvePaleti {
    let zemin, yuzey, yuzey2, oluk: Color
    let murekkep, murekkep2, cizgi: Color
    let vurgu, vurguUstu: Color
    let iyi: Color
    let sorun, sorunZemin: Color
    let krema, kremaYuva, kremaUstu, kremaYumusak: Color
    let tutDolgu, tutDolguUstu: Color
    let dolumA, dolumB: Color
    let sahneIsik, ortu: Color
    let seramikIsik, seramik, seramikGolge, seramikIc, seramikKenar: Color
    let tabak, tabakGolge, golge: Color
    let cam, camKenar, parilti: Color
    let espresso, kremaA, kremaB, latte, sut, kopuk, su, siyah: Color
    let cikis, cikis2, buhar: Color

    static let koyu = KahvePaleti(
        zemin: Color(hex: 0x151311), yuzey: Color(hex: 0x23201D), yuzey2: Color(hex: 0x322E2A), oluk: Color(hex: 0x0E0C0B),
        murekkep: Color(hex: 0xF5F0EA), murekkep2: Color(hex: 0xA59B90), cizgi: .rgba(255, 236, 214, 0.13),
        vurgu: Color(hex: 0xF5F0EA), vurguUstu: Color(hex: 0x1B1714),
        iyi: Color(hex: 0x8BD8A6),
        sorun: Color(hex: 0xEF8F73), sorunZemin: .rgba(239, 143, 115, 0.16),
        krema: Color(hex: 0xEBB47A), kremaYuva: Color(hex: 0xE3A96C), kremaUstu: Color(hex: 0x2B1607),
        kremaYumusak: .rgba(227, 169, 108, 0.15),
        tutDolgu: Color(hex: 0xE0A468), tutDolguUstu: Color(hex: 0x2B1607),
        dolumA: Color(hex: 0x5B3E28), dolumB: Color(hex: 0x87603E),
        sahneIsik: .rgba(227, 169, 108, 0.17), ortu: .rgba(35, 32, 29, 0.5),
        seramikIsik: Color(hex: 0xFFFDFA), seramik: Color(hex: 0xF3EDE5), seramikGolge: Color(hex: 0xC4B6A6),
        seramikIc: Color(hex: 0xDDD2C5), seramikKenar: .rgba(0, 0, 0, 0.18),
        tabak: Color(hex: 0xECE4DA), tabakGolge: Color(hex: 0xB9AB9B), golge: .rgba(0, 0, 0, 0.38),
        cam: .rgba(255, 246, 236, 0.07), camKenar: .rgba(255, 242, 228, 0.42), parilti: .rgba(255, 255, 255, 0.55),
        espresso: Color(hex: 0x2B190F), kremaA: Color(hex: 0xDC9D5E), kremaB: Color(hex: 0x8A522C),
        latte: Color(hex: 0xC3966A), sut: Color(hex: 0xEFE5D8), kopuk: Color(hex: 0xFFFAF3),
        su: .rgba(150, 196, 228, 0.40), siyah: Color(hex: 0x24150D),
        cikis: Color(hex: 0x3C3631), cikis2: Color(hex: 0x57504A), buhar: .rgba(245, 240, 234, 0.38))

    static let acik = KahvePaleti(
        zemin: Color(hex: 0xEBE8E3), yuzey: Color(hex: 0xFBFAF8), yuzey2: Color(hex: 0xE6E2DC), oluk: Color(hex: 0xD9D4CD),
        murekkep: Color(hex: 0x1D1A17), murekkep2: Color(hex: 0x6E665D), cizgi: .rgba(29, 26, 23, 0.12),
        vurgu: Color(hex: 0x1D1A17), vurguUstu: Color(hex: 0xFBFAF8),
        iyi: Color(hex: 0x2C8A55),
        sorun: Color(hex: 0xC2553A), sorunZemin: .rgba(194, 85, 58, 0.12),
        krema: Color(hex: 0x9A5A22), kremaYuva: Color(hex: 0xE8B37C), kremaUstu: Color(hex: 0x2B1607),
        kremaYumusak: .rgba(196, 128, 62, 0.13),
        tutDolgu: Color(hex: 0x8A5428), tutDolguUstu: Color(hex: 0xFFF8F0),
        dolumA: Color(hex: 0xF1D5B0), dolumB: Color(hex: 0xE6B985),
        sahneIsik: .rgba(232, 170, 104, 0.26), ortu: .rgba(251, 250, 248, 0.5),
        seramikIsik: Color(hex: 0xFFFFFF), seramik: Color(hex: 0xFBF8F4), seramikGolge: Color(hex: 0xD3C7B9),
        seramikIc: Color(hex: 0xE8DFD4), seramikKenar: .rgba(70, 50, 30, 0.20),
        tabak: Color(hex: 0xFFFDFA), tabakGolge: Color(hex: 0xD6CBBD), golge: .rgba(80, 55, 30, 0.18),
        cam: .rgba(255, 255, 255, 0.55), camKenar: .rgba(70, 52, 34, 0.30), parilti: .rgba(255, 255, 255, 0.85),
        espresso: Color(hex: 0x2B190F), kremaA: Color(hex: 0xDC9D5E), kremaB: Color(hex: 0x8A522C),
        latte: Color(hex: 0xC3966A), sut: Color(hex: 0xF6EFE5), kopuk: Color(hex: 0xFFFFFF),
        su: .rgba(120, 176, 214, 0.35), siyah: Color(hex: 0x24150D),
        cikis: Color(hex: 0x4A433D), cikis2: Color(hex: 0x6B635B), buhar: .rgba(110, 102, 93, 0.42))

    static func sec(_ sema: ColorScheme) -> KahvePaleti { sema == .light ? .acik : .koyu }
}

private extension Color {
    static func rgba(_ r: Double, _ g: Double, _ b: Double, _ a: Double) -> Color {
        Color(.sRGB, red: r / 255, green: g / 255, blue: b / 255, opacity: a)
    }
}

extension EnvironmentValues {
    @Entry var kahvePaleti: KahvePaleti = .koyu
}

extension View {
    /// Paleti ortamin renk semasindan secer (sayfa ve kutucuk kokunde).
    func kahvePaletiniSec() -> some View { modifier(KahvePaletiSecici()) }
}

private struct KahvePaletiSecici: ViewModifier {
    @Environment(\.colorScheme) private var sema

    func body(content: Content) -> some View {
        #if DEBUG
        content.environment(\.kahvePaleti, .sec(KahveOnizleme.tema ?? sema))
        #else
        content.environment(\.kahvePaleti, .sec(sema))
        #endif
    }
}

/// Basliklar panelin yuvarlak yazisiyla (ui-rounded), govde sistem yazisiyla.
/// Taslagin olcekleri (12/13/15/17/22/34) iOS metin stillerinin varsayilan
/// boylariyla ayni; stil kullanilinca Dynamic Type da calisir.
enum KahveYazi {
    static func baslik(_ stil: Font.TextStyle, _ agirlik: Font.Weight = .bold) -> Font {
        .system(stil, design: .rounded, weight: agirlik)
    }
    static func govde(_ stil: Font.TextStyle, _ agirlik: Font.Weight = .semibold) -> Font {
        .system(stil, weight: agirlik)
    }
}

// MARK: - fincan

/// Bir icecegin kabi ve icindeki. Cizim yalniz gorseldir; hangi icecegin
/// hangi kapta oldugu bilinmezse gruba gore makul bir kap secilir.
struct FincanTuru: Equatable {
    enum Kap: Equatable {
        case kase(hw: Double, t: Double)
        case silindir(hw: Double, t: Double)
        case cam(hwT: Double, hwB: Double, t: Double)
    }
    enum Ust: Equatable { case krema, siyah, macchiato, kalp }
    enum Katman: Equatable { case sut, kahve, kopuk, latte, su }

    let kap: Kap
    var ust: Ust = .krema
    var katmanlar: [(Katman, Double)] = []

    static func == (a: FincanTuru, b: FincanTuru) -> Bool {
        a.kap == b.kap && a.ust == b.ust && a.katmanlar.map(\.0) == b.katmanlar.map(\.0)
            && a.katmanlar.map(\.1) == b.katmanlar.map(\.1)
    }

    /// Makinenin 13 temel icecegi + bilinen dunya kahveleri; anahtar menudeki
    /// `anahtar` (sunucunun program adi).
    private static let bilinen: [String: FincanTuru] = [
        "Ristretto": .init(kap: .kase(hw: 15, t: 81), ust: .krema),
        "Espresso": .init(kap: .kase(hw: 17, t: 77), ust: .krema),
        "EspressoDoppio": .init(kap: .kase(hw: 20, t: 73), ust: .krema),
        "EspressoMacchiato": .init(kap: .kase(hw: 17, t: 77), ust: .macchiato),
        "Coffee": .init(kap: .silindir(hw: 22, t: 64), ust: .siyah),
        "XLCoffee": .init(kap: .silindir(hw: 25, t: 55), ust: .siyah),
        "CaffeGrande": .init(kap: .kase(hw: 29, t: 67), ust: .siyah),
        "Cappuccino": .init(kap: .kase(hw: 30, t: 68), ust: .kalp),
        "LatteMacchiato": .init(kap: .cam(hwT: 17, hwB: 14, t: 16), katmanlar: [(.sut, 0.46), (.kahve, 0.2), (.kopuk, 0.26)]),
        "CaffeLatte": .init(kap: .cam(hwT: 20, hwB: 16, t: 38), katmanlar: [(.latte, 0.72), (.kopuk, 0.16)]),
        "MilkFroth": .init(kap: .cam(hwT: 19, hwB: 15, t: 46), katmanlar: [(.sut, 0.2), (.kopuk, 0.64)]),
        "WarmMilk": .init(kap: .cam(hwT: 19, hwB: 15, t: 46), katmanlar: [(.sut, 0.8)]),
        "HotWater": .init(kap: .cam(hwT: 19, hwB: 15, t: 46), katmanlar: [(.su, 0.82)]),
        "Americano": .init(kap: .silindir(hw: 22, t: 62), ust: .siyah),
        "DeadEye": .init(kap: .silindir(hw: 24, t: 57), ust: .siyah),
        "FlatWhite": .init(kap: .kase(hw: 24, t: 70), ust: .kalp),
        "Cortado": .init(kap: .cam(hwT: 15, hwB: 13, t: 52), katmanlar: [(.latte, 0.62), (.kopuk, 0.12)]),
        "WienerMelange": .init(kap: .kase(hw: 26, t: 68), ust: .macchiato),
        "Galao": .init(kap: .cam(hwT: 17, hwB: 14, t: 22), katmanlar: [(.latte, 0.72), (.kopuk, 0.18)]),
        "CafeConLeche": .init(kap: .kase(hw: 27, t: 68), ust: .kalp),
    ]

    static func icin(_ anahtar: String?, grup: KahveGrubu? = nil) -> FincanTuru {
        if let anahtar {
            // "CoffeeWorld.FlatWhite" gibi onekli adlarda son parca da denenir.
            let son = anahtar.split(separator: ".").last.map(String.init) ?? anahtar
            if let t = bilinen[anahtar] ?? bilinen[son] { return t }
        }
        switch grup {
        case .sutlu: return bilinen["CaffeLatte"]!
        case .suSut: return bilinen["WarmMilk"]!
        default: return .init(kap: .silindir(hw: 22, t: 64), ust: .siyah)
        }
    }
}

/// Hazirlanirken akan sivinin rengi.
enum AkisRengi { case kahve, sut, su }

/// Tasarimdaki parametrik fincan (120 birimlik kutu). `en` en buyuk boyuttur;
/// `olcek` gercek oranlari korumak icin ust sinir (kucuk fincan kucuk kalir).
struct FincanCizimi: View {
    @Environment(\.kahvePaleti) private var p
    @Environment(\.accessibilityReduceMotion) private var hareketAzalt
    let tur: FincanTuru
    var en: CGFloat = 50
    var olcek: CGFloat = 9
    var tabakli = true
    var buhar = false
    var akis: AkisRengi? = nil

    private struct Kutu { let x0, y0, w, h: Double }

    private var kutu: Kutu {
        var x0: Double, x1: Double, y0: Double, y1: Double
        switch tur.kap {
        case .kase(let hw, let t), .silindir(let hw, let t):
            x0 = tabakli ? 14 : 60 - hw - 4
            x1 = tabakli ? 108 : 60 + hw + 15
            y0 = t - hw * 0.28 - 3
            y1 = tabakli ? 110 : 104
        case .cam(let hwT, _, let t):
            x0 = 60 - hwT - 7
            x1 = 60 + hwT + 7
            y0 = t - 5
            y1 = 106
        }
        if buhar { y0 -= 22 }
        if akis != nil { y0 = -42; x0 = min(x0, 34); x1 = max(x1, 86) }
        return Kutu(x0: x0, y0: y0, w: x1 - x0, h: y1 - y0)
    }

    private var carpan: Double { min(Double(olcek), Double(en) / max(kutu.w, kutu.h)) }

    var body: some View {
        let k = kutu
        let c = carpan
        let hareketli = (buhar || akis != nil) && !hareketAzalt
        TimelineView(.animation(minimumInterval: 1 / 30, paused: !hareketli)) { zaman in
            let an = hareketli ? zaman.date.timeIntervalSinceReferenceDate : 0
            Canvas { ctx, _ in
                ctx.scaleBy(x: c, y: c)
                ctx.translateBy(x: -k.x0, y: -k.y0)
                ciz(&ctx, an: an)
            }
        }
        .frame(width: k.w * c, height: k.h * c)
        .accessibilityHidden(true)
    }

    // MARK: cizim

    private func elips(_ cx: Double, _ cy: Double, _ rx: Double, _ ry: Double) -> Path {
        Path(ellipseIn: CGRect(x: cx - rx, y: cy - ry, width: 2 * rx, height: 2 * ry))
    }

    private func ciz(_ ctx: inout GraphicsContext, an: Double) {
        let sviY: Double
        switch tur.kap {
        case .kase(let hw, let t):
            sviY = seramik(&ctx, hw: hw, t: t, kase: true)
        case .silindir(let hw, let t):
            sviY = seramik(&ctx, hw: hw, t: t, kase: false)
        case .cam(let hwT, let hwB, let t):
            sviY = cam(&ctx, hwT: hwT, hwB: hwB, t: t)
        }
        if let akis { akisCiz(&ctx, renk: akis, sviY: sviY, an: an) }
        if buhar {
            let t: Double
            switch tur.kap {
            case .kase(_, let tt), .silindir(_, let tt), .cam(_, _, let tt): t = tt
            }
            buharCiz(&ctx, y: t - 5, an: an)
        }
    }

    private func seramik(_ ctx: inout GraphicsContext, hw: Double, t: Double, kase: Bool) -> Double {
        let L = 60 - hw, R = 60 + hw, b = 97.0, h = b - t, ry = hw * 0.28
        if tabakli {
            ctx.fill(elips(63, 106, 47, 6), with: .color(p.golge))
            ctx.fill(elips(60, 101.5, 45, 8.6), with: .color(p.tabakGolge))
            ctx.fill(elips(60, 100, 43.5, 7.2), with: .color(p.tabak))
            ctx.fill(elips(60, 99.6, hw * 0.82, 3.6), with: .color(p.seramikIc.opacity(0.55)))
        } else {
            ctx.fill(elips(62, 99, hw + 6, 4.5), with: .color(p.golge))
        }
        // kulp
        let kx = R - (kase ? 3 : 1.5)
        var kulp = Path()
        kulp.move(to: CGPoint(x: kx, y: t + h * 0.2))
        kulp.addCurve(to: CGPoint(x: kx - 2, y: t + h * 0.66),
                      control1: CGPoint(x: R + 15, y: t + h * 0.1), control2: CGPoint(x: R + 15, y: t + h * 0.74))
        ctx.stroke(kulp, with: .color(p.seramikGolge), style: StrokeStyle(lineWidth: 6, lineCap: .round))
        var kulpIc = Path()
        kulpIc.move(to: CGPoint(x: kx + 1, y: t + h * 0.24))
        kulpIc.addCurve(to: CGPoint(x: kx - 1, y: t + h * 0.6),
                        control1: CGPoint(x: R + 11, y: t + h * 0.17), control2: CGPoint(x: R + 11, y: t + h * 0.64))
        ctx.stroke(kulpIc, with: .color(p.seramik.opacity(0.9)), style: StrokeStyle(lineWidth: 2.4, lineCap: .round))
        // govde
        var govde = Path()
        govde.move(to: CGPoint(x: L, y: t))
        if kase {
            govde.addCurve(to: CGPoint(x: 60, y: b), control1: CGPoint(x: L, y: t + h * 0.82),
                           control2: CGPoint(x: 60 - hw * 0.5, y: b))
            govde.addCurve(to: CGPoint(x: R, y: t), control1: CGPoint(x: 60 + hw * 0.5, y: b),
                           control2: CGPoint(x: R, y: t + h * 0.82))
        } else {
            govde.addLine(to: CGPoint(x: L + 1.5, y: b - 8))
            govde.addQuadCurve(to: CGPoint(x: L + 10, y: b), control: CGPoint(x: L + 2, y: b))
            govde.addLine(to: CGPoint(x: R - 10, y: b))
            govde.addQuadCurve(to: CGPoint(x: R - 1.5, y: b - 8), control: CGPoint(x: R - 2, y: b))
            govde.addLine(to: CGPoint(x: R, y: t))
        }
        govde.closeSubpath()
        ctx.fill(govde, with: .linearGradient(
            Gradient(colors: [p.seramikIsik, p.seramik, p.seramikGolge]),
            startPoint: CGPoint(x: L, y: 0), endPoint: CGPoint(x: R, y: 0)))
        ctx.stroke(govde, with: .color(p.seramikKenar), lineWidth: 0.8)
        var parilti = Path()
        parilti.move(to: CGPoint(x: L + 5, y: t + 6))
        parilti.addCurve(to: CGPoint(x: L + 14, y: b - 5), control1: CGPoint(x: L + 5, y: t + h * 0.55),
                         control2: CGPoint(x: L + 9, y: t + h * 0.8))
        ctx.stroke(parilti, with: .color(p.parilti.opacity(0.7)), style: StrokeStyle(lineWidth: 3.2, lineCap: .round))
        // agiz + sivi
        let agiz = elips(60, t, hw, ry)
        ctx.fill(agiz, with: .color(p.seramikIc))
        ctx.stroke(agiz, with: .color(p.seramikKenar), lineWidth: 0.8)
        let lr = hw - 3, lry = lr * 0.28, ly = t + 1
        let kremaDolgu = GraphicsContext.Shading.radialGradient(
            Gradient(colors: [p.kremaA, p.kremaB]),
            center: CGPoint(x: 60 - lr + 2 * lr * 0.42, y: ly - lry + 2 * lry * 0.38),
            startRadius: 0, endRadius: lr * 1.5)
        switch tur.ust {
        case .krema:
            ctx.fill(elips(60, ly, lr, lry), with: kremaDolgu)
            ctx.fill(elips(60 - lr * 0.25, ly - lry * 0.2, lr * 0.28, lry * 0.32), with: .color(p.kopuk.opacity(0.18)))
        case .siyah:
            ctx.fill(elips(60, ly, lr, lry), with: .color(p.kremaB))
            ctx.fill(elips(60, ly + 0.3, lr * 0.84, lry * 0.8), with: .color(p.siyah))
        case .macchiato:
            ctx.fill(elips(60, ly, lr, lry), with: kremaDolgu)
            ctx.fill(elips(59, ly, lr * 0.5, lry * 0.55), with: .color(p.kopuk))
        case .kalp:
            ctx.fill(elips(60, ly, lr, lry), with: .color(p.kremaB))
            ctx.fill(elips(60, ly, lr * 0.9, lry * 0.88), with: .color(p.kopuk))
            let o2 = lr / 24
            ctx.fill(kalp(merkez: CGPoint(x: 60, y: ly + 0.4), sx: o2, sy: o2 * 0.3), with: .color(p.latte))
            ctx.fill(kalp(merkez: CGPoint(x: 60, y: ly + 0.4), sx: o2 * 0.55, sy: o2 * 0.55 * 0.3), with: .color(p.kopuk))
        }
        var kenar = Path()
        kenar.move(to: CGPoint(x: L + 1.5, y: t + 1.4))
        kenar.addQuadCurve(to: CGPoint(x: 60 - hw * 0.15, y: t - ry + 0.5),
                           control: CGPoint(x: L + hw * 0.18, y: t - ry * 0.95))
        ctx.stroke(kenar, with: .color(p.parilti), style: StrokeStyle(lineWidth: 2, lineCap: .round))
        return ly
    }

    private func kalp(merkez: CGPoint, sx: Double, sy: Double) -> Path {
        func n(_ x: Double, _ y: Double) -> CGPoint { CGPoint(x: merkez.x + x * sx, y: merkez.y + y * sy) }
        var yol = Path()
        yol.move(to: n(0, 10))
        yol.addCurve(to: n(0, -5), control1: n(-14, 1), control2: n(-11, -12))
        yol.addCurve(to: n(0, 10), control1: n(11, -12), control2: n(14, 1))
        yol.closeSubpath()
        return yol
    }

    private func katmanRengi(_ k: FincanTuru.Katman) -> Color {
        switch k {
        case .sut: p.sut
        case .kahve: p.kremaB
        case .kopuk: p.kopuk
        case .latte: p.latte
        case .su: p.su
        }
    }

    private func cam(_ ctx: inout GraphicsContext, hwT: Double, hwB: Double, t: Double) -> Double {
        let b = 100.0, Lt = 60 - hwT, Rt = 60 + hwT, Lb = 60 - hwB, Rb = 60 + hwB
        let it = b - 6, iH = it - (t + 4)
        let toplam = tur.katmanlar.reduce(0) { $0 + $1.1 }
        let y0 = it - iH * toplam
        func enY(_ y: Double) -> Double { hwB + (hwT - hwB) * (b - y) / (b - t) }

        ctx.fill(elips(62, b + 3, hwB + 14, 5), with: .color(p.golge))
        var govde = Path()
        govde.addLines([CGPoint(x: Lt, y: t), CGPoint(x: Lb, y: b), CGPoint(x: Rb, y: b), CGPoint(x: Rt, y: t)])
        govde.closeSubpath()
        ctx.fill(govde, with: .color(p.cam))
        ctx.stroke(govde, with: .color(p.camKenar), style: StrokeStyle(lineWidth: 1.3, lineJoin: .round))
        if toplam > 0 {
            // Katman gecisleri yumusak: degrade duraklari katmanlardan.
            var duraklar: [Gradient.Stop] = []
            var birikim = 0.0
            let yum = 0.035
            for (i, (katman, oran)) in tur.katmanlar.enumerated() {
                let alt = birikim / toplam, ustu = (birikim + oran) / toplam
                let renk = katmanRengi(katman)
                duraklar.append(.init(color: renk, location: 1 - ustu + (i == tur.katmanlar.count - 1 ? 0 : yum)))
                duraklar.append(.init(color: renk, location: 1 - alt - (i == 0 ? 0 : yum)))
                birikim += oran
            }
            duraklar.sort { $0.location < $1.location }
            var kirp = Path()
            kirp.addLines([CGPoint(x: Lt + 2.3, y: t), CGPoint(x: Lb + 2.5, y: it),
                           CGPoint(x: Rb - 2.5, y: it), CGPoint(x: Rt - 2.3, y: t)])
            kirp.closeSubpath()
            var ic = ctx
            ic.clip(to: kirp)
            ic.fill(Path(CGRect(x: 0, y: y0, width: 120, height: it - y0)),
                    with: .linearGradient(Gradient(stops: duraklar), startPoint: CGPoint(x: 0, y: y0),
                                          endPoint: CGPoint(x: 0, y: it)))
            if let son = tur.katmanlar.last?.0 {
                ctx.fill(elips(60, y0, enY(y0) - 2.4, 2.4), with: .color(katmanRengi(son)))
            }
        }
        var taban = Path()
        taban.addLines([CGPoint(x: Lb + 0.4, y: it), CGPoint(x: Rb - 0.4, y: it), CGPoint(x: Rb, y: b), CGPoint(x: Lb, y: b)])
        taban.closeSubpath()
        ctx.fill(taban, with: .color(p.camKenar.opacity(0.55)))
        ctx.stroke(elips(60, t, hwT, 2.8), with: .color(p.camKenar), lineWidth: 1.2)
        var parilti = Path()
        parilti.move(to: CGPoint(x: Lt + 5.5, y: t + 7))
        parilti.addLine(to: CGPoint(x: Lb + 5, y: b - 12))
        ctx.stroke(parilti, with: .color(p.parilti), style: StrokeStyle(lineWidth: 2, lineCap: .round))
        return toplam > 0 ? y0 : it
    }

    private func akisCiz(_ ctx: inout GraphicsContext, renk: AkisRengi, sviY: Double, an: Double) {
        ctx.fill(Path(roundedRect: CGRect(x: 36, y: -42, width: 48, height: 14), cornerRadius: 6), with: .color(p.cikis2))
        ctx.fill(Path(roundedRect: CGRect(x: 36, y: -36, width: 48, height: 8), cornerRadius: 4), with: .color(p.cikis))
        ctx.fill(Path(roundedRect: CGRect(x: 49, y: -29, width: 8, height: 7), cornerRadius: 2.5), with: .color(p.cikis))
        ctx.fill(Path(roundedRect: CGRect(x: 63, y: -29, width: 8, height: 7), cornerRadius: 2.5), with: .color(p.cikis))
        let akisRenk: Color = switch renk {
        case .kahve: p.kremaB
        case .sut: p.sut
        case .su: p.su
        }
        let evre = -(an.truncatingRemainder(dividingBy: 0.45) / 0.45) * 14
        for (a, b2) in [(53.0, 54.5), (67.0, 65.5)] {
            var yol = Path()
            yol.move(to: CGPoint(x: a, y: -22))
            yol.addLine(to: CGPoint(x: b2, y: sviY - 1))
            ctx.stroke(yol, with: .color(akisRenk), style: StrokeStyle(lineWidth: 2.8, lineCap: .round))
            ctx.stroke(yol, with: .color(p.parilti.opacity(0.7)),
                       style: StrokeStyle(lineWidth: 1.2, lineCap: .round, dash: [3, 11], dashPhase: evre))
        }
    }

    private func buharCiz(_ ctx: inout GraphicsContext, y: Double, an: Double) {
        let yollar: [(Double, Double, Int)] = [(50, y, 1), (60, y - 2, 2), (70, y, 1)]
        for (i, (x, y0, parca)) in yollar.enumerated() {
            // 2,8 sn dongu; her tel 0,9 sn arayla. Hareket azaltilmissa sabit.
            let evre = ((an + Double(i) * 0.9).truncatingRemainder(dividingBy: 2.8)) / 2.8
            let opaklik = an == 0 ? 0.8 : (evre < 0.4 ? evre / 0.4 : 1 - (evre - 0.4) / 0.6)
            let kayma = an == 0 ? 0 : 4 - 12 * evre
            var yol = Path()
            var yy = y0 + kayma
            yol.move(to: CGPoint(x: x, y: yy))
            for _ in 0..<parca {
                yol.addCurve(to: CGPoint(x: x, y: yy - 13), control1: CGPoint(x: x - 4, y: yy - 5),
                             control2: CGPoint(x: x + 4, y: yy - 8))
                yy -= 13
            }
            ctx.stroke(yol, with: .color(p.buhar.opacity(opaklik)),
                       style: StrokeStyle(lineWidth: 2.2, lineCap: .round))
        }
    }
}

// MARK: - kucuk cizimler

/// Sertlik cekirdegi (panelin cekirdek simgesi): dolu ya da bos.
struct Cekirdek: View {
    @Environment(\.kahvePaleti) private var p
    var dolu: Bool
    var boy: CGFloat = 30

    var body: some View {
        Canvas { ctx, alan in
            let o = alan.width / 24
            ctx.translateBy(x: 12 * o, y: 12 * o)
            ctx.rotate(by: .degrees(-32))
            let govde = Path(ellipseIn: CGRect(x: -6.3 * o, y: -8.8 * o, width: 12.6 * o, height: 17.6 * o))
            var cizgi = Path()
            cizgi.move(to: CGPoint(x: 0, y: -8.4 * o))
            cizgi.addCurve(to: CGPoint(x: 0, y: 0), control1: CGPoint(x: -2.7 * o, y: -5.6 * o),
                           control2: CGPoint(x: -2.7 * o, y: -2.8 * o))
            cizgi.addCurve(to: CGPoint(x: 0, y: 8.4 * o), control1: CGPoint(x: 2.7 * o, y: 2.8 * o),
                           control2: CGPoint(x: 2.7 * o, y: 5.6 * o))
            if dolu {
                ctx.fill(govde, with: .color(p.kremaYuva))
                ctx.stroke(cizgi, with: .color(p.kremaUstu.opacity(0.7)), style: StrokeStyle(lineWidth: 1.6 * o, lineCap: .round))
            } else {
                ctx.stroke(govde, with: .color(p.murekkep2.opacity(0.55)), lineWidth: 1.6 * o)
                ctx.stroke(cizgi, with: .color(p.murekkep2.opacity(0.55)), style: StrokeStyle(lineWidth: 1.6 * o, lineCap: .round))
            }
        }
        .frame(width: boy, height: boy)
        .accessibilityHidden(true)
    }
}

/// Jetondaki kucuk cekirdek dizisi.
struct MiniCekirdekler: View {
    @Environment(\.kahvePaleti) private var p
    let dolu: Int
    let toplam: Int

    var body: some View {
        HStack(spacing: 1) {
            ForEach(0..<max(toplam, 0), id: \.self) { i in
                Ellipse()
                    .fill(i < dolu ? p.kremaYuva : .clear)
                    .overlay(Ellipse().strokeBorder(i < dolu ? .clear : p.murekkep2.opacity(0.6), lineWidth: 1.2))
                    .frame(width: 6, height: 8)
                    .rotationEffect(.degrees(-30))
            }
        }
        .accessibilityHidden(true)
    }
}

/// Sut oranini gosteren kucuk bardak: kopuk, sut, kahve katmanlari.
struct SutOraniBardagi: View {
    @Environment(\.kahvePaleti) private var p
    /// 0-1 arasi sut payi.
    let sut: Double

    var body: some View {
        VStack(spacing: 0) {
            p.kopuk.frame(height: 7)
            p.sut.frame(height: 37 * max(min(sut, 1), 0))
            p.kremaB
        }
        .frame(width: 30, height: 44)
        .clipShape(UnevenRoundedRectangle(topLeadingRadius: 5, bottomLeadingRadius: 9,
                                          bottomTrailingRadius: 9, topTrailingRadius: 5))
        .overlay(UnevenRoundedRectangle(topLeadingRadius: 5, bottomLeadingRadius: 9,
                                        bottomTrailingRadius: 9, topTrailingRadius: 5)
            .strokeBorder(p.camKenar, lineWidth: 1.3))
        .padding(.bottom, 8)
        .accessibilityHidden(true)
    }
}

/// Satira sigmayan ogeleri alt satira gecirir (jetonlar, haplar).
struct AkisDuzeni: Layout {
    var bosluk: CGFloat = 6

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let en = proposal.width ?? .infinity
        var x: CGFloat = 0, y: CGFloat = 0, satir: CGFloat = 0, enGenis: CGFloat = 0
        for s in subviews {
            let boy = s.sizeThatFits(.unspecified)
            if x > 0 && x + boy.width > en {
                y += satir + bosluk
                x = 0
                satir = 0
            }
            x += boy.width + bosluk
            satir = max(satir, boy.height)
            enGenis = max(enGenis, x - bosluk)
        }
        return CGSize(width: proposal.width ?? enGenis, height: y + satir)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var x = bounds.minX, y = bounds.minY, satir: CGFloat = 0
        for s in subviews {
            let boy = s.sizeThatFits(.unspecified)
            if x > bounds.minX && x + boy.width > bounds.maxX {
                y += satir + bosluk
                x = bounds.minX
                satir = 0
            }
            s.place(at: CGPoint(x: x, y: y), proposal: ProposedViewSize(boy))
            x += boy.width + bosluk
            satir = max(satir, boy.height)
        }
    }
}
