import SwiftUI
import HaalandCore

// Kahve makinesi: Konus ekranindaki "Kahve" hapi + dokununca acilan sayfa
// (ilk favori onde; panelin kutucugu uygulamada bu hap). Ekran incedir:
// hal, yazilar, engeller, favoriler, menu ve sinirlar sunucudan gelir;
// burada yalniz cizilir ve kullanicinin secimi tutulur. Hapa dokunmak kahve
// YAPMAZ, sayfayi acar.

/// Gecmis sekmesinin ust seridindeki hap (sag ust). Makinenin
/// halini sakin gosterir: kisa yazi + simge rengi; hazirlanirken hap dolar.
/// Sayfayi kendisi acar ve yoklamayi kendisi yurutur.
struct KahveHapi: View {
    let model: KahveModeli
    @State private var sayfaAcik: Bool

    init(model: KahveModeli, sayfaBaslangicta: Bool = false) {
        self.model = model
        _sayfaAcik = State(initialValue: sayfaBaslangicta)
    }

    var body: some View {
        Button { sayfaAcik = true } label: {
            HapGorunumu(hal: model.hal, halMetni: model.halMetni, ilerleme: model.durum?.ilerleme)
        }
        .buttonStyle(.plain)
        .accessibilityLabel("Kahve makinesi, \(model.halMetni)")
        .accessibilityHint("Sayfasını açar; kahve yapmaz.")
        // Sunucuda kahve makinesi yoksa hap gorunmez ama yoklama surer.
        .opacity(gizli ? 0 : 1)
        .allowsHitTesting(!gizli)
        .accessibilityHidden(gizli)
        .sheet(isPresented: $sayfaAcik, onDismiss: { model.bitti = false }) {
            KahveSayfasi(model: model, kapat: { sayfaAcik = false })
        }
        // Sayfa acilip kapaninca yoklama sikligi degisir (gorev yeniden baslar).
        .task(id: sayfaAcik) { await model.yokla(sayfaAcik: sayfaAcik) }
    }

    private var gizli: Bool { model.makineYok && !sayfaAcik }
}

/// Hapin ici: Grafit'in cizgili hap dili (`cizgiHap` ile ayni boy ve yazi).
/// Yer darsa yazi duser, yalniz simge kalir.
private struct HapGorunumu: View {
    let hal: KahveHali
    let halMetni: String
    let ilerleme: Int?

    private static let krema = KahvePaleti.koyu.krema
    private static let dolum = KahvePaleti.koyu.kremaYuva

    /// Hap icin kisa yazi: hazirlanirken yuzde, yoksa sunucunun yazisinin
    /// ilk parcasi ("Isınıyor · ~20 sn" -> "Isınıyor").
    private var kisa: String {
        if hal == .hazirlaniyor, let ilerleme { return "%\(ilerleme)" }
        return halMetni.components(separatedBy: " · ").first ?? halMetni
    }

    private var simgeRengi: Color {
        switch hal {
        case .hazir, .hazirlaniyor, .isiniyor, .uzaktanKapali: Self.krema
        case .uyari, .baglantiYok: Grafit.mercan
        default: Grafit.soluk
        }
    }

    private var dolum: Double? {
        guard hal == .hazirlaniyor || hal == .elle, let ilerleme else { return nil }
        return Double(min(max(ilerleme, 0), 100)) / 100
    }

    var body: some View {
        ViewThatFits(in: .horizontal) {
            icerik(yazili: true)
            icerik(yazili: false)
        }
        .background {
            if let dolum {
                GeometryReader { g in
                    Self.dolum.opacity(hal == .elle ? 0.10 : 0.18)
                        .frame(width: g.size.width * dolum)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
                .clipShape(Capsule())
                .animation(.easeOut(duration: 0.4), value: dolum)
            }
        }
        .cizgiHap()
    }

    private func icerik(yazili: Bool) -> some View {
        HStack(spacing: 6) {
            Image(systemName: "cup.and.saucer")
                .font(.system(size: 16, weight: .medium))
                .foregroundStyle(simgeRengi)
            if yazili {
                Text(kisa)
                    .font(Grafit.yari(15))
                    .monospacedDigit()
                    .foregroundStyle(hal == .uyari || hal == .baglantiYok ? Grafit.mercan : Grafit.soluk)
                    .lineLimit(1)
                    .fixedSize()
            }
        }
        .padding(.leading, 12)
        .padding(.trailing, yazili ? 16 : 12)
        .frame(minHeight: 44)
    }
}

/// Kutucuk ve sayfa basligindaki yuvarlak simge: hazirken kahve rengi,
/// isinirken etrafinda donen halka.
private struct YuvaSimgesi: View {
    @Environment(\.kahvePaleti) private var p
    @Environment(\.accessibilityReduceMotion) private var hareketAzalt
    let hal: KahveHali
    var boy: CGFloat = 52
    var sembol: CGFloat = 22
    @State private var don = false

    private var sicak: Bool { hal == .hazir || hal == .hazirlaniyor || hal == .uzaktanKapali }

    var body: some View {
        Image(systemName: "cup.and.saucer")
            .font(.system(size: sembol, weight: .medium))
            .foregroundStyle(sicak ? p.kremaUstu : (hal == .elle ? p.murekkep : p.murekkep2))
            .frame(width: boy, height: boy)
            .background(sicak ? p.kremaYuva : p.yuzey2, in: Circle())
            .overlay {
                if hal == .isiniyor {
                    Circle()
                        .trim(from: 0, to: 0.25)
                        .stroke(p.krema, style: StrokeStyle(lineWidth: 2, lineCap: .round))
                        .padding(-3)
                        .rotationEffect(.degrees(don ? 360 : 0))
                        .animation(hareketAzalt ? nil : .linear(duration: 1.4).repeatForever(autoreverses: false),
                                   value: don)
                        .onAppear { don = true }
                }
            }
            .accessibilityHidden(true)
    }
}

// MARK: - sayfa

struct KahveSayfasi: View {
    let model: KahveModeli
    let kapat: () -> Void

    var body: some View {
        KahveSayfaIcerigi(model: model, kapat: kapat)
            .kahvePaletiniSec()
            #if os(macOS)
            .frame(minWidth: 420, idealWidth: 440, minHeight: 640, idealHeight: 820)
            #endif
    }
}

private struct KahveSayfaIcerigi: View {
    @Environment(\.kahvePaleti) private var p
    let model: KahveModeli
    let kapat: () -> Void

    var body: some View {
        Group {
            if model.bakimAcik {
                BakimSayfasi(model: model)
                    .transition(.move(edge: .trailing))
            } else {
                AnaSayfa(model: model, kapat: kapat)
                    .transition(.move(edge: .leading))
            }
        }
        .animation(.snappy(duration: 0.3), value: model.bakimAcik)
        .foregroundStyle(p.murekkep)
        .background(p.yuzey)
        .presentationDetents([.large])
        .presentationDragIndicator(.visible)
        .presentationBackground(p.yuzey)
        .presentationCornerRadius(30)
    }
}

private struct AnaSayfa: View {
    @Environment(\.kahvePaleti) private var p
    let model: KahveModeli
    let kapat: () -> Void

    var body: some View {
        ScrollViewReader { kaydirici in
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    SayfaBasi(model: model, kapat: kapat)
                    if model.hal == .uyari {
                        UyariKarti(baslik: model.durum?.uyarilar.first ?? model.halMetni,
                                   satirlar: Array((model.durum?.uyarilar ?? []).dropFirst()),
                                   aciklama: model.engel)
                    }
                    if let hata = model.eylemHatasi {
                        HataSeridi(metin: hata.deger) { model.eylemHatasi = nil }
                            .task(id: hata.id) {
                                try? await Task.sleep(for: .seconds(8))
                                if model.eylemHatasi?.id == hata.id { model.eylemHatasi = nil }
                            }
                    }
                    KahveKarti(model: model, kapat: kapat)
                        .id("kart")
                    FavorilerBolumu(model: model)
                    IceceklerBolumu(model: model)
                    DunyaBolumu(model: model)
                    OzetSatiri(model: model)
                }
                .padding(.horizontal, 16)
                .padding(.top, 8)
                .padding(.bottom, 24)
            }
            .scrollIndicators(.hidden)
            .onChange(of: model.secim?.program) {
                withAnimation(.snappy) { kaydirici.scrollTo("kart", anchor: .top) }
            }
        }
    }
}

private struct SayfaBasi: View {
    @Environment(\.kahvePaleti) private var p
    let model: KahveModeli
    let kapat: () -> Void

    private var noktaRengi: Color {
        switch model.hal {
        case .uyari, .baglantiYok: p.sorun
        case .uyku, .elle, .bilinmiyor: p.murekkep2
        default: p.krema
        }
    }

    var body: some View {
        HStack(spacing: 12) {
            YuvaSimgesi(hal: model.hal)
            VStack(alignment: .leading, spacing: 2) {
                Text("Kahve makinesi")
                    .font(KahveYazi.baslik(.title2))
                HStack(spacing: 6) {
                    Circle().fill(noktaRengi).frame(width: 7, height: 7)
                    Text(model.halMetni)
                        .font(KahveYazi.govde(.footnote))
                        .foregroundStyle(p.murekkep2)
                        .lineLimit(1)
                }
            }
            .accessibilityElement(children: .combine)
            Spacer(minLength: 8)
            YuvarlakDugme(sembol: "xmark", etiket: "Kapat", eylem: kapat)
        }
        .frame(minHeight: 52)
    }
}

private struct YuvarlakDugme: View {
    @Environment(\.kahvePaleti) private var p
    let sembol: String
    let etiket: String
    let eylem: () -> Void

    var body: some View {
        Button(action: eylem) {
            Image(systemName: sembol)
                .font(.system(size: 17, weight: .semibold))
                .frame(width: 44, height: 44)
                .background(p.yuzey2, in: Circle())
                .foregroundStyle(p.murekkep)
        }
        .buttonStyle(.plain)
        .accessibilityLabel(etiket)
    }
}

// MARK: - kart (yon B)

private struct KahveKarti: View {
    @Environment(\.kahvePaleti) private var p
    let model: KahveModeli
    let kapat: () -> Void

    var body: some View {
        Group {
            if model.bitti {
                BittiKarti(model: model, kapat: kapat)
            } else if model.hal == .hazirlaniyor {
                HazirlaniyorKarti(model: model)
            } else {
                SecimKarti(model: model)
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background {
            ZStack {
                p.yuzey2
                GeometryReader { g in
                    RadialGradient(colors: [p.sahneIsik, p.sahneIsik.opacity(0)],
                                   center: UnitPoint(x: 0.85, y: 0.18),
                                   startRadius: 0, endRadius: max(g.size.width, g.size.height) * 0.62)
                }
            }
        }
        .clipShape(RoundedRectangle(cornerRadius: 30, style: .continuous))
        .animation(.snappy(duration: 0.25), value: model.acikJeton)
    }
}

private struct KartEtiketi: View {
    @Environment(\.kahvePaleti) private var p
    let sembol: String
    let yazi: String

    var body: some View {
        Label {
            Text(yazi)
        } icon: {
            Image(systemName: sembol).font(.system(size: 12, weight: .bold))
        }
        .labelStyle(SikiEtiket())
        .font(KahveYazi.govde(.caption, .bold))
        .foregroundStyle(p.krema)
    }
}

private struct SikiEtiket: LabelStyle {
    func makeBody(configuration: Configuration) -> some View {
        HStack(spacing: 5) {
            configuration.icon
            configuration.title
        }
    }
}

/// Turkce yonelme eki: "Sabah'a", "Kapuçino'ya". Son unluye gore; kelime
/// unluyle bitiyorsa kaynastirma "y".
private func yonelme(_ ad: String) -> String {
    let unluler: [Character: Bool] = ["a": true, "ı": true, "o": true, "u": true,
                                      "e": false, "i": false, "ö": false, "ü": false]
    let kucuk = ad.lowercased(with: Locale(identifier: "tr_TR"))
    let kalin = kucuk.last(where: { unluler[$0] != nil }).flatMap { unluler[$0] } ?? false
    let unluyleBiter = kucuk.last.map { unluler[$0] != nil } ?? false
    return "\(ad)'\(unluyleBiter ? "y" : "")\(kalin ? "a" : "e")"
}

private struct SecimKarti: View {
    @Environment(\.kahvePaleti) private var p
    let model: KahveModeli

    private var ic: KahveIcecegi? { model.seciliIcecek }

    private var altYazi: String {
        guard let s = model.secim else { return "" }
        if s.favori != nil { return ic?.ad ?? "" }
        switch ic?.grup {
        case .sade: return "Sade kahve"
        case .sutlu: return "Sütlü"
        case .suSut: return "Süt ve su"
        case .dunya: return "Dünyadan kahveler"
        default: return ""
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .center, spacing: 8) {
                VStack(alignment: .leading, spacing: 0) {
                    if let s = model.secim {
                        if let no = s.favori {
                            KartEtiketi(sembol: "star", yazi: "Favori \(no) · makinede kayıtlı")
                        } else {
                            KartEtiketi(sembol: "cup.and.saucer", yazi: "Listeden seçtin")
                        }
                        Text(s.ad)
                            .font(KahveYazi.baslik(.largeTitle))
                            .lineLimit(2)
                            .minimumScaleFactor(0.7)
                            .padding(.top, 6)
                        if !altYazi.isEmpty {
                            Text(altYazi)
                                .font(KahveYazi.govde(.footnote))
                                .foregroundStyle(p.murekkep2)
                                .padding(.top, 6)
                        }
                        if s.favori != nil, s.degisti {
                            CizgiliHap(sembol: "arrow.counterclockwise", yazi: "Kayıtlı ayara dön") {
                                model.kayitliAyaraDon()
                            }
                            .padding(.top, 10)
                        } else if s.favori == nil, let ilk = model.favoriler.first {
                            CizgiliHap(sembol: "arrow.counterclockwise", yazi: "\(yonelme(ilk.ad)) dön") {
                                model.favoriSec(ilk)
                            }
                            .padding(.top, 10)
                        }
                    } else {
                        Text("Kahve makinesi")
                            .font(KahveYazi.baslik(.largeTitle))
                        Text("İçecekler yükleniyor…")
                            .font(KahveYazi.govde(.footnote))
                            .foregroundStyle(p.murekkep2)
                            .padding(.top, 6)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                FincanCizimi(tur: FincanTuru.icin(model.secim?.program, grup: ic?.grup),
                             en: 132, olcek: 1.4, buhar: model.hal == .hazir)
                    .frame(width: 132)
                    .padding(.trailing, -6)
            }
            if model.secim != nil, let ic {
                Jetonlar(model: model, ic: ic)
                if let jeton = model.acikJeton {
                    SecenekPaneli(model: model, ic: ic, jeton: jeton)
                        .transition(.opacity.combined(with: .move(edge: .top)))
                }
            }
            BaslatmaAlani(model: model)
        }
    }
}

private struct Jetonlar: View {
    @Environment(\.kahvePaleti) private var p
    let model: KahveModeli
    let ic: KahveIcecegi

    var body: some View {
        let a = model.secim?.ayarlar ?? KahveAyarlari()
        AkisDuzeni(bosluk: 6) {
            if let secenekler = ic.secenekler.sertlik {
                let sira = secenekler.firstIndex { $0.deger == a.sertlik }
                Jeton(acik: model.acikJeton == .sertlik, acilir: true) {
                    model.jetonDegistir(.sertlik)
                } icerik: {
                    MiniCekirdekler(dolu: sira.map { $0 + 1 } ?? 0, toplam: secenekler.count)
                    Text(sira.map { secenekler[$0].ad } ?? "Sertlik")
                }
                .accessibilityLabel("Sertlik: \(sira.map { secenekler[$0].ad } ?? "makinenin ayarı")")
            }
            if let ml = ic.secenekler.ml {
                let deger = a.ml ?? ml.varsayilan
                let hazir = ml.hazirlar.first { $0.ml == deger }
                Jeton(acik: model.acikJeton == .boy, acilir: true) {
                    model.jetonDegistir(.boy)
                } icerik: {
                    Text(hazir.map { "\($0.ad) · \(deger) ml" } ?? "\(deger) ml")
                }
            }
            if let sut = ic.secenekler.sutOrani {
                let deger = a.sutOrani ?? sut.varsayilan
                Jeton(acik: model.acikJeton == .sut, acilir: true) {
                    model.jetonDegistir(.sut)
                } icerik: {
                    Text(SutOnAyari.ad(deger, sut))
                }
            }
            if ic.secenekler.fincan2 {
                let iki = (a.fincan ?? 1) == 2
                Jeton(acik: iki, acilir: false) {
                    model.secim?.ayarlar.fincan = iki ? 1 : 2
                } icerik: {
                    Text(iki ? "2 fincan" : "1 fincan")
                }
                .accessibilityAddTraits(iki ? .isSelected : [])
            }
        }
        .disabled(model.suren != nil)
    }
}

private struct Jeton<Icerik: View>: View {
    @Environment(\.kahvePaleti) private var p
    let acik: Bool
    let acilir: Bool
    let eylem: () -> Void
    @ViewBuilder let icerik: Icerik

    var body: some View {
        Button(action: eylem) {
            HStack(spacing: 6) {
                icerik
                if acilir {
                    Image(systemName: "chevron.down")
                        .font(.system(size: 11, weight: .bold))
                        .foregroundStyle(acik ? p.vurguUstu : p.murekkep2)
                        .rotationEffect(.degrees(acik ? 180 : 0))
                }
            }
            .font(KahveYazi.govde(.footnote))
            .lineLimit(1)
            .padding(.leading, 12)
            .padding(.trailing, acilir ? 10 : 12)
            .frame(minHeight: 40)
            .foregroundStyle(acik ? p.vurguUstu : p.murekkep)
            .background(acik ? p.vurgu : p.yuzey, in: Capsule())
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
    }
}

/// Sut orani icin uc yuvarlak secenek: araligin dortte biri, varsayilan,
/// dortte uc. Yalniz gosterim kolayligi; sinirlar ve varsayilan sunucudan.
private enum SutOnAyari {
    static func degerler(_ a: KahveAraligi) -> [(String, Int)] {
        let fark = a.enCok - a.enAz
        return [("Az süt", a.oturt(a.enAz + fark / 4)), ("Dengeli", a.oturt(a.varsayilan)),
                ("Bol süt", a.oturt(a.enAz + fark * 3 / 4))]
    }

    static func ad(_ deger: Int, _ a: KahveAraligi) -> String {
        degerler(a).first { $0.1 == deger }?.0 ?? "Süt %\(deger)"
    }
}

private struct SecenekPaneli: View {
    @Environment(\.kahvePaleti) private var p
    let model: KahveModeli
    let ic: KahveIcecegi
    let jeton: KahveJetonu
    @State private var inceAyar = false

    var body: some View {
        let a = model.secim?.ayarlar ?? KahveAyarlari()
        VStack(alignment: .leading, spacing: 10) {
            switch jeton {
            case .sertlik:
                if let secenekler = ic.secenekler.sertlik {
                    sertlik(secenekler, secili: a.sertlik)
                }
            case .boy:
                if let ml = ic.secenekler.ml {
                    boy(ml, deger: a.ml ?? ml.varsayilan)
                }
            case .sut:
                if let sut = ic.secenekler.sutOrani {
                    sutOrani(sut, deger: a.sutOrani ?? sut.varsayilan)
                }
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(p.yuzey, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
        .disabled(model.suren != nil)
    }

    private func sertlik(_ secenekler: [KahveSertlikSecenegi], secili: String?) -> some View {
        let sira = secenekler.firstIndex { $0.deger == secili } ?? -1
        return VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("Sertlik").font(KahveYazi.govde(.footnote)).foregroundStyle(p.murekkep2)
                Spacer()
                Text(sira >= 0 ? secenekler[sira].ad : "Makinenin ayarı")
                    .font(KahveYazi.baslik(.headline, .semibold))
            }
            HStack(spacing: 0) {
                ForEach(Array(secenekler.enumerated()), id: \.element.id) { i, s in
                    Button {
                        model.secim?.ayarlar.sertlik = s.deger
                    } label: {
                        Cekirdek(dolu: i <= sira, boy: 24)
                            .frame(width: 40, height: 40)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel(s.ad)
                    .accessibilityAddTraits(i == sira ? .isSelected : [])
                    if i < secenekler.count - 1 { Spacer(minLength: 0) }
                }
            }
            .padding(.horizontal, 6)
            .padding(.vertical, 2)
            .background(p.oluk, in: Capsule())
        }
    }

    private func boy(_ ml: KahveAraligi, deger: Int) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            if !ml.hazirlar.isEmpty {
                HStack(alignment: .top, spacing: 8) {
                    ForEach(Array(ml.hazirlar.enumerated()), id: \.offset) { i, h in
                        YuvarlakSecenek(secili: h.ml == deger, baslik: h.ad, alt: "\(h.ml) ml") {
                            model.secim?.ayarlar.ml = h.ml
                        } resim: {
                            FincanCizimi(tur: FincanTuru.icin(ic.anahtar, grup: ic.grup),
                                         en: [42, 52, 62, 68][min(i, 3)], tabakli: false)
                        }
                        .frame(maxWidth: .infinity)
                    }
                }
            }
            InceAyar(acik: $inceAyar || ml.hazirlar.isEmpty) {
                Stepper(value: Binding(get: { deger }, set: { model.secim?.ayarlar.ml = ml.oturt($0) }),
                        in: ml.enAz...max(ml.enAz, ml.enCok), step: ml.adim) {
                    Text("\(deger) ml").font(KahveYazi.baslik(.headline, .semibold)).monospacedDigit()
                }
            }
        }
    }

    private func sutOrani(_ sut: KahveAraligi, deger: Int) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .top, spacing: 8) {
                ForEach(SutOnAyari.degerler(sut), id: \.0) { ad, v in
                    YuvarlakSecenek(secili: v == deger, baslik: ad, alt: "%\(v)") {
                        model.secim?.ayarlar.sutOrani = v
                    } resim: {
                        SutOraniBardagi(sut: Double(v - sut.enAz) / Double(max(sut.enCok - sut.enAz, 1)))
                    }
                    .frame(maxWidth: .infinity)
                }
            }
            InceAyar(acik: $inceAyar) {
                VStack(alignment: .leading, spacing: 4) {
                    Text("Süt %\(deger)").font(KahveYazi.baslik(.headline, .semibold)).monospacedDigit()
                    Slider(value: Binding(get: { Double(deger) },
                                          set: { model.secim?.ayarlar.sutOrani = sut.oturt(Int($0.rounded())) }),
                           in: Double(sut.enAz)...Double(max(sut.enAz + 1, sut.enCok)), step: Double(sut.adim))
                        .tint(p.kremaYuva)
                        .accessibilityLabel("Süt oranı")
                }
            }
        }
    }
}

private func || (a: Binding<Bool>, b: Bool) -> Binding<Bool> {
    Binding(get: { a.wrappedValue || b }, set: { a.wrappedValue = $0 })
}

/// "İnce ayar": Stepper / Slider yalniz bunun icinde.
private struct InceAyar<Icerik: View>: View {
    @Environment(\.kahvePaleti) private var p
    @Binding var acik: Bool
    @ViewBuilder let icerik: Icerik

    var body: some View {
        if acik {
            icerik
        } else {
            CizgiliHap(sembol: "slider.horizontal.3", yazi: "İnce ayar") { acik = true }
        }
    }
}

private struct YuvarlakSecenek<Resim: View>: View {
    @Environment(\.kahvePaleti) private var p
    let secili: Bool
    let baslik: String
    var alt: String? = nil
    let eylem: () -> Void
    @ViewBuilder let resim: Resim

    var body: some View {
        Button(action: eylem) {
            VStack(spacing: 6) {
                resim
                    .frame(width: 72, height: 72, alignment: .bottom)
                    .padding(.bottom, 4)
                    .background(p.yuzey2, in: Circle())
                    .clipShape(Circle())
                    .padding(2)
                    .overlay(Circle().strokeBorder(secili ? p.vurgu : .clear, lineWidth: 2.5).padding(-2.5))
                VStack(spacing: 0) {
                    Text(baslik)
                        .font(KahveYazi.govde(.footnote))
                        .foregroundStyle(secili ? p.murekkep : p.murekkep2)
                    if let alt {
                        Text(alt).font(KahveYazi.govde(.caption)).foregroundStyle(p.murekkep2).monospacedDigit()
                    }
                }
                .multilineTextAlignment(.center)
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(secili ? .isSelected : [])
    }
}

private struct CizgiliHap: View {
    @Environment(\.kahvePaleti) private var p
    let sembol: String
    let yazi: String
    let eylem: () -> Void

    var body: some View {
        Button(action: eylem) {
            HStack(spacing: 6) {
                Image(systemName: sembol).font(.system(size: 13, weight: .semibold))
                Text(yazi)
            }
            .font(KahveYazi.govde(.caption))
            .foregroundStyle(p.murekkep2)
            .padding(.horizontal, 12)
            .frame(minHeight: 36)
            .overlay(Capsule().strokeBorder(p.cizgi, lineWidth: 1.5))
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
    }
}

// MARK: - baslatma alani

private struct BaslatmaAlani: View {
    @Environment(\.kahvePaleti) private var p
    let model: KahveModeli

    var body: some View {
        switch model.hal {
        case .uyku:
            VStack(spacing: 8) {
                BuyukEylem(sembol: "sun.max", yazi: model.suren == "ac" ? "Uyandırılıyor…" : "Makineyi hazırla",
                           ana: true) {
                    Task { await model.hazirla() }
                }
                .disabled(model.suren != nil)
                if let engel = model.engel {
                    Text(engel).modifier(TutNotu())
                }
            }
        case .isiniyor:
            KapaliTutDugmesi(sembol: "sun.max", baslik: model.halMetni, alt: model.engel, isiniyor: true)
        case .uyari:
            // Uyarinin kendisi sayfanin ustunde; burada yalniz neden kapali oldugu.
            KapaliTutDugmesi(sembol: "exclamationmark.triangle", baslik: "Önce uyarı giderilmeli",
                             alt: "Giderilince düğme kendiliğinden açılır")
        case .uzaktanKapali:
            EngelKarti(sembol: "lock", baslik: "Uzaktan başlatma kapalı", metin: model.engel)
        case .elle:
            EngelKarti(sembol: "hand.raised", baslik: "Makine şu an elle kullanılıyor", metin: model.engel,
                       ilerleme: model.durum?.ilerleme)
        case .baglantiYok, .bilinmiyor:
            if model.durum == nil && model.okumaHatasi == nil {
                KapaliTutDugmesi(sembol: "ellipsis", baslik: "Makineye bakılıyor…", alt: nil)
            } else {
                EngelKarti(sembol: "wifi.slash", baslik: "Makineye ulaşılamıyor", metin: model.engel)
            }
        case .hazir, .hazirlaniyor:
            if let engel = model.engel {
                EngelKarti(sembol: "exclamationmark.circle", baslik: engel, metin: nil)
            } else if model.secim == nil {
                KapaliTutDugmesi(sembol: "cup.and.saucer", baslik: "İçecekler yükleniyor…", alt: nil)
            } else {
                TutDugmesi(model: model)
            }
        }
    }
}

private struct TutNotu: ViewModifier {
    @Environment(\.kahvePaleti) private var p

    func body(content: Content) -> some View {
        content
            .font(KahveYazi.govde(.caption))
            .foregroundStyle(p.murekkep2)
            .multilineTextAlignment(.center)
            .frame(maxWidth: .infinity)
    }
}

private struct BuyukEylem: View {
    @Environment(\.kahvePaleti) private var p
    var sembol: String? = nil
    let yazi: String
    var ana = false
    var zemin: Color? = nil
    let eylem: () -> Void

    var body: some View {
        Button(action: eylem) {
            HStack(spacing: 8) {
                if let sembol { Image(systemName: sembol).font(.system(size: 18, weight: .semibold)) }
                Text(yazi)
            }
            .font(KahveYazi.govde(.subheadline))
            .frame(maxWidth: .infinity, minHeight: 56)
            .foregroundStyle(ana ? p.vurguUstu : p.murekkep)
            .background(ana ? p.vurgu : (zemin ?? p.yuzey2), in: RoundedRectangle(cornerRadius: 16, style: .continuous))
            .contentShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        }
        .buttonStyle(.plain)
    }
}

/// Basili tutunca (~1,2 sn) baslatir; erken birakilirsa geri sarar, hicbir
/// sey baslamaz. VoiceOver'da iki adim: "Başlat" eylemi once onay sorar.
private struct TutDugmesi: View {
    @Environment(\.kahvePaleti) private var p
    let model: KahveModeli

    private static let sure: Double = 1.2
    @State private var dolgu: CGFloat = 0
    @State private var basladi: Date?
    @State private var tamamlandi = false
    @State private var erken = false
    @State private var tik = 0
    @State private var basari = 0
    @State private var onay = false

    private var ikiFincan: Bool { (model.secim?.ayarlar.fincan ?? 1) == 2 }
    private var soru: String { ikiFincan ? "İki fincan da yerinde mi?" : "Fincan yerinde mi?" }
    private var mlYazisi: String? {
        guard let ml = model.secim?.ayarlar.ml, model.seciliIcecek?.secenekler.ml != nil else { return nil }
        return "\(ml * (ikiFincan ? 2 : 1)) ml"
    }

    private var baslik: String {
        if model.suren == "baslat" || tamamlandi { return "Başlıyor…" }
        if basladi != nil { return "Bırakma, başlıyor…" }
        if erken { return "Biraz daha basılı tut" }
        return "Basılı tut, başlasın"
    }

    var body: some View {
        let tutuluyor = basladi != nil || tamamlandi
        HStack(spacing: 12) {
            Image(systemName: "cup.and.heat.waves")
                .font(.system(size: 19, weight: .medium))
                .frame(width: 40, height: 40)
                .background(Color(.sRGB, red: 128 / 255, green: 118 / 255, blue: 108 / 255, opacity: 0.16),
                            in: Circle())
            VStack(alignment: .leading, spacing: 1) {
                Text(baslik).font(KahveYazi.govde(.headline, .bold))
                Text(soru).font(KahveYazi.govde(.footnote)).opacity(0.72)
            }
            Spacer(minLength: 4)
            TimelineView(.animation(minimumInterval: 0.1, paused: basladi == nil)) { zaman in
                Group {
                    if let basladi {
                        let kalan = max(0, Self.sure - zaman.date.timeIntervalSince(basladi))
                        Text(String(format: "%.1f sn", kalan).replacingOccurrences(of: ".", with: ","))
                    } else if let mlYazisi {
                        Text(mlYazisi)
                    }
                }
                .font(KahveYazi.govde(.footnote))
                .monospacedDigit()
                .opacity(0.7)
            }
        }
        .padding(.leading, 12)
        .padding(.trailing, 16)
        .frame(maxWidth: .infinity, minHeight: 64)
        .foregroundStyle(tutuluyor ? p.tutDolguUstu : p.vurguUstu)
        .background {
            GeometryReader { g in
                ZStack(alignment: .leading) {
                    p.vurgu
                    p.tutDolgu.frame(width: g.size.width * dolgu)
                }
            }
        }
        .clipShape(RoundedRectangle(cornerRadius: 22, style: .continuous))
        .contentShape(RoundedRectangle(cornerRadius: 22, style: .continuous))
        .onLongPressGesture(minimumDuration: Self.sure, maximumDistance: 40) {
            // onPressingChanged(false) bundan once de gelebilir: sira fark etmesin.
            erken = false
            tamamlandi = true
            basladi = nil
            basari += 1
            Task {
                await model.baslat()
                tamamlandi = false
                withAnimation(.easeOut(duration: 0.25)) { dolgu = 0 }
            }
        } onPressingChanged: { basiyor in
            if basiyor {
                guard model.suren == nil else { return }
                erken = false
                tamamlandi = false
                basladi = .now
                tik += 1
                withAnimation(.linear(duration: Self.sure)) { dolgu = 1 }
            } else if !tamamlandi {
                if basladi != nil { erken = true }
                basladi = nil
                withAnimation(.easeOut(duration: 0.2)) { dolgu = 0 }
            }
        }
        .sensoryFeedback(.impact(weight: .light), trigger: tik)
        .sensoryFeedback(.success, trigger: basari)
        .disabled(model.suren != nil)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Başlat: \(model.secim?.ad ?? "içecek")")
        .accessibilityValue([mlYazisi, soru].compactMap { $0 }.joined(separator: ", "))
        .accessibilityHint("Basılı tutunca başlar. VoiceOver'da önce onay sorulur.")
        .accessibilityAddTraits(.isButton)
        .accessibilityAction { onay = true }
        .accessibilityAction(named: "Başlat") { onay = true }
        .confirmationDialog(soru, isPresented: $onay, titleVisibility: .visible) {
            Button("Fincan yerinde, başlat") { Task { await model.baslat() } }
            Button("Vazgeç", role: .cancel) {}
        }
    }
}

/// Baslatilamazken dugmenin yerinde duran soluk dugme (isiniyor, uyari).
private struct KapaliTutDugmesi: View {
    @Environment(\.kahvePaleti) private var p
    let sembol: String
    let baslik: String
    let alt: String?
    var isiniyor = false

    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: sembol)
                .font(.system(size: 19, weight: .medium))
                .frame(width: 40, height: 40)
                .background(p.kremaYumusak, in: Circle())
                .foregroundStyle(isiniyor ? p.krema : p.murekkep2)
            VStack(alignment: .leading, spacing: 1) {
                Text(baslik).font(KahveYazi.govde(.headline, .bold)).foregroundStyle(p.murekkep)
                if let alt {
                    Text(alt).font(KahveYazi.govde(.footnote)).foregroundStyle(p.murekkep2)
                }
            }
            Spacer(minLength: 0)
            if isiniyor {
                ProgressView().controlSize(.small).tint(p.krema)
            }
        }
        .padding(.leading, 12)
        .padding(.trailing, 16)
        .padding(.vertical, 10)
        .frame(maxWidth: .infinity, minHeight: 64)
        .background(p.yuzey, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
        .accessibilityElement(children: .combine)
    }
}

private struct EngelKarti: View {
    @Environment(\.kahvePaleti) private var p
    let sembol: String
    let baslik: String
    let metin: String?
    var ilerleme: Int? = nil

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: sembol)
                .font(.system(size: 18, weight: .medium))
                .frame(width: 40, height: 40)
                .background(p.yuzey2, in: Circle())
                .foregroundStyle(p.murekkep)
            VStack(alignment: .leading, spacing: 6) {
                Text(baslik).font(KahveYazi.govde(.subheadline, .bold)).foregroundStyle(p.murekkep)
                if let ilerleme {
                    IlerlemeCubugu(oran: Double(ilerleme) / 100, yukseklik: 6)
                        .padding(.top, 2)
                }
                if let metin {
                    Text(metin).font(KahveYazi.govde(.footnote)).foregroundStyle(p.murekkep2)
                }
            }
            Spacer(minLength: 0)
        }
        .padding(.vertical, 12)
        .padding(.leading, 12)
        .padding(.trailing, 16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(p.yuzey, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
        .accessibilityElement(children: .combine)
    }
}

private struct UyariKarti: View {
    @Environment(\.kahvePaleti) private var p
    let baslik: String
    let satirlar: [String]
    let aciklama: String?

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: "exclamationmark.triangle")
                .font(.system(size: 17, weight: .semibold))
                .frame(width: 40, height: 40)
                .background(p.sorun, in: Circle())
                .foregroundStyle(p.yuzey)
            VStack(alignment: .leading, spacing: 6) {
                Text(baslik).font(KahveYazi.govde(.subheadline, .bold)).foregroundStyle(p.murekkep)
                ForEach(satirlar, id: \.self) { Text($0).foregroundStyle(p.murekkep) }
                if let aciklama { Text(aciklama).foregroundStyle(p.murekkep2) }
            }
            .font(KahveYazi.govde(.footnote))
            Spacer(minLength: 0)
        }
        .padding(.vertical, 12)
        .padding(.leading, 12)
        .padding(.trailing, 16)
        .background(p.sorunZemin, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
        .accessibilityElement(children: .combine)
    }
}

private struct HataSeridi: View {
    @Environment(\.kahvePaleti) private var p
    let metin: String
    let kapat: () -> Void

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: "exclamationmark")
                .font(.system(size: 16, weight: .bold))
                .frame(width: 32, height: 32)
                .background(p.sorun, in: Circle())
                .foregroundStyle(p.yuzey)
            Text(metin)
                .font(KahveYazi.govde(.footnote))
                .foregroundStyle(p.murekkep)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.top, 6)
            Button(action: kapat) {
                Image(systemName: "xmark").font(.system(size: 13, weight: .bold)).foregroundStyle(p.murekkep2)
                    .frame(width: 32, height: 32)
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Kapat")
        }
        .padding(10)
        .background(p.sorunZemin, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
        .accessibilityElement(children: .contain)
    }
}

private struct IlerlemeCubugu: View {
    @Environment(\.kahvePaleti) private var p
    let oran: Double
    var yukseklik: CGFloat = 8

    var body: some View {
        GeometryReader { g in
            ZStack(alignment: .leading) {
                Capsule().fill(p.oluk)
                Capsule().fill(p.kremaYuva).frame(width: max(yukseklik, g.size.width * max(min(oran, 1), 0)))
            }
        }
        .frame(height: yukseklik)
        .animation(.easeOut(duration: 0.4), value: oran)
        .accessibilityHidden(true)
    }
}

// MARK: - hazirlaniyor / hazir

private struct HazirlaniyorKarti: View {
    @Environment(\.kahvePaleti) private var p
    let model: KahveModeli

    private var program: String? { model.durum?.icecek?.program ?? model.secim?.program }
    private var grup: KahveGrubu? { model.menu?.icecek(program)?.grup }

    /// Akan sivi: once asamadan (sunucunun yazisi), yoksa icecek turunden.
    private var akis: AkisRengi {
        let asama = (model.durum?.asama ?? "").lowercased(with: Locale(identifier: "tr_TR"))
        if asama.contains("süt") { return .sut }
        if asama.contains("su") && !asama.contains("sut") { return .su }
        switch program {
        case "HotWater": return .su
        case "MilkFroth", "WarmMilk": return .sut
        default: return grup == .suSut ? .sut : .kahve
        }
    }

    var body: some View {
        let ilerleme = model.durum?.ilerleme ?? 0
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .center, spacing: 8) {
                VStack(alignment: .leading, spacing: 0) {
                    KartEtiketi(sembol: "cup.and.heat.waves", yazi: "Hazırlanıyor")
                    Text(model.durum?.icecek?.ad ?? model.secim?.ad ?? "İçecek")
                        .font(KahveYazi.baslik(.largeTitle))
                        .lineLimit(2)
                        .minimumScaleFactor(0.7)
                        .padding(.top, 6)
                    if let asama = model.durum?.asama, !asama.isEmpty {
                        Text(asama.prefix(1).uppercased() + asama.dropFirst())
                            .font(KahveYazi.govde(.footnote))
                            .foregroundStyle(p.murekkep2)
                            .padding(.top, 6)
                    }
                    Text("%\(ilerleme)")
                        .font(.system(size: 64, weight: .semibold, design: .rounded))
                        .monospacedDigit()
                        .contentTransition(.numericText(value: Double(ilerleme)))
                        .padding(.top, 14)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                FincanCizimi(tur: FincanTuru.icin(program, grup: grup), en: 136, olcek: 1.4, akis: akis)
                    .frame(width: 136)
            }
            IlerlemeCubugu(oran: Double(ilerleme) / 100)
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel("Hazırlanıyor, yüzde \(ilerleme)")
    }
}

private struct BittiKarti: View {
    @Environment(\.kahvePaleti) private var p
    let model: KahveModeli
    let kapat: () -> Void

    var body: some View {
        let program = model.durum?.icecek?.program ?? model.secim?.program
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .center, spacing: 8) {
                VStack(alignment: .leading, spacing: 0) {
                    KartEtiketi(sembol: "checkmark", yazi: "Bitti")
                    Text("Kahven hazır")
                        .font(KahveYazi.baslik(.largeTitle))
                        .padding(.top, 6)
                    Text("Afiyet olsun.")
                        .font(KahveYazi.govde(.footnote))
                        .foregroundStyle(p.murekkep2)
                        .padding(.top, 6)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                FincanCizimi(tur: FincanTuru.icin(program, grup: model.menu?.icecek(program)?.grup),
                             en: 132, olcek: 1.4, buhar: true)
                    .frame(width: 132)
            }
            HStack(spacing: 8) {
                BuyukEylem(yazi: "Bir tane daha", zemin: p.yuzey) { model.bitti = false }
                BuyukEylem(sembol: "checkmark", yazi: "Tamam", ana: true) {
                    model.bitti = false
                    kapat()
                }
            }
        }
    }
}

// MARK: - seritler

private struct BolumBasligi: View {
    @Environment(\.kahvePaleti) private var p
    let baslik: String
    var not: String? = nil

    var body: some View {
        HStack(alignment: .firstTextBaseline) {
            Text(baslik).font(KahveYazi.baslik(.headline))
            Spacer()
            if let not {
                Text(not).font(KahveYazi.govde(.caption)).foregroundStyle(p.murekkep2)
            }
        }
        .accessibilityAddTraits(.isHeader)
    }
}

/// Seritteki yuvarlak icecek dugmesi.
private struct Daire: View {
    @Environment(\.kahvePaleti) private var p
    let ad: String
    let tur: FincanTuru
    let secili: Bool
    let eylem: () -> Void

    var body: some View {
        Button(action: eylem) {
            VStack(spacing: 6) {
                FincanCizimi(tur: tur, en: 50, tabakli: false)
                    .frame(width: 72, height: 72)
                    .background(p.yuzey2, in: Circle())
                    .padding(2)
                    .overlay(Circle().strokeBorder(secili ? p.vurgu : .clear, lineWidth: 2.5).padding(-2.5))
                Text(ad)
                    .font(KahveYazi.govde(.caption))
                    .foregroundStyle(secili ? p.murekkep : p.murekkep2)
                    .multilineTextAlignment(.center)
                    .lineLimit(2)
                    .frame(width: 76)
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(secili ? .isSelected : [])
    }
}

private struct Serit<Icerik: View>: View {
    @ViewBuilder let icerik: Icerik

    var body: some View {
        ScrollView(.horizontal) {
            HStack(alignment: .top, spacing: 12) { icerik }
                .padding(.horizontal, 16)
                .padding(.vertical, 4)
        }
        .scrollIndicators(.hidden)
        .padding(.horizontal, -16)
    }
}

private struct FavorilerBolumu: View {
    let model: KahveModeli

    var body: some View {
        if !model.favoriler.isEmpty {
            VStack(alignment: .leading, spacing: 8) {
                BolumBasligi(baslik: "Favoriler", not: "makinede kayıtlı")
                Serit {
                    ForEach(model.favoriler) { f in
                        Daire(ad: f.ad,
                              tur: FincanTuru.icin(f.program, grup: model.menu?.icecek(f.program)?.grup),
                              secili: model.secim?.favori == f.no) { model.favoriSec(f) }
                    }
                }
            }
            .opacity(model.seritlerKilitli ? 0.4 : 1)
            .disabled(model.seritlerKilitli || model.suren != nil)
        }
    }
}

private struct IceceklerBolumu: View {
    let model: KahveModeli

    private var icecekler: [KahveIcecegi] {
        guard let menu = model.menu else { return [] }
        return [KahveGrubu.sade, .sutlu, .suSut, .diger].flatMap { menu.grup($0) }
    }

    var body: some View {
        if !icecekler.isEmpty {
            VStack(alignment: .leading, spacing: 8) {
                BolumBasligi(baslik: "Bütün içecekler", not: "\(icecekler.count) içecek")
                Serit {
                    ForEach(icecekler) { ic in
                        Daire(ad: ic.ad, tur: FincanTuru.icin(ic.anahtar, grup: ic.grup),
                              secili: model.secim?.favori == nil && model.secim?.program == ic.anahtar) {
                            model.icecekSec(ic)
                        }
                    }
                }
            }
            .opacity(model.seritlerKilitli ? 0.4 : 1)
            .disabled(model.seritlerKilitli || model.suren != nil)
        }
    }
}

private struct DunyaBolumu: View {
    @Environment(\.kahvePaleti) private var p
    let model: KahveModeli

    var body: some View {
        let dunya = model.menu?.grup(.dunya) ?? []
        if !dunya.isEmpty {
            let gorunen = model.tumDunya ? dunya : Array(dunya.prefix(4))
            VStack(alignment: .leading, spacing: 8) {
                BolumBasligi(baslik: "Dünyadan kahveler", not: "\(dunya.count) tarif")
                AkisDuzeni(bosluk: 8) {
                    ForEach(gorunen) { ic in
                        let secili = model.secim?.favori == nil && model.secim?.program == ic.anahtar
                        Button { model.icecekSec(ic) } label: {
                            Text(ic.ad)
                                .font(KahveYazi.govde(.footnote))
                                .padding(.horizontal, 16)
                                .frame(minHeight: 44)
                                .foregroundStyle(secili ? p.vurguUstu : p.murekkep)
                                .background(secili ? p.vurgu : p.yuzey2, in: Capsule())
                                .contentShape(Capsule())
                        }
                        .buttonStyle(.plain)
                        .accessibilityAddTraits(secili ? .isSelected : [])
                    }
                    if dunya.count > 4 {
                        Button { model.tumDunya.toggle() } label: {
                            Text(model.tumDunya ? "Daha az" : "Tümü")
                                .font(KahveYazi.govde(.footnote))
                                .foregroundStyle(p.murekkep2)
                                .padding(.horizontal, 16)
                                .frame(minHeight: 44)
                                .overlay(Capsule().strokeBorder(p.cizgi, lineWidth: 1.5))
                                .contentShape(Capsule())
                        }
                        .buttonStyle(.plain)
                    }
                }
            }
            .opacity(model.seritlerKilitli ? 0.4 : 1)
            .disabled(model.seritlerKilitli || model.suren != nil)
        }
    }
}

private struct OzetSatiri: View {
    @Environment(\.kahvePaleti) private var p
    let model: KahveModeli

    var body: some View {
        let uyarilar = model.durum?.uyarilar ?? []
        let temizlik = model.durum?.bakimaKalan["temizlik"] ?? nil
        Button { model.bakimAcik = true } label: {
            HStack(spacing: 12) {
                AkisDuzeni(bosluk: 12) {
                    Label(uyarilar.isEmpty ? "Uyarı yok" : "\(uyarilar.count) uyarı",
                          systemImage: uyarilar.isEmpty ? "checkmark" : "exclamationmark.triangle")
                        .foregroundStyle(uyarilar.isEmpty ? p.murekkep2 : p.sorun)
                    if let temizlik {
                        Label("Temizliğe \(temizlik) fincan", systemImage: "sparkles")
                    }
                }
                .labelStyle(SikiEtiket())
                .frame(maxWidth: .infinity, alignment: .leading)
                Image(systemName: "chevron.right").font(.system(size: 14, weight: .semibold))
            }
            .font(KahveYazi.govde(.footnote))
            .foregroundStyle(p.murekkep2)
            .padding(.horizontal, 4)
            .frame(minHeight: 52)
            .overlay(alignment: .top) { p.cizgi.frame(height: 1) }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityHint("Bakım ve sayaçlar")
        .disabled(model.durum == nil)
    }
}

// MARK: - bakim ve sayaclar (yalniz gosterir)

private struct BakimSayfasi: View {
    @Environment(\.kahvePaleti) private var p
    let model: KahveModeli

    private static let tr = Locale(identifier: "tr_TR")
    private static let sayacAdlari: [(String, String)] = [
        ("kahve", "Kahve"), ("sutlu_kahve", "Sütlü kahve"), ("sicak_su", "Sıcak su"), ("sut", "Süt"),
    ]
    /// Fincan sayaci olmayan (ml) ya da baska birimdeki sayaclar listelenmez.
    private static let sayacDisi: Set<String> = ["sicak_su_ml"]
    private static let bakimAdlari: [(String, String, String?, String)] = [
        ("temizlik", "Temizlik", nil, "sparkles"),
        ("kirec_ve_temizlik", "Calc’n’Clean", "temizlik ve kireç birlikte", "arrow.triangle.2.circlepath"),
        ("kirec_cozme", "Kireç çözme", nil, "drop.degreesign"),
        ("su_filtresi", "Su filtresi", nil, "line.3.horizontal.decrease"),
    ]

    private static func ad(_ anahtar: String) -> String {
        let duz = anahtar.replacingOccurrences(of: "_", with: " ")
        return duz.prefix(1).uppercased(with: tr) + duz.dropFirst()
    }

    private static func sayi(_ n: Int) -> String {
        n.formatted(.number.locale(tr))
    }

    private var sayaclar: [(String, Int)] {
        let s = model.durum?.sayaclar ?? [:]
        let bilinen = Self.sayacAdlari.compactMap { k, ad in s[k].flatMap { $0 }.map { (ad, $0) } }
        let diger = s.keys.filter { k in !Self.sayacAdlari.contains { $0.0 == k } && !Self.sayacDisi.contains(k) }
            .sorted().compactMap { k in s[k].flatMap { $0 }.map { (Self.ad(k), $0) } }
        return bilinen + diger
    }

    private var bakim: [(String, String?, String, Int?)] {
        let b = model.durum?.bakimaKalan ?? [:]
        let bilinen = Self.bakimAdlari.filter { b[$0.0] != nil }.map { ($0.1, $0.2, $0.3, b[$0.0] ?? nil) }
        let diger = b.keys.filter { k in !Self.bakimAdlari.contains { $0.0 == k } }.sorted()
            .map { (Self.ad($0), nil as String?, "wrench.and.screwdriver", b[$0] ?? nil) }
        return bilinen + diger
    }

    var body: some View {
        let sayaclar = sayaclar
        let toplam = sayaclar.reduce(0) { $0 + $1.1 }
        let enCok = max(sayaclar.map(\.1).max() ?? 1, 1)
        let uyarilar = model.durum?.uyarilar ?? []
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                ZStack {
                    Text("Makine").font(KahveYazi.baslik(.title2))
                    HStack {
                        Button { model.bakimAcik = false } label: {
                            HStack(spacing: 4) {
                                Image(systemName: "chevron.left").font(.system(size: 15, weight: .semibold))
                                Text("Kahve")
                            }
                            .font(KahveYazi.govde(.footnote, .bold))
                            .padding(.leading, 8)
                            .padding(.trailing, 12)
                            .frame(minHeight: 44)
                            .background(p.yuzey2, in: Capsule())
                            .contentShape(Capsule())
                        }
                        .buttonStyle(.plain)
                        Spacer()
                    }
                }
                .frame(minHeight: 52)

                if !sayaclar.isEmpty {
                    VStack(alignment: .leading, spacing: 0) {
                        Text(Self.sayi(toplam))
                            .font(.system(size: 34, weight: .semibold, design: .rounded))
                            .monospacedDigit()
                        Text("Toplam fincan").font(KahveYazi.govde(.caption)).foregroundStyle(p.murekkep2)
                    }
                    .accessibilityElement(children: .combine)

                    VStack(alignment: .leading, spacing: 10) {
                        BolumBasligi(baslik: "Türe göre", not: "makinenin sayacı")
                        ForEach(sayaclar, id: \.0) { ad, n in
                            HStack(spacing: 12) {
                                Text(ad).frame(width: 112, alignment: .leading)
                                GeometryReader { g in
                                    Capsule().fill(p.kremaYuva)
                                        .frame(width: max(3, g.size.width * Double(n) / Double(enCok)), height: 10)
                                        .frame(maxHeight: .infinity)
                                }
                                .frame(height: 18)
                                Text(Self.sayi(n)).foregroundStyle(p.murekkep2).monospacedDigit()
                                    .frame(minWidth: 44, alignment: .trailing)
                            }
                            .font(KahveYazi.govde(.footnote))
                            .accessibilityElement(children: .combine)
                        }
                    }
                }

                VStack(alignment: .leading, spacing: 4) {
                    BolumBasligi(baslik: "Uyarılar", not: "makine söyleyince burada yanar")
                    if uyarilar.isEmpty {
                        BakimSatiri(sembol: "checkmark", ad: "Uyarı yok", deger: nil, iyi: true)
                    } else {
                        ForEach(uyarilar, id: \.self) { u in
                            BakimSatiri(sembol: "exclamationmark.triangle", ad: u, deger: nil, sorun: true)
                        }
                    }
                }

                if !bakim.isEmpty {
                    VStack(alignment: .leading, spacing: 4) {
                        BolumBasligi(baslik: "Bakım sırası")
                        ForEach(Array(bakim.enumerated()), id: \.offset) { _, b in
                            BakimSatiri(sembol: b.2, ad: b.0, alt: b.1, deger: b.3)
                        }
                    }
                }

                HStack(alignment: .top, spacing: 12) {
                    Image(systemName: "hand.raised").font(.system(size: 18))
                    Text("Temizlik ve kireç çözme makinenin başında yapılır; buradan başlatılmaz.")
                }
                .font(KahveYazi.govde(.footnote))
                .foregroundStyle(p.murekkep2)
                .padding(.vertical, 12)
                .padding(.horizontal, 16)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(p.yuzey2, in: RoundedRectangle(cornerRadius: 16, style: .continuous))

                if !model.favoriler.isEmpty {
                    Text("Makinede \(model.favoriler.count) favori kayıtlı.")
                        .modifier(TutNotu())
                }
            }
            .padding(.horizontal, 16)
            .padding(.top, 8)
            .padding(.bottom, 24)
        }
        .scrollIndicators(.hidden)
    }
}

private struct BakimSatiri: View {
    @Environment(\.kahvePaleti) private var p
    let sembol: String
    let ad: String
    var alt: String? = nil
    let deger: Int?
    var iyi = false
    var sorun = false

    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: sembol)
                .font(.system(size: 15, weight: .medium))
                .frame(width: 32, height: 32)
                .background(p.yuzey2, in: Circle())
                .foregroundStyle(sorun ? p.sorun : (iyi ? p.iyi : p.murekkep2))
            VStack(alignment: .leading, spacing: 0) {
                Text(ad).font(KahveYazi.govde(.subheadline))
                if let alt {
                    Text(alt).font(KahveYazi.govde(.caption)).foregroundStyle(p.murekkep2)
                }
            }
            Spacer(minLength: 8)
            if let deger {
                HStack(alignment: .firstTextBaseline, spacing: 4) {
                    Text(deger.formatted(.number.locale(Locale(identifier: "tr_TR"))))
                        .font(KahveYazi.baslik(.headline, .semibold))
                        .foregroundStyle(p.murekkep)
                    Text("fincan sonra").font(KahveYazi.govde(.footnote)).foregroundStyle(p.murekkep2)
                }
                .monospacedDigit()
            } else if !iyi && !sorun {
                Text("—").foregroundStyle(p.murekkep2)
            }
        }
        .frame(minHeight: 52)
        .accessibilityElement(children: .combine)
    }
}

// MARK: - DEBUG onizleme

#if DEBUG
/// `HAALAND_KAHVE_ONIZLEME=<cerceve>`: Konus ekranindaki hap sahte makineyle
/// calisir (kahve tarafi aga cikmaz). `konus-<hal>` yalniz ekrani gosterir
/// (hap o halde); digerleri sayfayi da acar: b-ana, b-ayar, b-hazirlaniyor,
/// b-hazir, bakim, b-uyku, isiniyor, uzaktan, elle, su, baglanti.
/// `HAALAND_KAHVE_TEMA=acik` sayfada acik temayi zorlar. Uygulamanin geri
/// kalani (ev adresi yoklamasi) gercek bir sunucuya gitmesin diye:
///   SIMCTL_CHILD_HAALAND_KAHVE_ONIZLEME=b-ana xcrun simctl launch <UDID> \
///     com.example.haaland -evAdresi http://127.0.0.1:9
enum KahveOnizleme {
    static let cerceve = ProcessInfo.processInfo.environment["HAALAND_KAHVE_ONIZLEME"]
    static let tema: ColorScheme? = switch ProcessInfo.processInfo.environment["HAALAND_KAHVE_TEMA"] {
    case "acik": .light
    case "koyu": .dark
    default: nil
    }

    /// Sayfa acik baslasin mi (`konus-…` cerceveleri yalniz hapi gosterir).
    static var sayfaAcik: Bool { !(cerceve ?? "konus-").hasPrefix("konus-") }

    static func hal(_ cerceve: String) -> KahveHali {
        let ad = cerceve.hasPrefix("konus-") ? String(cerceve.dropFirst(6)) : cerceve
        switch ad {
        case "b-uyku", "uyku": return .uyku
        case "isiniyor", "b-isiniyor": return .isiniyor
        case "b-hazirlaniyor", "hazirlaniyor": return .hazirlaniyor
        case "uzaktan", "b-uzaktan": return .uzaktanKapali
        case "elle", "b-elle": return .elle
        case "su", "b-su", "uyari": return .uyari
        case "baglanti": return .baglantiYok
        default: return .hazir
        }
    }

    /// Onizleme istendiyse sahte makineli model; yoksa nil.
    @MainActor
    static func model() async -> KahveModeli? {
        guard let cerceve else { return nil }
        let m = KahveModeli(kaynak: SahteKahveKaynagi(hal: hal(cerceve)))
        await m.yenile()
        switch cerceve {
        case "b-ayar":
            if let ic = m.menu?.icecek("LatteMacchiato") {
                m.icecekSec(ic)
                m.secim?.ayarlar.sertlik = "Normal"
                m.secim?.ayarlar.ml = 400
                m.secim?.ayarlar.sutOrani = 80
                m.secim?.ayarlar.fincan = 2
                m.acikJeton = .boy
            }
        case "b-hazir":
            m.bitti = true
        case "bakim":
            m.bakimAcik = true
        default:
            break
        }
        return m
    }
}
#endif
