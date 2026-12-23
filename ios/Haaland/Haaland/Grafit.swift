import SwiftUI

/// Konus ekraninin paleti (ev panelinin grafit tonlari). Ayarlar ekraninin
/// `Tema`si ayri kalir.
enum Grafit {
    static let zemin      = Color(hex: 0x151311)
    static let yuzey      = Color(hex: 0x23201D)
    static let kabarik    = Color(hex: 0x322E2A)
    static let yazi       = Color(hex: 0xF5F0EA)
    static let soluk      = Color(hex: 0xA59B90)
    static let sonuk      = Color(hex: 0x4A433C)   // bos olcer cubugu, halka izi
    static let iz         = Color(hex: 0x0E0C0B)   // calma cubugu zemini
    static let cizgi      = Color(red: 1, green: 236 / 255, blue: 214 / 255).opacity(0.13)
    /// Mac ana penceresinin baslik cubugu ve ses sutunu zemini, aralarindaki cizgi.
    static let serit      = Color(hex: 0x1B1917)
    static let ayrac      = Color(red: 1, green: 236 / 255, blue: 214 / 255).opacity(0.1)
    /// Kagit beyazi konus dugmesi ve ustundeki murekkep.
    static let kagit      = Color(hex: 0xF5F0EA)
    static let murekkep   = Color(hex: 0x1B1714)
    static let yesil      = Color(hex: 0x8BD8A6)
    static let mercan     = Color(hex: 0xEF8F73)
    static let mercanZemin = Color(hex: 0xEF8F73).opacity(0.16)
    /// Yalniz "dinliyor" (ve logonun yuzu).
    static let leylak     = Color(hex: 0xC4A9BB)
    static let leylakMurekkep = Color(hex: 0x17111A)
    /// Sesli komutun degistirdigi cihazin degeri ("%80"; T3iKapanis, LACevap).
    static let kehribar   = Color(hex: 0xF6C48A)

    // DM Sans: kurulu agirliklar Regular / SemiBold / Bold. Taslaktaki
    // 500 -> SemiBold, 650 -> SemiBold (kucuk) / Bold (buyuk).
    static func normal(_ boy: CGFloat) -> Font { .custom("DMSans-Regular", size: boy) }
    static func yari(_ boy: CGFloat) -> Font { .custom("DMSans-SemiBold", size: boy) }
    static func kalin(_ boy: CGFloat) -> Font { .custom("DMSans-Bold", size: boy) }
}

/// Haaland logosu: beyaz tuy, leylak yuz, iki goz (taslaktaki SVG,
/// viewBox 100x100).
struct HaalandLogo: View {
    var boy: CGFloat = 52

    var body: some View {
        Canvas { ctx, alan in
            let o = alan.width / 100
            func n(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: x * o, y: y * o) }
            var tuy = Path()
            tuy.move(to: n(28, 42))
            tuy.addCurve(to: n(31, 15), control1: n(24, 30), control2: n(27, 20))
            tuy.addCurve(to: n(35, 24), control1: n(32.5, 21), control2: n(35, 24))
            tuy.addCurve(to: n(44, 12), control1: n(35, 24), control2: n(38, 15))
            tuy.addCurve(to: n(46, 22), control1: n(43.5, 18), control2: n(46, 22))
            tuy.addCurve(to: n(57, 13), control1: n(46, 22), control2: n(51, 14))
            tuy.addCurve(to: n(55, 23), control1: n(54, 18), control2: n(55, 23))
            ctx.stroke(tuy, with: .color(Color(hex: 0xF3EFE2)),
                       style: StrokeStyle(lineWidth: 7 * o, lineCap: .round, lineJoin: .round))
            let yuz = Path(roundedRect: CGRect(x: 26 * o, y: 38 * o, width: 44 * o, height: 34 * o),
                           cornerRadius: 13 * o)
            ctx.fill(yuz, with: .color(Grafit.leylak))
            for x in [40.0, 56.0] {
                let r = 5.4 * o
                ctx.fill(Path(ellipseIn: CGRect(x: x * o - r, y: 54 * o - r, width: 2 * r, height: 2 * r)),
                         with: .color(Grafit.leylakMurekkep))
            }
        }
        .frame(width: boy, height: boy)
        .accessibilityLabel("Haaland")
    }
}

/// Yuvarlak kenarli "hap" cerceve: taslaktaki ince cizgili dugmeler (Ev paneli).
struct CizgiHap: ViewModifier {
    func body(content: Content) -> some View {
        content
            .frame(minHeight: 44)
            .overlay(Capsule().strokeBorder(Grafit.cizgi, lineWidth: 1.5))
            .contentShape(Capsule())
    }
}

extension View {
    func cizgiHap() -> some View { modifier(CizgiHap()) }
}
