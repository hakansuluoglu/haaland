import SwiftUI
import HaalandCore

/// Konus parcalari: baglanti hapi, logo +
/// durum, gecmis / dinliyor / cevap / sorun alanlari, calma satiri. iPhone'da
/// `TelefonAnaGorunum` (sekmeler + ada karti) ve Geçmiş sekmesi, Mac'te ana
/// pencerenin ses sutunu ve menu cubugu penceresi kullanir.

/// Sol ustteki hap: hangi yoldan eve bagliyiz.
struct BaglantiHapi: View {
    @Environment(KonusDenetcisi.self) private var denetci

    var body: some View {
        let b = denetci.baglanti
        let yok = b == .yok
        HStack(spacing: 7) {
            Image(systemName: simge(b))
                .font(.system(size: 14, weight: .medium))
            Text(b.ad)
                .font(Grafit.yari(13))
                .lineLimit(1)
        }
        .foregroundStyle(yok ? Grafit.mercan : Grafit.soluk)
        .padding(.leading, 12)
        .padding(.trailing, 14)
        .frame(minHeight: 44)
        .background(yok ? Grafit.mercanZemin : Grafit.yuzey, in: Capsule())
        .accessibilityElement(children: .combine)
    }

    private func simge(_ b: EvBaglantisi) -> String {
        switch b {
        case .evAgi: "house"
        case .tailscale: "network"
        case .diger: "link"
        case .yok: "circle.slash"
        case .bilinmiyor: "ellipsis"
        }
    }
}

/// Logo + "Haaland" + durum noktasi.
struct KonusBasligi: View {
    @Environment(KonusDenetcisi.self) private var denetci
    var kucuk = false
    /// Mac penceresinde durumun yanina baglanti yolu yazilir ("Hazır · Tailscale").
    var yolEkle = false

    var body: some View {
        HStack(spacing: kucuk ? 10 : 12) {
            HaalandLogo(boy: kucuk ? 44 : 52)
            VStack(alignment: .leading, spacing: kucuk ? 1 : 2) {
                Text("Haaland")
                    .font(Grafit.kalin(kucuk ? 20 : 34))
                    .tracking(kucuk ? -0.3 : -0.68)
                let d = DurumGostergesi(denetci: denetci)
                HStack(spacing: 6) {
                    if d.oyuk {
                        Circle().strokeBorder(d.renk, lineWidth: 1.5)
                            .frame(width: kucuk ? 7 : 8, height: kucuk ? 7 : 8)
                    } else {
                        Circle().fill(d.renk).frame(width: kucuk ? 7 : 8, height: kucuk ? 7 : 8)
                    }
                    Text(yolEkle && d.yolGosterilir ? "\(d.yazi) · \(denetci.baglanti.ad)" : d.yazi)
                        .font(Grafit.yari(kucuk ? 13 : 15))
                        .foregroundStyle(d.yaziRengi)
                        .lineLimit(1)
                }
                .accessibilityElement(children: .combine)
            }
            Spacer(minLength: 0)
        }
    }
}

/// Logonun yanindaki durum: renk + sekil + yazi birlikte degisir.
struct DurumGostergesi {
    let yazi: String
    let renk: Color
    let yaziRengi: Color
    let oyuk: Bool
    let yolGosterilir: Bool

    @MainActor
    init(denetci: KonusDenetcisi) {
        switch denetci.hal {
        case .hazir:
            self.init("Hazır", Grafit.yesil, Grafit.soluk, yol: true)
        case .dinliyor:
            self.init("Dinliyor", Grafit.leylak, Grafit.leylak)
        case .dusunuyor:
            self.init("Düşünüyor", Grafit.soluk, Grafit.soluk)
        case .cevap:
            if denetci.calici.caliyor {
                self.init("Konuşuyor", Grafit.yazi, Grafit.yazi)
            } else {
                self.init("Hazır", Grafit.yesil, Grafit.soluk, yol: true)
            }
        case .sorun(let s):
            self.init(s.durumYazisi, Grafit.mercan, Grafit.mercan, oyuk: true)
        }
    }

    private init(_ yazi: String, _ renk: Color, _ yaziRengi: Color, oyuk: Bool = false, yol: Bool = false) {
        self.yazi = yazi
        self.renk = renk
        self.yaziRengi = yaziRengi
        self.oyuk = oyuk
        self.yolGosterilir = yol
    }
}

/// Ortadaki alan: duruma gore gecmis, olcer, bekleme, cevap ya da sorun.
struct KonusIcerigi: View {
    @Environment(KonusDenetcisi.self) private var denetci
    var kucuk = false

    var body: some View {
        switch denetci.hal {
        case .hazir:
            Gecmis(turlar: Array(denetci.akis.gecmis.suffix(2)), kucuk: kucuk)
        case .dinliyor(let kilitli):
            DinliyorAlani(kilitli: kilitli, kucuk: kucuk)
        case .dusunuyor:
            VStack(alignment: .leading, spacing: 6) {
                Text("Bir saniye…")
                    .font(Grafit.kalin(kucuk ? 22 : 28))
                    .tracking(-0.4)
                Text("Söylediğin sunucuda, cevap hazırlanıyor.")
                    .font(Grafit.normal(kucuk ? 14 : 15))
                    .foregroundStyle(Grafit.soluk)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        case .cevap(let tur):
            CevapAlani(tur: tur, kucuk: kucuk)
        case .sorun(let sorun):
            SorunAlani(sorun: sorun, kucuk: kucuk)
        }
    }
}

/// Son iki tur: eskisi kucuk, yenisi buyuk.
private struct Gecmis: View {
    let turlar: [KonusTuru]
    let kucuk: Bool

    var body: some View {
        if turlar.isEmpty {
            Text("Bir şey sor ya da söyle. Örneğin “salon ışığını aç”.")
                .font(Grafit.normal(15))
                .foregroundStyle(Grafit.soluk)
                .frame(maxWidth: .infinity, alignment: .leading)
        } else {
            VStack(alignment: .leading, spacing: kucuk ? 18 : 28) {
                ForEach(Array(turlar.enumerated()), id: \.element.id) { sira, tur in
                    let son = sira == turlar.count - 1
                    VStack(alignment: .leading, spacing: kucuk ? 4 : 6) {
                        Text(tur.zaman, format: .dateTime.hour(.twoDigits(amPM: .omitted)).minute(.twoDigits))
                            .font(Grafit.yari(13))
                            .foregroundStyle(Grafit.soluk)
                        if !tur.duyulan.isEmpty {
                            Text("“\(tur.duyulan)”")
                                .font(Grafit.normal(kucuk ? (son ? 15 : 14) : (son ? 17 : 15)))
                                .foregroundStyle(Grafit.soluk)
                        }
                        Text(tur.cevap)
                            .font(son ? Grafit.kalin(kucuk ? 20 : 22) : Grafit.yari(kucuk ? 15 : 17))
                            .tracking(son ? -0.2 : 0)
                            .lineSpacing(son ? 2 : 0)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .accessibilityElement(children: .combine)
                }
            }
        }
    }
}

/// "Dinliyorum" + ses olcer + sure + vazgec ipucu.
struct DinliyorAlani: View {
    @Environment(KonusDenetcisi.self) private var denetci
    let kilitli: Bool
    let kucuk: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: kucuk ? 14 : 20) {
            VStack(alignment: .leading, spacing: 6) {
                Text("Dinliyorum")
                    .font(Grafit.kalin(kucuk ? 22 : 28))
                    .tracking(-0.4)
                Text(kilitli ? "Bitince dokun, söylediğini sunucuya gönderirim."
                             : "Bırakınca söylediğini sunucuya gönderirim.")
                    .font(Grafit.normal(kucuk ? 14 : 15))
                    .foregroundStyle(Grafit.soluk)
            }
            HStack(spacing: 14) {
                SesOlceri(seviyeler: denetci.seviyeler)
                    .frame(height: kucuk ? 52 : 64)
                TimelineView(.periodic(from: .now, by: 0.25)) { zaman in
                    let gecen = denetci.kayitBaslangici.map { max(0, zaman.date.timeIntervalSince($0)) } ?? 0
                    Text(Self.sure(gecen))
                        .font(Grafit.yari(17))
                        .monospacedDigit()
                }
            }
            .padding(.horizontal, 16)
            .frame(minHeight: kucuk ? 72 : 88)
            .background(Grafit.yuzey, in: RoundedRectangle(cornerRadius: 22, style: .continuous))

            if kilitli {
                Button { denetci.vazgecildi() } label: {
                    HStack(spacing: 6) {
                        Image(systemName: "xmark").font(.system(size: 13, weight: .semibold))
                        Text("Vazgeç").font(Grafit.yari(13))
                    }
                    .foregroundStyle(Grafit.soluk)
                    .padding(.horizontal, 16)
                    .cizgiHap()
                }
                .buttonStyle(.plain)
                .frame(maxWidth: .infinity)
            } else if !kucuk {
                HStack(spacing: 6) {
                    Image(systemName: "chevron.up").font(.system(size: 13, weight: .semibold))
                    Text("Vazgeçmek için parmağını yukarı kaydır").font(Grafit.yari(13))
                }
                .foregroundStyle(Grafit.soluk)
                .frame(maxWidth: .infinity)
            }
        }
    }

    static func sure(_ sn: TimeInterval) -> String {
        let s = Int(sn)
        return "\(s / 60):" + String(format: "%02d", s % 60)
    }
}

/// Leylak cubuklar: dolanlar ses seviyesi, gerisi sonuk nokta.
struct SesOlceri: View {
    let seviyeler: [Double]

    var body: some View {
        GeometryReader { alan in
            let n = KonusDenetcisi.olcerCubugu
            HStack(alignment: .center, spacing: 0) {
                ForEach(0..<n, id: \.self) { i in
                    let dolu = i < seviyeler.count
                    let s = dolu ? seviyeler[i] : 0
                    Capsule()
                        .fill(dolu ? Grafit.leylak : Grafit.sonuk)
                        .frame(width: 5, height: dolu ? max(6, 6 + s * (alan.size.height - 6)) : 6)
                    if i < n - 1 { Spacer(minLength: 1) }
                }
            }
            .frame(maxHeight: .infinity)
        }
        .animation(.easeOut(duration: 0.12), value: seviyeler)
        .accessibilityHidden(true)
    }
}

/// Duyulan + cevap + calma satiri.
private struct CevapAlani: View {
    @Environment(KonusDenetcisi.self) private var denetci
    let tur: KonusTuru
    let kucuk: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: kucuk ? 14 : 18) {
            if !tur.duyulan.isEmpty {
                VStack(alignment: .leading, spacing: 4) {
                    Text("Duyulan").font(Grafit.yari(13)).foregroundStyle(Grafit.soluk)
                    Text("“\(tur.duyulan)”")
                        .font(Grafit.normal(kucuk ? 15 : 17))
                        .foregroundStyle(Grafit.soluk)
                }
            }
            if !tur.cevap.isEmpty {
                Text(tur.cevap)
                    .font(Grafit.kalin(kucuk ? 20 : 26))
                    .tracking(-0.3)
                    .lineSpacing(2)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .textSelection(.enabled)
            }
            if denetci.calici.sesVar {
                CalmaSatiri()
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct CalmaSatiri: View {
    @Environment(KonusDenetcisi.self) private var denetci

    var body: some View {
        let c = denetci.calici
        HStack(spacing: 12) {
            Button {
                if c.caliyor { c.durdur() } else { c.bastan() }
            } label: {
                Image(systemName: c.caliyor ? "stop.fill" : "play.fill")
                    .font(.system(size: 15, weight: .semibold))
                    .frame(width: 44, height: 44)
                    .background(Grafit.kabarik, in: Circle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(c.caliyor ? "Sesi durdur" : "Tekrar dinle")

            VStack(spacing: 7) {
                HStack {
                    Text(c.caliyor ? "Ahmet okuyor" : "Tekrar dinle")
                    Spacer()
                    Text("\(DinliyorAlani.sure(c.konum)) / \(DinliyorAlani.sure(c.sure))")
                        .monospacedDigit()
                }
                .font(Grafit.yari(13))
                .foregroundStyle(Grafit.soluk)
                GeometryReader { alan in
                    let oran = c.sure > 0 ? min(1, c.konum / c.sure) : 0
                    ZStack(alignment: .leading) {
                        Capsule().fill(Grafit.iz)
                        Capsule().fill(Grafit.yazi).frame(width: alan.size.width * oran)
                    }
                }
                .frame(height: 4)
            }
        }
    }
}

/// Mercan kart + tek "Tekrar dene". Sunucu adresi hic yoksa denenecek bir
/// sey yok: karttaki yazi Ayarlar'a yonlendirir (Mac'te dugmesiyle).
struct SorunAlani: View {
    @Environment(KonusDenetcisi.self) private var denetci
    let sorun: KonusSorunu
    let kucuk: Bool

    var body: some View {
        VStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 6) {
                Text(sorun.baslik)
                    .font(Grafit.kalin(17))
                    .foregroundStyle(Grafit.mercan)
                Text(sorun.aciklama(tailscaleVar: denetci.adresler.uzak != nil))
                    .font(Grafit.normal(15))
                    .foregroundStyle(Grafit.yazi)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(16)
            .background(Grafit.mercanZemin, in: RoundedRectangle(cornerRadius: 16, style: .continuous))

            if sorun.tur == .adresYok {
                #if os(macOS)
                SettingsLink {
                    Text("Ayarları aç").font(Grafit.yari(15))
                        .frame(maxWidth: .infinity, minHeight: 52)
                        .foregroundStyle(Grafit.murekkep)
                        .background(Grafit.kagit, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                #endif
            } else {
                tekrarDugmesi
            }
        }
    }

    private var tekrarDugmesi: some View {
        VStack(spacing: 12) {
            Button {
                Task { await denetci.tekrarDene() }
            } label: {
                HStack(spacing: 8) {
                    if denetci.yoklaniyor {
                        ProgressView().controlSize(.small).tint(sorun.baglantiYok ? Grafit.murekkep : Grafit.yazi)
                    } else {
                        Image(systemName: "arrow.clockwise").font(.system(size: 15, weight: .semibold))
                    }
                    Text("Tekrar dene").font(Grafit.yari(15))
                }
                .frame(maxWidth: .infinity, minHeight: 52)
                // Baglanti yokken konus dugmesi kapali: asil dugme bu.
                .foregroundStyle(sorun.baglantiYok ? Grafit.murekkep : Grafit.yazi)
                .background(sorun.baglantiYok ? Grafit.kagit : Grafit.kabarik,
                            in: RoundedRectangle(cornerRadius: 16, style: .continuous))
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .disabled(denetci.yoklaniyor)

            if sorun.baglantiYok {
                Text("Denenen: \(denetci.denenenler)")
                    .font(Grafit.yari(13))
                    .foregroundStyle(Grafit.soluk)
                    .frame(maxWidth: .infinity)
                    .padding(.top, 4)
            }
        }
    }
}
