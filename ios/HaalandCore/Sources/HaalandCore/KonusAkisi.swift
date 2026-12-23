import Foundation

/// Bir konusma turu: ne duyuldu, Haaland ne dedi.
public struct KonusTuru: Equatable, Sendable, Identifiable {
    public let id: Int
    public let zaman: Date
    public let duyulan: String
    public let cevap: String
    public let durum: KonusCevabi.Durum
    /// Haaland soru sordu: dugme "devam et" der (kayit kendiliginden acilmaz).
    public let devam: Bool
    /// Turda degisen cihazlar (ada: ilkinin degeri; panel: isaret).
    public let degisen: [DegisenCihaz]

    public init(id: Int, zaman: Date, duyulan: String, cevap: String,
                durum: KonusCevabi.Durum, devam: Bool, degisen: [DegisenCihaz] = []) {
        self.id = id
        self.zaman = zaman
        self.duyulan = duyulan
        self.cevap = cevap
        self.durum = durum
        self.devam = devam
        self.degisen = degisen
    }
}

/// Konus ekraninin durum makinesi. Saf ve test edilir; kayit, ag ve ses
/// calma uygulamadadir, buraya yalniz olaylar gelir.
///
///     hazir ──basla──> dinliyor ──gonder──> dusunuyor ──cevap──> cevap
///       ^                 │ vazgec              │ vazgec  └─hata──> sorun
///       └─────────────────┴─────────────────────┘
///     cevap / sorun ──basla──> dinliyor     sorun ──tekrarDene──> hazir
///
/// Her gonderim bir `nesil` alir; vazgecilen ya da eskiyen turun cevabi
/// gelirse yok sayilir (vazgec dedikten sonra ekran degismez, ses calmaz).
/// `tekrarDene` kaydi YENIDEN YOLLAMAZ — 504'te komut uygulanmis olabilir;
/// yalniz hazira doner, kullanici yeniden konusur.
public struct KonusAkisi: Equatable, Sendable {
    public enum Hal: Equatable, Sendable {
        case hazir
        /// `kilitli`: dokunup birakildi, kayit "bitir"e dokununca biter.
        /// Degilse basili tutuluyor, birakinca gider.
        case dinliyor(kilitli: Bool)
        case dusunuyor
        case cevap(KonusTuru)
        case sorun(KonusSorunu)
    }

    public static let gecmisSiniri = 8

    public private(set) var hal: Hal = .hazir
    /// Son turlar, eskiden yeniye.
    public private(set) var gecmis: [KonusTuru] = []
    private var nesil = 0
    private var sayac = 0

    public init() {}

    /// Konus dugmesi su an kayit baslatabilir mi. Dinlerken ve dusunurken
    /// hayir; eve hic ulasilamiyorken hayir (once "Tekrar dene").
    public var baslayabilir: Bool {
        switch hal {
        case .hazir, .cevap: true
        case .sorun(let s): !s.baglantiYok
        case .dinliyor, .dusunuyor: false
        }
    }

    public var dinliyor: Bool {
        if case .dinliyor = hal { return true }
        return false
    }

    /// Son cevap soru muydu (dugme "devam et" der).
    public var devamBekleniyor: Bool {
        if case .cevap(let tur) = hal { return tur.devam }
        return false
    }

    /// Kayit basladi. Baslayamiyorsa false (durum degismez).
    @discardableResult
    public mutating func basla() -> Bool {
        guard baslayabilir else { return false }
        hal = .dinliyor(kilitli: false)
        return true
    }

    /// Dokunup hemen birakildi: kayit acik kalir, "bitir"e dokununca gider.
    public mutating func kilitle() {
        guard case .dinliyor = hal else { return }
        hal = .dinliyor(kilitli: true)
    }

    /// Kayit bitti, yollaniyor. Doner: bu gonderimin nesli (cevap/hata
    /// bununla gelir). Dinlemiyorsa nil.
    public mutating func gonder() -> Int? {
        guard case .dinliyor = hal else { return nil }
        nesil += 1
        hal = .dusunuyor
        return nesil
    }

    /// Kayitta yukari kaydirma / vazgec, ya da dusunurken "Dokun, vazgeç".
    /// Dusunurken vazgecilirse gelecek cevap yok sayilir.
    public mutating func vazgec() {
        switch hal {
        case .dinliyor:
            hal = .hazir
        case .dusunuyor:
            nesil += 1
            hal = .hazir
        default:
            break
        }
    }

    /// Kayit yollanamayacak kadar kisaydi: sessizce hazira.
    public mutating func kayitKisa() {
        guard case .dinliyor = hal else { return }
        hal = .hazir
    }

    public mutating func cevapGeldi(_ c: KonusCevabi, nesil gelen: Int, zaman: Date = Date()) {
        guard gelen == nesil, case .dusunuyor = hal else { return }
        sayac += 1
        let tur = KonusTuru(id: sayac, zaman: zaman, duyulan: c.duyulan, cevap: c.cevap,
                            durum: c.durum, devam: c.devam, degisen: c.degisen)
        gecmis.append(tur)
        if gecmis.count > Self.gecmisSiniri { gecmis.removeFirst(gecmis.count - Self.gecmisSiniri) }
        hal = .cevap(tur)
    }

    public mutating func hataGeldi(_ hata: Error, nesil gelen: Int) {
        guard gelen == nesil, case .dusunuyor = hal else { return }
        hal = .sorun(KonusSorunu(hata: hata))
    }

    /// Uygulamanin kendi sorunu (mikrofon izni, kayit acilmadi) ya da
    /// yoklamada eve ulasilamadi. Dusunurken gelmez (tur suruyor).
    public mutating func sorunOldu(_ sorun: KonusSorunu) {
        if case .dusunuyor = hal { return }
        hal = .sorun(sorun)
    }

    /// Yoklama: eve ulasilamadi. `adresVar` false ise hic adres yazilmamis
    /// ("Sunucu adresi yok"), true ise yazilan adres cevap vermiyor ("Eve
    /// ulaşamıyorum"). Yalniz hazirken ya da zaten baglanti sorunu
    /// gosterilirken degisir: adres yeni yazildiysa eski "adres yok" kalmaz;
    /// suren tur, cevap ve baska sorunlar bozulmaz.
    public mutating func yoklamadaUlasilamadi(adresVar: Bool) {
        let yeni = KonusSorunu(adresVar ? .baglanti : .adresYok)
        switch hal {
        case .hazir:
            hal = .sorun(yeni)
        case .sorun(let s) where s.baglantiYok:
            hal = .sorun(yeni)
        default:
            break
        }
    }

    /// Yoklama: eve yine ulasiliyor. Yalniz "bağlantı yok" sorununu kaldirir.
    public mutating func baglantiGeldi() {
        if case .sorun(let s) = hal, s.baglantiYok { hal = .hazir }
    }

    /// "Tekrar dene": hazira doner. Kayit yeniden yollanmaz.
    public mutating func tekrarDene() {
        if case .sorun = hal { hal = .hazir }
    }

    // MARK: - Eylem Dugmesi / "Konuş" kontrolu

    /// Kontrole basilinca ne olur.
    public enum KontrolEylemi: Equatable, Sendable {
        /// Eller serbest kayit baslar.
        case dinle
        /// Suren kayit bitip yollanir (ikinci basis).
        case gonder
        /// Cevap bekleniyor: basis yok sayilir (ayni komut iki kez gitmesin).
        case bekle
    }

    public var kontrolEylemi: KontrolEylemi {
        switch hal {
        case .dinliyor: .gonder
        case .dusunuyor: .bekle
        case .hazir, .cevap, .sorun: .dinle
        }
    }

    /// Kontrolden kayit: ekranda "Tekrar dene" goremeyen kullanici icin onceki
    /// sorun (baglanti dahil) temizlenir; kayit eller serbest (kilitli) baslar.
    /// Dusunurken ya da zaten dinlerken false.
    @discardableResult
    public mutating func kontrolleBasla() -> Bool {
        guard kontrolEylemi == .dinle else { return false }
        if case .sorun = hal { hal = .hazir }
        guard basla() else { return false }
        kilitle()
        return true
    }
}
