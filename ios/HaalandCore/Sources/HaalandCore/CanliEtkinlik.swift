import Foundation

/// Uygulamadan cikinca adada ve kilit ekraninda gorunen Canli Etkinlik
/// (dusunuyor / cevap / kilit ekrani gorunumleri).
/// Uygulama ve "HaalandCanliEtkinlik" uzantisi AYNI turu kullanir; ActivityKit
/// etkinligi bu turun adiyla eslestirir.
///
/// Durum (ContentState) burada saf tutulur ve test edilir; ActivityKit
/// uyumu yalniz iOS'ta (asagida). Durumun boyutu ActivityKit'te ~4 KB ile
/// sinirli: yazilar `metinSiniri`na kisaltilir.
public struct KonusEtkinligi: Codable, Hashable, Sendable {
    /// Turun yollandigi an.
    public var baslangic: Date

    public init(baslangic: Date) {
        self.baslangic = baslangic
    }

    public struct Durum: Codable, Hashable, Sendable {
        public enum Asama: String, Codable, Hashable, Sendable {
            /// Eller serbest kayit (Eylem Dugmesi / "Konuş" kontrolu): susunca
            /// kendiliginden gider; "Gönder" dugmesi erken bitirir. Uygulama
            /// icindeki basili tut-konus bu hali baslatmaz.
            case dinliyor
            /// Sunucu cevabi hazirliyor.
            case dusunuyor
            /// Cevap yazi olarak geldi.
            case cevap
            /// Tur bir sorunla bitti.
            case sorun
            /// Arka plan suresi doldu, cevap beklenemedi: "Cevabı görmek için aç".
            case acGerek
        }

        public var asama: Asama
        /// Yaziya dokulen soz (bos olabilir).
        public var duyulan: String
        /// Buyuk satir: cevap, sorun basligi ya da "Bir saniye…".
        public var metin: String
        /// Adanin sag yanindaki kisa yazi ("Tamam", "Soru", "Sorun").
        public var kisa: String
        /// Nokta yesil mi (bitti, iyi) yoksa mercan mi (sorun).
        public var iyi: Bool
        /// Dusunurken sayacin baslangici; cevapta cevabin saati.
        public var zaman: Date
        /// Cevapta degisen ilk cihazin simgesi + degeri ("%80"); yoksa nil
        /// ve `kisa` gosterilir. Eski surumun durumunda alan yok: nil.
        public var degisen: DegisenOzeti?
        /// Sorun basliginin altindaki ne yapmali satiri (yalniz kontrolun
        /// kendi sorunlari: izin, duyamadi). Eski surumun durumunda yok: nil.
        public var aciklama: String?

        public init(asama: Asama, duyulan: String, metin: String, kisa: String,
                    iyi: Bool, zaman: Date, degisen: DegisenOzeti? = nil,
                    aciklama: String? = nil) {
            self.asama = asama
            self.duyulan = duyulan
            self.metin = metin
            self.kisa = kisa
            self.iyi = iyi
            self.zaman = zaman
            self.degisen = degisen
            self.aciklama = aciklama
        }
    }

    /// Adada / kilit ekraninda degisen cihazin ozeti: ilk degisenin simgesi
    /// ve degeri, geri kalanlarin sayisi ("+2"). Listenin kendisi durumda
    /// TASINMAZ (4 KB siniri): yalniz bu uc kisa alan.
    public struct DegisenOzeti: Codable, Hashable, Sendable {
        /// SF Symbol adi (`DegisenCihaz.simge(tur:)`).
        public var simge: String
        /// "%80", "Kapalı", "22°" — en cok `degerSiniri` harf.
        public var deger: String
        /// Ilkinden sonra degisen kac cihaz / rutin daha var.
        public var ek: Int

        public init(simge: String, deger: String, ek: Int) {
            self.simge = simge
            self.deger = deger
            self.ek = ek
        }

        /// "%80 +2" (erisilebilirlik ve tek satir yazi icin).
        public var yazi: String { ek > 0 ? "\(deger) +\(ek)" : deger }
    }

    /// Kilit ekrani ve genisletilmis ada uc-dort satir gosterir; fazlasi kesilir.
    public static let metinSiniri = 180
    /// Adanin yanindaki degerin en uzunu (sunucu da 24'te keser).
    public static let degerSiniri = 24
    /// Cevap geldikten sonra etkinligin kalma suresi ("birkaç dakika").
    public static let cevapKalmaSuresi: TimeInterval = 4 * 60
    /// Sorunla ya da "aç" ile biten etkinligin kalma suresi.
    public static let sorunKalmaSuresi: TimeInterval = 2 * 60
    /// Dusunurken bu sure gecerse etkinlik bayat sayilir (istemci zaman asimi).
    public static let dusunmeBayatlamasi: TimeInterval = Ev.konusZamanAsimi

    // MARK: - eslemeler

    public static func dinliyor(baslangic: Date) -> Durum {
        Durum(asama: .dinliyor, duyulan: "", metin: "Dinliyor", kisa: "", iyi: true, zaman: baslangic)
    }

    public static func dusunuyor(baslangic: Date) -> Durum {
        Durum(asama: .dusunuyor, duyulan: "", metin: "Bir saniye…", kisa: "", iyi: true, zaman: baslangic)
    }

    public static func cevap(_ tur: KonusTuru) -> Durum {
        let metin = tur.cevap.isEmpty ? bosCevap(tur.durum) : tur.cevap
        return Durum(asama: .cevap, duyulan: kisalt(tur.duyulan), metin: kisalt(metin),
                     kisa: kisaOzet(tur), iyi: iyiMi(tur), zaman: tur.zaman,
                     degisen: degisenOzeti(tur))
    }

    /// Turda degisen cihaz varsa ilkinin simgesi + degeri ve "+N"; yoksa
    /// (ya da tur sorunla bittiyse) nil — bugunku "Tamam" / "Soru" kalir.
    public static func degisenOzeti(_ tur: KonusTuru) -> DegisenOzeti? {
        guard iyiMi(tur), let ilk = tur.degisen.first else { return nil }
        let deger = kisalt(ilk.ozet, degerSiniri)
        guard !deger.isEmpty else { return nil }
        return DegisenOzeti(simge: ilk.simge, deger: deger, ek: tur.degisen.count - 1)
    }

    public static func sorun(_ sorun: KonusSorunu, zaman: Date) -> Durum {
        Durum(asama: .sorun, duyulan: "", metin: sorun.baslik, kisa: "Sorun", iyi: false, zaman: zaman)
    }

    public static func acGerek(zaman: Date) -> Durum {
        Durum(asama: .acGerek, duyulan: "", metin: "Cevabı görmek için aç", kisa: "Aç", iyi: true, zaman: zaman)
    }

    // MARK: - Eylem Dugmesi / "Konuş" kontrolu

    /// Dinlerken "Gönder"in yanindaki yazi.
    public static let dinlemeIpucu = "Susunca kendiliğinden gider"

    /// Mikrofon izni yok. Izin yalniz uygulama ondeyken sorulabilir;
    /// bir kez reddedildiyse yalniz Ayarlar'dan verilir.
    public static func izinGerek(reddedildi: Bool, zaman: Date) -> Durum {
        Durum(asama: .sorun, duyulan: "", metin: "Mikrofon izni yok", kisa: "İzin", iyi: false,
              zaman: zaman,
              aciklama: reddedildi ? "Ayarlar’dan Haaland’a mikrofon izni ver"
                                   : "Uygulamayı bir kez açıp mikrofon izni ver")
    }

    /// Sunucu adresi hic yazilmamis: kontrol kayit acmaz, hicbir sey yollanmaz.
    public static func adresGerek(zaman: Date) -> Durum {
        Durum(asama: .sorun, duyulan: "", metin: "Sunucu adresi yok", kisa: "Adres", iyi: false,
              zaman: zaman, aciklama: "Haaland’ı açıp Ayarlar’dan adresi yaz")
    }

    /// Kontrolle acilan kayitta hic konusma duyulmadi: hicbir sey yollanmadi.
    public static func duyamadi(zaman: Date) -> Durum {
        Durum(asama: .sorun, duyulan: "", metin: "Seni duyamadım", kisa: "Duyamadı", iyi: false,
              zaman: zaman, aciklama: "Bir daha bas, sonra konuş")
    }

    /// Telefon kayda arka planda izin vermedi (ya da mikrofon baska yerde).
    public static func mikrofonAcilmadi(zaman: Date) -> Durum {
        Durum(asama: .sorun, duyulan: "", metin: "Mikrofon açılmadı", kisa: "Sorun", iyi: false,
              zaman: zaman, aciklama: "Haaland’ı açıp oradan konuş")
    }

    /// Adanin sag yanindaki (ve uygulamadaki ozet hapindaki) kisa yazi,
    /// turda degisen cihaz YOKSA (varsa `degisenOzeti` gosterilir).
    public static func kisaOzet(_ tur: KonusTuru) -> String {
        switch tur.durum {
        case .tamam, .bilinmiyor: tur.devam ? "Soru" : "Tamam"
        case .bos: "Duyamadı"
        case .sinir: "Sınır"
        case .hata: "Sorun"
        }
    }

    public static func iyiMi(_ tur: KonusTuru) -> Bool {
        switch tur.durum {
        case .tamam, .bilinmiyor: true
        case .bos, .sinir, .hata: false
        }
    }

    static func bosCevap(_ durum: KonusCevabi.Durum) -> String {
        switch durum {
        case .bos: "Seni duyamadım."
        default: "Bitti."
        }
    }

    /// Yaziyi `sinir` karaktere indirir; kesilirse sona "…" koyar.
    public static func kisalt(_ metin: String, _ sinir: Int = metinSiniri) -> String {
        let temiz = metin.trimmingCharacters(in: .whitespacesAndNewlines)
        guard temiz.count > sinir else { return temiz }
        let kesik = temiz.prefix(sinir - 1).trimmingCharacters(in: .whitespaces)
        return kesik + "…"
    }
}

#if os(iOS)
import ActivityKit

extension KonusEtkinligi: ActivityAttributes {
    public typealias ContentState = Durum
}
#endif

/// Uygulamanin kendi adresleri (`haaland://...`). Canli Etkinlik'teki tek
/// baglanti "Konuş": uygulamayi dinlemeye hazir acar (kayit baslatmaz).
public enum UygulamaBaglantisi: Equatable, Sendable {
    case konus

    public static let sema = "haaland"
    public static let konusAdresi = URL(string: "haaland://konus")!

    /// `haaland://konus` (ya da `haaland:konus`, `haaland:///konus`).
    /// Baska sema ya da tanimsiz hedef nil.
    public init?(_ adres: URL) {
        guard adres.scheme?.lowercased() == Self.sema else { return nil }
        let hedef = (adres.host(percentEncoded: false) ?? "").isEmpty
            ? adres.path(percentEncoded: false).trimmingCharacters(in: CharacterSet(charactersIn: "/"))
            : adres.host(percentEncoded: false) ?? ""
        switch hedef.lowercased() {
        case "konus": self = .konus
        default: return nil
        }
    }
}
