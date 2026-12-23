import Foundation

/// iPhone'daki geri bildirim karti:
/// dinliyor, dusunuyor ve cevap Dinamik Ada'dan siyah kart olarak buyur;
/// cevabin sesi bitince kart once adanin iki yaninda kisa bir ozete
/// ("hap", 2 sn), sonra adaya doner.
///
///     kapali ──basla──> dinliyor ──gonder──> dusunuyor ──cevap──> cevap
///        ^                 │ vazgec              │ vazgec           │ ses bitti / dokun / yukari it
///        └─────────────────┴─────────────────────┘                  v
///        └──────────────────────────── ozetBitti ──────────────── ozet
///
/// Kart, `KonusAkisi`ndan ayridir: akis cevapta kalir (gecmis, "devam et"),
/// kart ise kapanir. Saf ve test edilir; zamanlayicilar uygulamadadir.
public struct AdaKarti: Equatable, Sendable {
    public enum Hal: Equatable, Sendable {
        case kapali
        case dinliyor(kilitli: Bool)
        case dusunuyor
        case cevap(KonusTuru)
        /// Kart toplandi: adanin iki yaninda logo + kisa ozet.
        case ozet(KonusTuru)
        case sorun(KonusSorunu)
    }

    /// Ozet hapinin adada kalma suresi (T3iKapanis 2).
    public static let ozetSuresi: TimeInterval = 2
    /// Sesli cevapta ses bittikten sonra kartin toplanmaya baslamasi.
    public static let sesSonrasiBekleme: TimeInterval = 0.6
    /// Sorun karti kendiliginden kapanir (Gecmis sekmesinde yine durur).
    public static let sorunSuresi: TimeInterval = 8

    public private(set) var hal: Hal = .kapali
    /// Kapatilan son cevabin kimligi: akis ayni cevapta kalirken kart
    /// yeniden acilmasin.
    private var kapananTur: Int?

    public init() {}

    /// Kart acik mi (saat ve pil gizlenir). Ozet hapi da saatin ustune
    /// tastigi icin acik sayilir; yalniz `kapali`da durum cubugu doner.
    public var durumCubuguGizli: Bool { hal != .kapali }

    /// Konus akisi degisti; kart ona uyar.
    public mutating func akisDegisti(_ yeni: KonusAkisi.Hal) {
        switch yeni {
        case .hazir:
            // Vazgec, kisa kayit, "Tekrar dene", baglanti geldi.
            if case .ozet = hal { return }
            hal = .kapali
        case .dinliyor(let kilitli):
            hal = .dinliyor(kilitli: kilitli)
        case .dusunuyor:
            hal = .dusunuyor
        case .cevap(let tur):
            if kapananTur == tur.id { return }
            switch hal {
            case .cevap(let eski) where eski.id == tur.id: return
            case .ozet(let eski) where eski.id == tur.id: return
            default: hal = .cevap(tur)
            }
        case .sorun(let sorun):
            // Acilistaki yoklamada eve ulasilamamasi kart acmaz (Ev
            // sekmesi zaten "Eve ulaşılamıyor" der); yalniz bir turun
            // ya da basisin sonucu olan sorun gosterilir.
            if sorun.baglantiYok, hal == .kapali { return }
            hal = .sorun(sorun)
        }
    }

    /// Cevabin sesi bitti (ya da hic yoktu ve okuma suresi doldu).
    public mutating func sesBitti() {
        guard case .cevap(let tur) = hal else { return }
        hal = .ozet(tur)
    }

    /// Karta dokunuldu ya da yukari itildi: cevap ayni yoldan (ozet) toplanir,
    /// sorun dogrudan kapanir. Dinlerken ve dusunurken kart kapanmaz.
    public mutating func kapat() {
        switch hal {
        case .cevap(let tur): hal = .ozet(tur)
        case .ozet(let tur): kapananTur = tur.id; hal = .kapali
        case .sorun: hal = .kapali
        default: break
        }
    }

    /// Ozet suresi doldu: yalniz ada kalir. `tur`: zamanlayicinin kurdugu
    /// ozet (arada yeni tur basladiysa dokunmaz).
    public mutating func ozetBitti(_ tur: Int) {
        guard case .ozet(let t) = hal, t.id == tur else { return }
        kapananTur = tur
        hal = .kapali
    }

    /// Sorun karti suresi doldu.
    public mutating func sorunBitti(_ sorun: KonusSorunu) {
        guard case .sorun(let s) = hal, s == sorun else { return }
        hal = .kapali
    }

    /// Sessiz cevabin (ses yok ya da arka planda geldi) kartta kalma
    /// suresi: kelime basina ~0,4 sn, 4 ile 12 sn arasi.
    public static func okumaSuresi(_ metin: String) -> TimeInterval {
        let kelime = metin.split(whereSeparator: { $0.isWhitespace }).count
        return min(12, max(4, 1.5 + Double(kelime) * 0.4))
    }
}

/// Dinamik Ada'nin ekrandaki yeri (pt). Adali iPhone'larda ust guvenli
/// alan, adanin altindan 11 pt sonra biter: 15 Pro'da 59 (ada ustten 11),
/// 16 Pro / 17'lerde 62 (ada ustten 14). Ada 126 x 37 pt, ortada.
public struct AdaCercevesi: Equatable, Sendable {
    public let x: Double
    public let y: Double
    public let genislik: Double
    public let yukseklik: Double

    public static let genislik: Double = 126
    public static let yukseklik: Double = 37
    /// Adanin altindan guvenli alanin sonuna kadar.
    static let altBosluk: Double = 11
    /// Bundan kucuk ust boslukta ada yok (centik 44-50, Mac / iPad 0-24).
    static let enAzUstBosluk: Double = 55

    /// Adali cihazda adanin yeri; adasizsa nil (kart ustten iner).
    public static func tahmin(ekranGenisligi: Double, ustBosluk: Double) -> AdaCercevesi? {
        guard ustBosluk >= enAzUstBosluk, ekranGenisligi >= genislik else { return nil }
        let y = ustBosluk - altBosluk - yukseklik
        return AdaCercevesi(x: (ekranGenisligi - genislik) / 2, y: y,
                            genislik: genislik, yukseklik: yukseklik)
    }
}
