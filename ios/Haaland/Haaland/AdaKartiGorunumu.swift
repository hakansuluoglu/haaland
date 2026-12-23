#if os(iOS)
import SwiftUI
import HaalandCore

/// Geri bildirim karti (dinliyor / dusunuyor / cevap / kapanis; adali ve
/// adasiz iPhone icin ayri yerlesim). Adali
/// cihazda kart adanin gercek yerinden siyah olarak genisler; ilk satir
/// adanin iki yanina oturur. Cevabin sesi bitince once "ozet" hapina, sonra
/// adaya toplanir. Karta dokunmak ya da yukari itmek ayni yoldan kapatir.
struct AdaKartiKatmani: View {
    let kart: AdaKarti.Hal
    let ada: AdaCercevesi?
    let ustBosluk: CGFloat
    let ekranGenisligi: CGFloat
    let kapat: () -> Void

    var body: some View {
        if let ada {
            AdaliKart(kart: kart, ada: ada, ekranGenisligi: ekranGenisligi, kapat: kapat)
        } else {
            InenKart(kart: kart, ustBosluk: ustBosluk, kapat: kapat)
        }
    }
}

/// Kartin renkleri: adada saf siyah; ikincil yazi biraz daha koyu.
enum AdaRenk {
    static let zemin = Color.black
    static let soluk = Color(hex: 0x8F867C)
    static let iz = Color(hex: 0x2B2724)
    static let halkaIzi = Color(hex: 0x3A3632)
    static let inenZemin = Color(hex: 0x0B0A09)
}

// MARK: - adali

private struct AdaliKart: View {
    let kart: AdaKarti.Hal
    let ada: AdaCercevesi
    let ekranGenisligi: CGFloat
    let kapat: () -> Void
    /// Kart adaya toplandiktan sonra cizim gorunmez olur (siyah zaten donanimin adasi).
    @State private var gorunur = false

    private var acik: Bool {
        switch kart {
        case .dinliyor, .dusunuyor, .cevap, .sorun: true
        case .kapali, .ozet: false
        }
    }

    private var genislik: CGFloat {
        switch kart {
        case .kapali: ada.genislik
        case .ozet(let tur): min(ekranGenisligi - 16, ada.genislik + 2 * Self.ozetYani(tur))
        default: ekranGenisligi - 16
        }
    }

    /// Ozet hapinda adanin bir yaninin genisligi. Taslakta 230 ("%80" icin);
    /// "Tamam" gibi yazilar da sigsin diye en az 87 pt. Uzun deger
    /// ("Kademe 1 +2") yani genisletir, en cok 140 pt.
    static func ozetYani(_ tur: KonusTuru) -> CGFloat {
        guard let o = KonusEtkinligi.degisenOzeti(tur) else { return 87 }
        // sag bosluk 12 + simge ~16 + aralik 5 + yazi (13 pt kalin ~8 pt/harf) + pay
        return min(140, max(87, 12 + 16 + 5 + CGFloat(o.yazi.count) * 8 + 6))
    }

    private var kose: CGFloat { acik ? 40 : ada.yukseklik / 2 }

    var body: some View {
        VStack(spacing: 0) {
            // Hep cizilir: kapaliyken adanin boyunda ve (toplanma bitince)
            // gorunmez; acilirken adanin yerinden buyur.
            Group {
                VStack(spacing: 0) {
                    AdaBasligi(kart: kart, adaGenisligi: ada.genislik,
                               ozetYani: (genislik - ada.genislik) / 2)
                        .frame(height: ada.yukseklik)
                    if acik {
                        KartGovdesi(kart: kart, adali: true)
                            .padding(.horizontal, 18)
                            .padding(.top, 8)
                            .padding(.bottom, 16)
                            .transition(.opacity.animation(.easeOut(duration: 0.18)))
                    }
                }
                .frame(width: genislik, height: acik ? nil : ada.yukseklik, alignment: .top)
                .background(AdaRenk.zemin, in: RoundedRectangle(cornerRadius: kose, style: .continuous))
                .clipShape(RoundedRectangle(cornerRadius: kose, style: .continuous))
                .shadow(color: .black.opacity(acik ? 0.55 : 0), radius: 24, y: 18)
                .contentShape(RoundedRectangle(cornerRadius: kose, style: .continuous))
                .onTapGesture { kapanabilir ? kapat() : () }
                .gesture(
                    DragGesture(minimumDistance: 12).onEnded { d in
                        if d.translation.height < -24, kapanabilir { kapat() }
                    }
                )
                .environment(\.colorScheme, .dark)
            }
            .opacity(kart != .kapali || gorunur ? 1 : 0)
            .allowsHitTesting(kart != .kapali)
        }
        .frame(maxWidth: .infinity, alignment: .top)
        .padding(.top, ada.y)
        .task(id: kart) {
            if kart != .kapali {
                gorunur = true
                return
            }
            // Adaya kuculme bittikten sonra kalkar (yeni hal gelirse gorev iptal).
            try? await Task.sleep(for: .milliseconds(550))
            if !Task.isCancelled { gorunur = false }
        }
        .accessibilityElement(children: .contain)
    }

    private var kapanabilir: Bool {
        switch kart {
        case .cevap, .ozet, .sorun: true
        default: false
        }
    }
}

/// Adanin iki yani: solda logo (+ hal yazisi), sagda sure / durum.
private struct AdaBasligi: View {
    @Environment(KonusDenetcisi.self) private var denetci
    let kart: AdaKarti.Hal
    let adaGenisligi: CGFloat
    /// Ozet hapinda adanin bir yani (yazi adanin altina tasmasin).
    var ozetYani: CGFloat = 87

    var body: some View {
        switch kart {
        case .kapali:
            Color.clear
        case .ozet(let tur):
            HStack(spacing: 0) {
                HaalandLogo(boy: 24)
                Spacer(minLength: 0)
                OzetYazisi(tur: tur)
                    .frame(maxWidth: max(40, ozetYani - 16), alignment: .trailing)
            }
            .padding(.leading, 8)
            .padding(.trailing, 12)
            .transition(.opacity)
        default:
            HStack(spacing: 0) {
                HStack(spacing: 8) {
                    HaalandLogo(boy: 26)
                    if case .dinliyor = kart {
                        Text("Dinliyor").font(Grafit.kalin(15)).foregroundStyle(Grafit.leylak)
                            .lineLimit(1).fixedSize()
                    }
                }
                .frame(width: 108, alignment: .leading)
                Spacer(minLength: 0)
                SagYan(kart: kart)
                    .frame(width: 108, alignment: .trailing)
            }
            .padding(.leading, 14)
            .padding(.trailing, 16)
        }
    }
}

/// Basligin sag yani (adali ve adasiz kart ortak).
private struct SagYan: View {
    @Environment(KonusDenetcisi.self) private var denetci
    let kart: AdaKarti.Hal

    var body: some View {
        switch kart {
        case .dinliyor:
            TimelineView(.periodic(from: .now, by: 0.25)) { z in
                let gecen = denetci.kayitBaslangici.map { max(0, z.date.timeIntervalSince($0)) } ?? 0
                Text(DinliyorAlani.sure(gecen))
                    .font(Grafit.kalin(15))
                    .monospacedDigit()
                    .foregroundStyle(Grafit.leylak)
            }
        case .dusunuyor:
            HStack(spacing: 6) {
                DusunmeSuresi()
                DonenHalka(boy: 18)
            }
        case .cevap(let tur), .ozet(let tur):
            HStack(spacing: 6) {
                Circle().fill(KonusEtkinligi.iyiMi(tur) ? Grafit.yesil : Grafit.mercan)
                    .frame(width: 8, height: 8)
                Text(denetci.calici.caliyor ? "Ahmet okuyor" : (KonusEtkinligi.iyiMi(tur) ? "Bitti" : KonusEtkinligi.kisaOzet(tur)))
                    .font(Grafit.yari(13))
                    .foregroundStyle(AdaRenk.soluk)
                    .lineLimit(1)
            }
        case .sorun(let s):
            HStack(spacing: 6) {
                Circle().strokeBorder(Grafit.mercan, lineWidth: 1.5).frame(width: 8, height: 8)
                Text(s.durumYazisi)
                    .font(Grafit.yari(13))
                    .foregroundStyle(Grafit.mercan)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
            }
        case .kapali:
            EmptyView()
        }
    }
}

/// Ozet hapinin sag yani (T3iKapanis 2): turda bir cihaz degistiyse onun
/// simgesi + yeni degeri ("%80", kehribar); degismediyse durum noktasi +
/// kisa yazi ("Tamam", "Soru").
private struct OzetYazisi: View {
    let tur: KonusTuru

    var body: some View {
        if let o = KonusEtkinligi.degisenOzeti(tur) {
            DegisenEtiketi(ozet: o, boy: 13)
                .accessibilityLabel([tur.degisen.first?.ad ?? "", o.yazi]
                    .filter { !$0.isEmpty }.joined(separator: " "))
        } else {
            HStack(spacing: 5) {
                Circle().fill(KonusEtkinligi.iyiMi(tur) ? Grafit.yesil : Grafit.mercan).frame(width: 7, height: 7)
                Text(KonusEtkinligi.kisaOzet(tur))
                    .font(Grafit.kalin(13))
                    .foregroundStyle(Grafit.yazi)
                    .lineLimit(1)
            }
            .fixedSize()
        }
    }
}

/// Degisen cihazin simgesi + degeri (+ "+2"), kehribar. Tasarimda simge
/// ince cizgili 13 pt; SF Symbol yari kalin, yaziyla ayni boyda.
struct DegisenEtiketi: View {
    let ozet: KonusEtkinligi.DegisenOzeti
    let boy: CGFloat

    var body: some View {
        HStack(spacing: 5) {
            Image(systemName: ozet.simge)
                .font(.system(size: boy - 1, weight: .semibold))
                .accessibilityHidden(true)
            Text(ozet.deger)
                .font(Grafit.kalin(boy))
                .lineLimit(1)
                .minimumScaleFactor(0.8)
            if ozet.ek > 0 {
                Text("+\(ozet.ek)")
                    .font(Grafit.yari(boy))
                    .foregroundStyle(Grafit.soluk)
                    .fixedSize()
            }
        }
        .foregroundStyle(Grafit.kehribar)
        .accessibilityElement(children: .combine)
    }
}

/// "4 sn": gonderimden beri gecen sure.
private struct DusunmeSuresi: View {
    @State private var baslangic = Date()

    var body: some View {
        TimelineView(.periodic(from: .now, by: 1)) { z in
            Text("\(Int(max(0, z.date.timeIntervalSince(baslangic)))) sn")
                .font(Grafit.yari(13))
                .monospacedDigit()
                .foregroundStyle(AdaRenk.soluk)
        }
    }
}

/// Dusunurken donen halka (koyu iz + ceyrek beyaz yay).
struct DonenHalka: View {
    let boy: CGFloat
    @State private var aci = 0.0

    var body: some View {
        ZStack {
            Circle().stroke(AdaRenk.halkaIzi, lineWidth: boy * 2.6 / 24)
            Circle().trim(from: 0, to: 0.25)
                .stroke(Grafit.yazi, style: StrokeStyle(lineWidth: boy * 2.6 / 24, lineCap: .round))
                .rotationEffect(.degrees(aci - 90))
        }
        .padding(boy * 3 / 24)
        .frame(width: boy, height: boy)
        .onAppear {
            withAnimation(.linear(duration: 0.9).repeatForever(autoreverses: false)) { aci = 360 }
        }
        .accessibilityHidden(true)
    }
}

// MARK: - govde (adali ve adasiz ortak)

private struct KartGovdesi: View {
    @Environment(KonusDenetcisi.self) private var denetci
    let kart: AdaKarti.Hal
    let adali: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            switch kart {
            case .dinliyor(let kilitli):
                KartOlceri(seviyeler: denetci.seviyeler)
                    .frame(height: 54)
                if kilitli {
                    HStack(spacing: 10) {
                        Text("Bitince dokun, gönderirim")
                            .font(Grafit.yari(13))
                            .foregroundStyle(AdaRenk.soluk)
                        Spacer(minLength: 0)
                        Button { denetci.vazgecildi() } label: {
                            HStack(spacing: 6) {
                                CizgiSimge(tur: .kapat).stroke(style: CizgiSimge.cizgi(13, kalinlik: 2.2))
                                    .frame(width: 13, height: 13)
                                Text("Vazgeç").font(Grafit.yari(13))
                            }
                            .foregroundStyle(Grafit.soluk)
                            .padding(.horizontal, 14)
                            .frame(minHeight: 36)
                            .overlay(Capsule().strokeBorder(Grafit.cizgi, lineWidth: 1.5))
                            .contentShape(Capsule())
                        }
                        .buttonStyle(.plain)
                    }
                } else {
                    Text("Bırak, gönder · yukarı kaydır, vazgeç")
                        .font(Grafit.yari(13))
                        .foregroundStyle(AdaRenk.soluk)
                        .frame(maxWidth: .infinity)
                }
            case .dusunuyor:
                if adali {
                    let bas = Text("Bir saniye… ").font(Grafit.kalin(17)).foregroundStyle(Grafit.yazi)
                    let ek = Text("yazıya dökülüyor").font(Grafit.yari(17)).foregroundStyle(AdaRenk.soluk)
                    Text("\(bas)\(ek)")
                    AsamaCubugu()
                } else {
                    InenDusunme()
                }
            case .cevap(let tur):
                VStack(alignment: .leading, spacing: 4) {
                    if !tur.duyulan.isEmpty {
                        Text("“\(tur.duyulan)”")
                            .font(Grafit.normal(15))
                            .foregroundStyle(AdaRenk.soluk)
                            .lineLimit(2)
                    }
                    Text(tur.cevap.isEmpty ? "Bitti." : tur.cevap)
                        .font(Grafit.kalin(22))
                        .tracking(-0.33)
                        .lineSpacing(1)
                        .lineLimit(5)
                        .minimumScaleFactor(0.8)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                if denetci.calici.sesVar {
                    CalmaSatiri()
                        .padding(.top, 2)
                }
            case .sorun(let sorun):
                VStack(alignment: .leading, spacing: 4) {
                    Text(sorun.baslik)
                        .font(Grafit.kalin(17))
                        .foregroundStyle(Grafit.mercan)
                    Text(sorun.aciklama(tailscaleVar: denetci.adresler.uzak != nil))
                        .font(Grafit.normal(15))
                        .foregroundStyle(Grafit.yazi)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                if sorun.baglantiYok {
                    Button { Task { await denetci.tekrarDene() } } label: {
                        HStack(spacing: 8) {
                            if denetci.yoklaniyor {
                                ProgressView().controlSize(.small).tint(Grafit.yazi)
                            } else {
                                Image(systemName: "arrow.clockwise").font(.system(size: 14, weight: .semibold))
                            }
                            Text("Tekrar dene").font(Grafit.yari(15))
                        }
                        .foregroundStyle(Grafit.yazi)
                        .frame(maxWidth: .infinity, minHeight: 44)
                        .background(Grafit.kabarik, in: Capsule())
                        .contentShape(Capsule())
                    }
                    .buttonStyle(.plain)
                    .disabled(denetci.yoklaniyor)
                }
            case .kapali, .ozet:
                EmptyView()
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// Kartin ses olceri: 26 ince cubuk; dolanlar leylak, gerisi sonuk nokta.
private struct KartOlceri: View {
    let seviyeler: [Double]

    var body: some View {
        GeometryReader { alan in
            let n = KonusDenetcisi.olcerCubugu
            HStack(alignment: .center, spacing: 0) {
                ForEach(0..<n, id: \.self) { i in
                    let dolu = i < seviyeler.count
                    let s = dolu ? seviyeler[i] : 0
                    RoundedRectangle(cornerRadius: 2)
                        .fill(dolu ? Grafit.leylak : Grafit.sonuk)
                        .frame(width: 4, height: dolu ? max(5, 5 + s * (alan.size.height - 5)) : 4)
                    if i < n - 1 { Spacer(minLength: 1) }
                }
            }
            .frame(maxHeight: .infinity)
        }
        .animation(.easeOut(duration: 0.12), value: seviyeler)
        .accessibilityHidden(true)
    }
}

/// Uc parcali asama cubugu: ulasti (yesil) · yaziya dokuluyor (zamanla
/// dolar, sonuna varmaz) · cevap.
private struct AsamaCubugu: View {
    @State private var baslangic = Date()

    var body: some View {
        TimelineView(.periodic(from: .now, by: 0.25)) { z in
            let t = max(0, z.date.timeIntervalSince(baslangic))
            let oran = min(0.92, 0.3 + 0.62 * (1 - exp(-t / 6)))
            HStack(spacing: 4) {
                Capsule().fill(Grafit.yesil)
                GeometryReader { alan in
                    ZStack(alignment: .leading) {
                        Capsule().fill(AdaRenk.iz)
                        Capsule().fill(Grafit.yazi).frame(width: alan.size.width * oran)
                    }
                }
                Capsule().fill(AdaRenk.iz)
            }
            .frame(height: 4)
        }
        .accessibilityHidden(true)
    }
}

// MARK: - adasiz: ustten inen kart

private struct InenKart: View {
    let kart: AdaKarti.Hal
    let ustBosluk: CGFloat
    let kapat: () -> Void

    private var gorunur: Bool {
        switch kart {
        case .dinliyor, .dusunuyor, .cevap, .sorun: true
        case .kapali, .ozet: false
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            if gorunur {
                VStack(alignment: .leading, spacing: 10) {
                    InenBaslik(kart: kart, kapat: kapat)
                    KartGovdesi(kart: kart, adali: false)
                        .padding(.horizontal, 6)
                }
                .padding(.horizontal, 16)
                .padding(.top, 14)
                .padding(.bottom, 16)
                .background(AdaRenk.inenZemin, in: RoundedRectangle(cornerRadius: 40, style: .continuous))
                .overlay(RoundedRectangle(cornerRadius: 40, style: .continuous)
                    .strokeBorder(Color(red: 1, green: 236 / 255, blue: 214 / 255).opacity(0.08), lineWidth: 1))
                .shadow(color: .black.opacity(0.6), radius: 24, y: 18)
                .padding(.horizontal, 10)
                .padding(.top, max(ustBosluk, 20) + 3)
                .contentShape(Rectangle())
                .gesture(
                    DragGesture(minimumDistance: 12).onEnded { d in
                        if d.translation.height < -24, kapanabilir { kapat() }
                    }
                )
                .transition(.move(edge: .top).combined(with: .opacity))
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
        .environment(\.colorScheme, .dark)
    }

    private var kapanabilir: Bool {
        switch kart {
        case .cevap, .sorun: true
        default: false
        }
    }
}

/// Adasiz kartin basligi: logo 34 + baslik + sagda sure / "Söylediğin sunucuda" / kapat.
private struct InenBaslik: View {
    let kart: AdaKarti.Hal
    let kapat: () -> Void

    var body: some View {
        HStack(spacing: 10) {
            HaalandLogo(boy: 34)
            Text(baslik)
                .font(Grafit.kalin(17))
                .foregroundStyle(kart.dinliyorMu ? Grafit.leylak : Grafit.yazi)
                .frame(maxWidth: .infinity, alignment: .leading)
            switch kart {
            case .dinliyor:
                SagYan(kart: kart)
            case .dusunuyor:
                Text("Söylediğin sunucuda").font(Grafit.yari(13)).foregroundStyle(Grafit.soluk)
            case .cevap, .sorun:
                Button(action: kapat) {
                    CizgiSimge(tur: .kapat).stroke(style: CizgiSimge.cizgi(18))
                        .frame(width: 18, height: 18)
                        .foregroundStyle(Grafit.soluk)
                        .frame(width: 44, height: 44)
                        .background(Grafit.yuzey, in: Circle())
                }
                .buttonStyle(.plain)
                .padding(.trailing, -6)
                .accessibilityLabel("Kapat")
            default:
                EmptyView()
            }
        }
        .padding(.horizontal, 6)
        .frame(minHeight: 36)
    }

    private var baslik: String {
        switch kart {
        case .dinliyor: "Dinliyorum"
        case .dusunuyor: "Bir saniye…"
        case .sorun(let s): s.durumYazisi
        default: "Haaland"
        }
    }
}

/// T3Dusunuyor: "✓ Ulaştı ——— ◌ Yazıya dökülüyor".
private struct InenDusunme: View {
    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: "checkmark")
                .font(.system(size: 11, weight: .bold))
                .foregroundStyle(Color(hex: 0x0D2A18))
                .frame(width: 22, height: 22)
                .background(Grafit.yesil, in: Circle())
            Text("Ulaştı").foregroundStyle(Grafit.soluk).fixedSize()
            Rectangle().fill(Grafit.cizgi).frame(minWidth: 8, maxWidth: .infinity).frame(height: 1.5)
            DonenHalka(boy: 22)
            Text("Yazıya dökülüyor").lineLimit(1).fixedSize()
        }
        .font(Grafit.yari(15))
        .padding(.horizontal, 2)
    }
}

private extension AdaKarti.Hal {
    var dinliyorMu: Bool {
        if case .dinliyor = self { return true }
        return false
    }
}
#endif
