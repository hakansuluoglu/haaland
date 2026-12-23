import SwiftUI
import WidgetKit
import ActivityKit
import HaalandCore

/// Haaland'in Canli Etkinlik uzantisi (dinliyor / dusunuyor / cevap / kilit
/// ekrani). Uygulama turu yollayinca
/// baslatir, cevapla gunceller, birkac dakika sonra kapanir. Yalniz yazi ve
/// kucuk simge: ses yok, kendi animasyonu yok. Baglanti "Konuş"; Eylem
/// Dugmesiyle dinlerken "Gönder" dugmesi (KonusuGonderNiyeti).
///
/// Ayrica "Haaland’la konuş" kontrolu (Eylem Dugmesi / Denetim Merkezi).
@main
struct HaalandCanliEtkinlikPaketi: WidgetBundle {
    var body: some Widget {
        KonusCanliEtkinligi()
        KonusKontrolDugmesi()
    }
}

struct KonusCanliEtkinligi: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: KonusEtkinligi.self) { baglam in
            KilitEkrani(durum: baglam.state)
                .activityBackgroundTint(Renk.zemin)
                .activitySystemActionForegroundColor(Renk.yazi)
                .widgetURL(UygulamaBaglantisi.konusAdresi)
        } dynamicIsland: { baglam in
            let d = baglam.state
            return DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    HStack(spacing: 8) {
                        LogoSimgesi(boy: 22)
                        if d.asama == .dinliyor {
                            Text("Dinliyor").font(Yazi.kalin(15)).foregroundStyle(Renk.leylak)
                        } else {
                            Text("Haaland").font(Yazi.kalin(15)).foregroundStyle(Renk.yazi)
                        }
                    }
                    .frame(maxHeight: .infinity, alignment: .center)
                    .padding(.leading, 6)
                }
                DynamicIslandExpandedRegion(.trailing) {
                    GenisSag(durum: d)
                        .frame(maxHeight: .infinity, alignment: .center)
                        .padding(.trailing, 6)
                }
                DynamicIslandExpandedRegion(.bottom) {
                    GenisAlt(durum: d)
                        .padding(.horizontal, 6)
                        .padding(.top, 4)
                }
            } compactLeading: {
                KompaktSol(durum: d)
            } compactTrailing: {
                KompaktSag(durum: d)
            } minimal: {
                Minimal(durum: d)
            }
            .widgetURL(UygulamaBaglantisi.konusAdresi)
            .keylineTint(Renk.leylak)
        }
    }
}

// MARK: - palet ve yazi (uygulamadaki Grafit'in ayni tonlari)

enum Renk {
    static let zemin = Color(hex: 0x151311)
    static let yazi = Color(hex: 0xF5F0EA)
    static let soluk = Color(hex: 0x8F867C)
    static let soluk2 = Color(hex: 0xA59B90)
    static let iz = Color(hex: 0x2B2724)
    static let halkaIzi = Color(hex: 0x3A3632)
    static let yesil = Color(hex: 0x8BD8A6)
    static let mercan = Color(hex: 0xEF8F73)
    static let leylak = Color(hex: 0xC4A9BB)
    static let leylakMurekkep = Color(hex: 0x17111A)
    static let kehribar = Color(hex: 0xF6C48A)
    /// Ses dalgasinin bos kalan noktalari (LADinliyor).
    static let dalgaIzi = Color(hex: 0x4A433C)
    static let tuy = Color(hex: 0xF3EFE2)
    static let kagit = Color(hex: 0xF5F0EA)
    static let murekkep = Color(hex: 0x1B1714)
}

enum Yazi {
    static func normal(_ boy: CGFloat) -> Font { .custom("DMSans-Regular", size: boy) }
    static func yari(_ boy: CGFloat) -> Font { .custom("DMSans-SemiBold", size: boy) }
    static func kalin(_ boy: CGFloat) -> Font { .custom("DMSans-Bold", size: boy) }
}

extension Color {
    init(hex: UInt32) {
        self.init(.sRGB,
                  red: Double((hex >> 16) & 0xFF) / 255,
                  green: Double((hex >> 8) & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255)
    }
}

// MARK: - parcalar

/// Kompakt sol: logo (cevapta yaninda durum noktasi), dinlerken mikrofon.
private struct KompaktSol: View {
    let durum: KonusEtkinligi.Durum

    var body: some View {
        switch durum.asama {
        case .dinliyor:
            Image(systemName: "mic")
                .font(.system(size: 15, weight: .semibold))
                .foregroundStyle(Renk.leylak)
        case .dusunuyor, .acGerek:
            LogoSimgesi(boy: 22)
        case .cevap, .sorun:
            HStack(spacing: 6) {
                LogoSimgesi(boy: 22)
                Nokta(iyi: durum.iyi)
            }
        }
    }
}

/// Kompakt sag: dusunurken bekleme halkasi, cevapta degisen cihazin
/// simgesi + degeri ("%80", kehribar; LACevap), degisen yoksa kisa ozet.
private struct KompaktSag: View {
    let durum: KonusEtkinligi.Durum

    var body: some View {
        switch durum.asama {
        case .dinliyor:
            SesCubuklari()
        case .dusunuyor:
            BeklemeHalkasi(boy: 18)
        case .cevap where durum.degisen != nil:
            DegisenEtiketi(ozet: durum.degisen!, boy: 13)
        case .cevap, .sorun, .acGerek:
            Text(durum.kisa)
                .font(Yazi.kalin(13))
                .foregroundStyle(durum.iyi ? Renk.yazi : Renk.mercan)
                .lineLimit(1)
        }
    }
}

/// Degisen cihazin simgesi + degeri (+ "+2"), kehribar.
private struct DegisenEtiketi: View {
    let ozet: KonusEtkinligi.DegisenOzeti
    let boy: CGFloat

    var body: some View {
        HStack(spacing: 4) {
            Image(systemName: ozet.simge)
                .font(.system(size: boy - 2, weight: .semibold))
            Text(ozet.deger)
                .font(Yazi.kalin(boy))
                .lineLimit(1)
                .minimumScaleFactor(0.8)
            if ozet.ek > 0 {
                Text("+\(ozet.ek)")
                    .font(Yazi.yari(boy))
                    .foregroundStyle(Renk.soluk2)
                    .fixedSize()
            }
        }
        .foregroundStyle(Renk.kehribar)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(ozet.yazi)
    }
}

/// Baska bir etkinlikle ayni anda: tek daire.
private struct Minimal: View {
    let durum: KonusEtkinligi.Durum

    var body: some View {
        switch durum.asama {
        case .dinliyor:
            Image(systemName: "mic")
                .font(.system(size: 15, weight: .semibold))
                .foregroundStyle(Renk.leylak)
        case .dusunuyor:
            BeklemeHalkasi(boy: 20)
        case .cevap, .sorun, .acGerek:
            LogoSimgesi(boy: 22)
                .overlay(alignment: .topTrailing) {
                    Nokta(iyi: durum.iyi)
                        .overlay(Circle().stroke(.black, lineWidth: 2))
                        .offset(x: 3, y: -1)
                }
        }
    }
}

/// Genisletilmis sag ust: gecen sure + halka, ya da nokta + saat.
private struct GenisSag: View {
    let durum: KonusEtkinligi.Durum

    var body: some View {
        HStack(spacing: 6) {
            switch durum.asama {
            case .dinliyor:
                Text(timerInterval: durum.zaman...Date.distantFuture, countsDown: false)
                    .font(Yazi.kalin(15))
                    .foregroundStyle(Renk.leylak)
                    .monospacedDigit()
                    .multilineTextAlignment(.trailing)
                    .frame(maxWidth: 56, alignment: .trailing)
            case .dusunuyor:
                Text(timerInterval: durum.zaman...Date.distantFuture, countsDown: false)
                    .font(Yazi.yari(13))
                    .foregroundStyle(Renk.soluk)
                    .monospacedDigit()
                    .multilineTextAlignment(.trailing)
                    .frame(maxWidth: 48, alignment: .trailing)
                BeklemeHalkasi(boy: 18)
            case .cevap, .sorun, .acGerek:
                Nokta(iyi: durum.iyi)
                Text(durum.zaman, format: .dateTime.hour(.twoDigits(amPM: .omitted)).minute(.twoDigits))
                    .font(Yazi.yari(13))
                    .foregroundStyle(Renk.soluk)
            }
        }
    }
}

/// Genisletilmis alt kisim.
private struct GenisAlt: View {
    let durum: KonusEtkinligi.Durum

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            switch durum.asama {
            case .dinliyor:
                DinlemeGovdesi(dalgaBoyu: 30)
            case .dusunuyor:
                Text("Bir saniye…")
                    .font(Yazi.kalin(20))
                    .foregroundStyle(Renk.yazi)
                AsamaCubugu()
                Text("Ulaştı · yazıya dökülüyor · cevap")
                    .font(Yazi.yari(13))
                    .foregroundStyle(Renk.soluk)
            case .cevap, .sorun, .acGerek:
                CevapGovdesi(durum: durum, duyulanBoyu: 13, metinBoyu: 20)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// Duyulan + cevap + "Konuş" baglantisi (genisletilmis ada ve kilit ekrani).
private struct CevapGovdesi: View {
    let durum: KonusEtkinligi.Durum
    let duyulanBoyu: CGFloat
    let metinBoyu: CGFloat

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            VStack(alignment: .leading, spacing: 4) {
                if !durum.duyulan.isEmpty {
                    Text("“\(durum.duyulan)”")
                        .font(Yazi.normal(duyulanBoyu))
                        .foregroundStyle(Renk.soluk)
                        .lineLimit(1)
                }
                Text(durum.metin)
                    .font(Yazi.kalin(metinBoyu))
                    .tracking(-0.2)
                    .foregroundStyle(durum.asama == .sorun ? Renk.mercan : Renk.yazi)
                    .lineLimit(3)
                    .minimumScaleFactor(0.85)
                // Eylem Dugmesinin kendi sorunlari: ne yapmali (izin, duyamadi).
                if let aciklama = durum.aciklama, !aciklama.isEmpty {
                    Text(aciklama)
                        .font(Yazi.yari(duyulanBoyu))
                        .foregroundStyle(Renk.soluk2)
                        .lineLimit(2)
                }
            }
            HStack(alignment: .center, spacing: 10) {
                KonusBaglantisi()
                Spacer(minLength: 0)
                // Degisen cihazin degeri, "Konuş"un hizasinda sagda (genisletilmis
                // ada ve kilit ekrani; kompakttaki hapin buyugu).
                if durum.asama == .cevap, let o = durum.degisen {
                    DegisenEtiketi(ozet: o, boy: 15)
                }
            }
        }
    }
}

/// Tek baglanti: uygulamayi dinlemeye hazir acar.
private struct KonusBaglantisi: View {
    var body: some View {
        Link(destination: UygulamaBaglantisi.konusAdresi) {
            HStack(spacing: 6) {
                Image(systemName: "mic")
                    .font(.system(size: 13, weight: .bold))
                Text("Konuş").font(Yazi.kalin(14))
            }
            .foregroundStyle(Renk.murekkep)
            .padding(.leading, 10)
            .padding(.trailing, 14)
            .frame(height: 36)
            .background(Renk.kagit, in: Capsule())
        }
    }
}

/// Eller serbest kayit (Eylem Dugmesi): duragan ses dalgasi, "Gönder"
/// (kaydi beklemeden yollar) ve "susunca gider" ipucu. LADinliyor'daki
/// "Durdurmak için Haaland’ı aç" satirinin yerine.
private struct DinlemeGovdesi: View {
    let dalgaBoyu: CGFloat

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            SesDalgasi(boy: dalgaBoyu)
            HStack(alignment: .center, spacing: 10) {
                GonderDugmesi()
                Text(KonusEtkinligi.dinlemeIpucu)
                    .font(Yazi.yari(13))
                    .foregroundStyle(Renk.soluk)
                    .lineLimit(1)
                    .minimumScaleFactor(0.85)
                Spacer(minLength: 0)
            }
        }
    }
}

/// "Gönder": `KonusuGonderNiyeti` (uygulamanin surecinde calisir).
private struct GonderDugmesi: View {
    var body: some View {
        Button(intent: KonusuGonderNiyeti()) {
            HStack(spacing: 6) {
                Image(systemName: "arrow.up")
                    .font(.system(size: 13, weight: .bold))
                Text("Gönder").font(Yazi.kalin(14))
            }
            .foregroundStyle(Renk.leylakMurekkep)
            .padding(.leading, 10)
            .padding(.trailing, 14)
            .frame(height: 36)
            .background(Renk.leylak, in: Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityLabel("Gönder")
        .accessibilityHint("Söylediğini şimdi eve yollar")
    }
}

/// LADinliyor'daki ses dalgasi: leylak cubuklar, sonda soluk noktalar.
/// Etkinlikte canli seviye yok (guncelleme siniri): duragan.
private struct SesDalgasi: View {
    let boy: CGFloat
    private static let yukseklikler: [CGFloat] = [4, 6, 11, 18, 13, 24, 32, 22, 16, 26, 35, 29, 18, 12, 20,
                                                  28, 17, 10, 14, 7, 4, 4, 4, 4, 4, 4]
    private static let canli = 20

    var body: some View {
        HStack(alignment: .center, spacing: 0) {
            ForEach(Array(Self.yukseklikler.enumerated()), id: \.offset) { i, y in
                Capsule()
                    .fill(i < Self.canli ? Renk.leylak : Renk.dalgaIzi)
                    .frame(width: 4, height: max(4, y * boy / 40))
                if i < Self.yukseklikler.count - 1 { Spacer(minLength: 2) }
            }
        }
        .frame(height: boy)
        .frame(maxWidth: .infinity)
        .accessibilityHidden(true)
    }
}

/// Kilit ekrani karti (LAKilit).
private struct KilitEkrani: View {
    let durum: KonusEtkinligi.Durum

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                LogoSimgesi(boy: 24)
                if durum.asama == .dinliyor {
                    Text("Dinliyor").font(Yazi.kalin(15)).foregroundStyle(Renk.leylak)
                } else {
                    Text("Haaland").font(Yazi.kalin(15)).foregroundStyle(Renk.yazi)
                }
                Spacer(minLength: 4)
                ustSag
            }
            switch durum.asama {
            case .dinliyor:
                DinlemeGovdesi(dalgaBoyu: 28)
            case .dusunuyor:
                Text("Bir saniye…")
                    .font(Yazi.kalin(20))
                    .foregroundStyle(Renk.yazi)
                AsamaCubugu()
            case .cevap, .sorun, .acGerek:
                CevapGovdesi(durum: durum, duyulanBoyu: 14, metinBoyu: 20)
            }
        }
        .padding(.horizontal, 18)
        .padding(.vertical, 16)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    private var ustSag: some View {
        switch durum.asama {
        case .dinliyor:
            HStack(spacing: 6) {
                Text(timerInterval: durum.zaman...Date.distantFuture, countsDown: false)
                    .font(Yazi.kalin(13))
                    .foregroundStyle(Renk.leylak)
                    .monospacedDigit()
                    .multilineTextAlignment(.trailing)
                    .frame(maxWidth: 48, alignment: .trailing)
                Image(systemName: "mic")
                    .font(.system(size: 13, weight: .semibold))
                    .foregroundStyle(Renk.leylak)
            }
        case .dusunuyor:
            HStack(spacing: 6) {
                Text(timerInterval: durum.zaman...Date.distantFuture, countsDown: false)
                    .font(Yazi.yari(13))
                    .foregroundStyle(Renk.soluk2)
                    .monospacedDigit()
                    .multilineTextAlignment(.trailing)
                    .frame(maxWidth: 48, alignment: .trailing)
                BeklemeHalkasi(boy: 16)
            }
        case .cevap, .sorun, .acGerek:
            HStack(spacing: 8) {
                Nokta(iyi: durum.iyi)
                Text("\(ustYazi) · \(Text(durum.zaman, format: .dateTime.hour(.twoDigits(amPM: .omitted)).minute(.twoDigits)))")
                    .font(Yazi.yari(13))
                    .foregroundStyle(Renk.soluk2)
                    .lineLimit(1)
            }
        }
    }

    private var ustYazi: String {
        switch durum.asama {
        case .sorun: "Sorun"
        case .acGerek: "Bekliyor"
        default: "Cevap geldi"
        }
    }
}

/// Uc parcali asama cubugu: ulasti (yesil) · yaziya dokuluyor · cevap.
private struct AsamaCubugu: View {
    var body: some View {
        HStack(spacing: 4) {
            Capsule().fill(Renk.yesil)
            GeometryReader { alan in
                ZStack(alignment: .leading) {
                    Capsule().fill(Renk.iz)
                    Capsule().fill(Renk.yazi).frame(width: alan.size.width * 0.6)
                }
            }
            Capsule().fill(Renk.iz)
        }
        .frame(height: 4)
        .accessibilityHidden(true)
    }
}

/// Bekleme halkasi: koyu iz + ceyrek beyaz yay (duragan; etkinlikte animasyon yok).
private struct BeklemeHalkasi: View {
    let boy: CGFloat

    var body: some View {
        ZStack {
            Circle().stroke(Renk.halkaIzi, lineWidth: boy * 2.6 / 24)
            Circle().trim(from: 0, to: 0.25)
                .stroke(Renk.yazi, style: StrokeStyle(lineWidth: boy * 2.6 / 24, lineCap: .round))
                .rotationEffect(.degrees(-90))
        }
        .padding(boy * 3 / 24)
        .frame(width: boy, height: boy)
        .accessibilityLabel("Bekliyor")
    }
}

private struct Nokta: View {
    let iyi: Bool
    var body: some View {
        Circle().fill(iyi ? Renk.yesil : Renk.mercan).frame(width: 8, height: 8)
    }
}

private struct SesCubuklari: View {
    var body: some View {
        HStack(spacing: 2.5) {
            ForEach(Array([8.0, 14, 20, 12, 18, 9].enumerated()), id: \.offset) { _, y in
                Capsule().fill(Renk.leylak).frame(width: 3, height: y)
            }
        }
        .accessibilityHidden(true)
    }
}

/// Haaland logosu (tuy + leylak yuz + iki goz), sekillerle: etkinlikte Canvas yerine.
struct LogoSimgesi: View {
    let boy: CGFloat

    var body: some View {
        ZStack {
            LogoTuyu()
                .stroke(Renk.tuy, style: StrokeStyle(lineWidth: 7 * boy / 100, lineCap: .round, lineJoin: .round))
            LogoYuzu().fill(Renk.leylak)
            LogoGozleri().fill(Renk.leylakMurekkep)
        }
        .frame(width: boy, height: boy)
        .accessibilityLabel("Haaland")
    }
}

private struct LogoTuyu: Shape {
    func path(in r: CGRect) -> Path {
        let o = r.width / 100
        func n(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: r.minX + x * o, y: r.minY + y * o) }
        var p = Path()
        p.move(to: n(28, 42))
        p.addCurve(to: n(31, 15), control1: n(24, 30), control2: n(27, 20))
        p.addCurve(to: n(35, 24), control1: n(32.5, 21), control2: n(35, 24))
        p.addCurve(to: n(44, 12), control1: n(35, 24), control2: n(38, 15))
        p.addCurve(to: n(46, 22), control1: n(43.5, 18), control2: n(46, 22))
        p.addCurve(to: n(57, 13), control1: n(46, 22), control2: n(51, 14))
        p.addCurve(to: n(55, 23), control1: n(54, 18), control2: n(55, 23))
        return p
    }
}

private struct LogoYuzu: Shape {
    func path(in r: CGRect) -> Path {
        let o = r.width / 100
        return Path(roundedRect: CGRect(x: r.minX + 26 * o, y: r.minY + 38 * o, width: 44 * o, height: 34 * o),
                    cornerRadius: 13 * o)
    }
}

private struct LogoGozleri: Shape {
    func path(in r: CGRect) -> Path {
        let o = r.width / 100
        var p = Path()
        for x in [40.0, 56.0] {
            let y = 5.4 * o
            p.addEllipse(in: CGRect(x: r.minX + x * o - y, y: r.minY + 54 * o - y, width: 2 * y, height: 2 * y))
        }
        return p
    }
}

#if DEBUG
#Preview("Kilit · cevap", as: .content, using: KonusEtkinligi(baslangic: .now)) {
    KonusCanliEtkinligi()
} contentStates: {
    KonusEtkinligi.cevap(KonusTuru(id: 1, zaman: .now, duyulan: "Tavan ışığını yüzde seksene çıkar",
                                   cevap: "Tavan ışığı yüzde seksende.", durum: .tamam, devam: false,
                                   degisen: [DegisenCihaz(kimlik: "tavan", ad: "Tavan ışığı",
                                                          tur: "isik", ozet: "%80")]))
    KonusEtkinligi.dusunuyor(baslangic: .now.addingTimeInterval(-12))
}

#Preview("Kilit · Eylem Düğmesi", as: .content, using: KonusEtkinligi(baslangic: .now)) {
    KonusCanliEtkinligi()
} contentStates: {
    KonusEtkinligi.dinliyor(baslangic: .now.addingTimeInterval(-4))
    KonusEtkinligi.izinGerek(reddedildi: false, zaman: .now)
    KonusEtkinligi.duyamadi(zaman: .now)
}

#Preview("Ada · genişletilmiş · dinliyor", as: .dynamicIsland(.expanded), using: KonusEtkinligi(baslangic: .now)) {
    KonusCanliEtkinligi()
} contentStates: {
    KonusEtkinligi.dinliyor(baslangic: .now.addingTimeInterval(-4))
    KonusEtkinligi.izinGerek(reddedildi: false, zaman: .now)
}

#Preview("Ada · kompakt", as: .dynamicIsland(.compact), using: KonusEtkinligi(baslangic: .now)) {
    KonusCanliEtkinligi()
} contentStates: {
    KonusEtkinligi.cevap(KonusTuru(id: 1, zaman: .now, duyulan: "Tavan ışığını yüzde seksene çıkar",
                                   cevap: "Tavan ışığı yüzde seksende.", durum: .tamam, devam: false,
                                   degisen: [DegisenCihaz(kimlik: "tavan", ad: "Tavan ışığı",
                                                          tur: "isik", ozet: "%80")]))
}
#endif
