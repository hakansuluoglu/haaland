import Foundation
import Observation
import HaalandCore

/// Kahve sayfasinin sunucuyla konustugu uc. Gercegi ev sunucusuna gider;
/// DEBUG onizlemesi sahte veriyle calisir (hicbir aga cikmaz).
protocol KahveKaynagi: Sendable {
    func durum() async throws -> KahveDurumu
    func menu() async throws -> KahveMenusu
    func eylem(_ ad: String, deger: EvEylemDegeri?) async throws
}

/// Ev sunucusu (adres: Ayarlar'daki ev agi, olmazsa Tailscale). Okumalar baska
/// adreste bir kez tekrar denenebilir; eylemler TEK atistir — zaman asimi
/// "gitmedi" demek degil, icecek iki kez baslamasin.
struct SunucuKahveKaynagi: KahveKaynagi {
    let secici: EvAdresSecici
    var kimlik = "kahve"

    func durum() async throws -> KahveDurumu {
        let kimlik = kimlik
        return try await secici.dene { try await $0.kahveDurum(kimlik: kimlik) }
    }

    func menu() async throws -> KahveMenusu {
        let kimlik = kimlik
        return try await secici.dene { try await $0.kahveMenu(kimlik: kimlik) }
    }

    func eylem(_ ad: String, deger: EvEylemDegeri?) async throws {
        // Icecek yalniz ev agindan baslar (sunucu Tailscale'e 403 der).
        // Disarida secilip hatirlanan Tailscale adresi eve donunce de
        // calismaya devam eder; baslatmadan once adaylari bastan (ev agi
        // once) yoklayalim ki evdeyken ev agindan gidilsin.
        if ad == "icecek" || ad == "favori" {
            await secici.dogrula()
        }
        guard let taban = await secici.adres() else { throw EvHatasi.adresYok }
        do {
            try await Ev(taban: taban).eylem(kimlik: kimlik, ad: ad, deger: deger)
        } catch EvHatasi.ulasilamadi {
            await secici.unut()   // sonraki okuma adresi yeniden yoklasin
            throw EvHatasi.ulasilamadi
        }
    }
}

/// Kartta secili icecek ve ayarlari. Kural yok: favorinin kayitli ayari ve
/// menunun varsayilanlari sunucudan; burada yalniz kullanicinin secimi durur.
struct KahveSecimi: Equatable {
    /// Makinedeki favori numarasi; listeden secildiyse nil.
    var favori: Int?
    /// Menu anahtari; favorinin programi bilinmiyorsa bos.
    var program: String
    var ad: String
    var ayarlar: KahveAyarlari
    /// Secildigi andaki ayarlar ("Kayıtlı ayara dön" buna doner).
    var kayitli: KahveAyarlari

    var degisti: Bool { ayarlar != kayitli }
}

/// Acik jeton: altinda secenekler acilir.
enum KahveJetonu: Equatable { case sertlik, boy, sut }

@Observable
@MainActor
final class KahveModeli {
    private(set) var durum: KahveDurumu?
    private(set) var menu: KahveMenusu?
    /// Son okuma basarisizsa sebebi (ulasilamadi, ev disinda 503 …).
    private(set) var okumaHatasi: String?
    /// Sunucuda `kahve` kimlikli cihaz yok (404) ya da sunucu adresi hic
    /// yazilmamis: hap gizlenir, yoklama seyrek surer (cihaz sonra eklenirse
    /// hap kendiliginden cikar).
    private(set) var makineYok = false
    /// Son eylemin hatasi (403 ev agi disi, makine reddi …): oldugu gibi gosterilir.
    var eylemHatasi: Kimlikli<String>?
    /// Suren eylem ("ac", "baslat"); dugmeler bu arada kilitli.
    private(set) var suren: String?
    /// "Kahven hazır": hazirlaniyor -> hazir gecisi goruldu. Tamam'a, sayfa
    /// kapanana ya da birkac dakika gecene kadar (ertesi sabah sayfa
    /// "Afiyet olsun"la acilmasin).
    var bitti: Bool {
        get { bittiAn.map { Date.now.timeIntervalSince($0) < Self.bittiSuresi } ?? false }
        set { bittiAn = newValue ? .now : nil }
    }
    private var bittiAn: Date?
    private static let bittiSuresi: TimeInterval = 180
    var secim: KahveSecimi?
    var acikJeton: KahveJetonu?
    var bakimAcik = false
    var tumDunya = false

    private let kaynak: any KahveKaynagi

    init(kaynak: any KahveKaynagi) {
        self.kaynak = kaynak
    }

    private static func makineYokDemek(_ hata: Error) -> Bool {
        switch hata as? EvHatasi {
        case .adresYok: true
        case .sunucuHatasi(let kod, _): kod == 404
        default: false
        }
    }

    /// Uygulamanin paylasilan adres secicisiyle (Konus ekraniyla ayni yol).
    static func sunucudan(secici: EvAdresSecici) -> KahveModeli {
        KahveModeli(kaynak: SunucuKahveKaynagi(secici: secici))
    }

    // MARK: - gorunum icin

    /// Ekrana cizilen hal: okuma dustuyse baglanti yok.
    var hal: KahveHali {
        if okumaHatasi != nil { return .baglantiYok }
        return durum?.hal ?? .bilinmiyor
    }

    var halMetni: String {
        if okumaHatasi != nil { return "Bağlantı yok" }
        guard let durum else { return "Bakılıyor…" }
        return durum.halMetni.isEmpty ? "—" : durum.halMetni
    }

    /// Baslatmanin neden olmadigi (sunucudan) ya da okuma hatasi.
    var engel: String? {
        okumaHatasi ?? durum?.baslatmaEngeli
    }

    var favoriler: [KahveFavorisi] { durum?.favoriler ?? [] }

    /// Secili icecegin menu kaydi (secenekler icin).
    var seciliIcecek: KahveIcecegi? { menu?.icecek(secim?.program) }

    /// Hazirlanirken ya da biri makinedeyken secim seritleri kilitli.
    var seritlerKilitli: Bool { hal == .hazirlaniyor || hal == .elle }

    // MARK: - okuma

    func yenile() async {
        do {
            let yeni = try await kaynak.durum()
            // Yalniz hazir'a donus "bitti" sayilir; uyari / uyku / elle degil.
            // (Makinede iptal edilen icecek de hazir'a doner: ayirt edilemez.)
            if durum?.hal == .hazirlaniyor, okumaHatasi == nil, yeni.hal == .hazir {
                bitti = true
            }
            if yeni.hal == .hazirlaniyor { bitti = false }
            durum = yeni
            okumaHatasi = nil
            makineYok = false
        } catch {
            okumaHatasi = Self.metin(error)
            makineYok = Self.makineYokDemek(error)
        }
        if menu == nil, let m = try? await kaynak.menu() {
            menu = m
        }
        secimiKur()
    }

    /// Sayfa acikken sik, kapaliyken seyrek yoklar (sunucu da kisa sure
    /// onbellekler). Gorunum kapaninca `Task` iptal olur.
    func yokla(sayfaAcik: Bool) async {
        while !Task.isCancelled {
            await yenile()
            let aralik: Duration
            switch (sayfaAcik, hal) {
            case (true, .hazirlaniyor), (true, .isiniyor): aralik = .milliseconds(1500)
            case (true, _): aralik = .seconds(3)
            default: aralik = .seconds(10)
            }
            try? await Task.sleep(for: aralik)
        }
    }

    // MARK: - secim

    private func secimiKur() {
        if let s = secim {
            // Kullanici dokunmadiysa favorinin makinedeki ayari degisince izle.
            if let no = s.favori, !s.degisti, let f = favoriler.first(where: { $0.no == no }) {
                let yeni = Self.secim(f, menu: menu)
                if yeni.kayitli != s.kayitli || yeni.program != s.program { secim = yeni }
            }
            return
        }
        if let ilk = favoriler.first {
            secim = Self.secim(ilk, menu: menu)
        } else if let ilk = menu?.icecekler.first(where: { $0.grup != .dunya }) ?? menu?.icecekler.first {
            secim = Self.secim(ilk)
        }
    }

    func favoriSec(_ f: KahveFavorisi) {
        secim = Self.secim(f, menu: menu)
        acikJeton = nil
    }

    func icecekSec(_ ic: KahveIcecegi) {
        secim = Self.secim(ic)
        acikJeton = nil
    }

    func kayitliAyaraDon() {
        secim?.ayarlar = secim?.kayitli ?? KahveAyarlari()
        acikJeton = nil
    }

    func jetonDegistir(_ j: KahveJetonu) {
        acikJeton = acikJeton == j ? nil : j
    }

    private static func secim(_ f: KahveFavorisi, menu: KahveMenusu?) -> KahveSecimi {
        let ic = menu?.icecek(f.program)
        var a = f.ayarlar
        if a.ml == nil { a.ml = ic?.secenekler.ml?.varsayilan }
        if a.sutOrani == nil { a.sutOrani = ic?.secenekler.sutOrani?.varsayilan }
        if a.fincan == nil { a.fincan = 1 }
        return KahveSecimi(favori: f.no, program: f.program ?? "", ad: f.ad, ayarlar: a, kayitli: a)
    }

    private static func secim(_ ic: KahveIcecegi) -> KahveSecimi {
        let a = KahveAyarlari(sertlik: nil, ml: ic.secenekler.ml?.varsayilan, fincan: 1,
                              sutOrani: ic.secenekler.sutOrani?.varsayilan)
        return KahveSecimi(favori: nil, program: ic.anahtar, ad: ic.ad, ayarlar: a, kayitli: a)
    }

    // MARK: - eylemler

    /// "Makineyi hazırla": uyandirir (her yerden olur; sunucu karar verir).
    func hazirla() async {
        await calistir("ac") { try await self.kaynak.eylem("ac", deger: nil) }
    }

    /// Basili tutma bitince. Degistirilmemis favori makinedeki kaydiyla
    /// (`favori`), gerisi tam tarifle (`icecek`) baslar. Ev agi disindan
    /// sunucu 403 + Turkce metin doner; metin oldugu gibi gosterilir.
    func baslat() async {
        guard let s = secim else { return }
        let deger: EvEylemDegeri
        let ad: String
        if let no = s.favori, !s.degisti {
            ad = "favori"
            deger = .sayi(no)
        } else {
            ad = "icecek"
            deger = .metin(istek(s).jsonMetni())
        }
        await calistir("baslat") { try await self.kaynak.eylem(ad, deger: deger) }
        if eylemHatasi == nil {
            acikJeton = nil
            bitti = false
        }
    }

    /// Istek yalniz icecegin menude var olan seceneklerini tasir.
    private func istek(_ s: KahveSecimi) -> KahveIcecekIstegi {
        guard let sec = menu?.icecek(s.program)?.secenekler else {
            return KahveIcecekIstegi(program: s.program, ayarlar: s.ayarlar)
        }
        return KahveIcecekIstegi(
            program: s.program,
            sertlik: sec.sertlik == nil ? nil : s.ayarlar.sertlik,
            ml: sec.ml == nil ? nil : s.ayarlar.ml,
            fincan: sec.fincan2 ? (s.ayarlar.fincan ?? 1) : nil,
            sutOrani: sec.sutOrani == nil ? nil : s.ayarlar.sutOrani)
    }

    private func calistir(_ ad: String, _ islem: @escaping @MainActor () async throws -> Void) async {
        guard suren == nil else { return }
        suren = ad
        eylemHatasi = nil
        do {
            try await islem()
        } catch {
            eylemHatasi = Kimlikli(Self.metin(error))
        }
        suren = nil
        await yenile()
    }

    private static func metin(_ hata: Error) -> String {
        (hata as? EvHatasi)?.sunucuMetniYaDaCumle ?? "Ev sunucusuna ulaşamadım."
    }
}

// MARK: - DEBUG onizleme (sahte makine)

#if DEBUG
/// Ag yok: makineden okunan gercek degerlerle (favoriler, sayaclar, bakim)
/// sabit bir hal. Eylemler sahte durumu degistirir.
actor SahteKahveKaynagi: KahveKaynagi {
    private var d: KahveDurumu

    init(hal: KahveHali) {
        d = Self.durum(hal)
    }

    func durum() -> KahveDurumu { d }

    func menu() -> KahveMenusu { Self.menu }

    func eylem(_ ad: String, deger: EvEylemDegeri?) throws {
        switch ad {
        case "ac": d = Self.durum(.isiniyor)
        case "favori", "icecek": d = Self.durum(.hazirlaniyor)
        default: throw EvHatasi.sunucuHatasi(kod: 404, mesaj: "bilinmeyen eylem: \(ad)")
        }
    }

    static let favoriler = [
        KahveFavorisi(no: 1, ad: "Sabah", program: "Americano",
                      ayarlar: KahveAyarlari(sertlik: "Strong", ml: 160, fincan: 1)),
        KahveFavorisi(no: 2, ad: "Cappuccino", program: "Cappuccino",
                      ayarlar: KahveAyarlari(sertlik: "Strong", ml: 180, sutOrani: 70)),
        KahveFavorisi(no: 3, ad: "Öğle", program: "DeadEye",
                      ayarlar: KahveAyarlari(sertlik: "Strong", ml: 240)),
    ]

    static func durum(_ hal: KahveHali) -> KahveDurumu {
        var d = KahveDurumu(
            hal: hal, acik: hal != .uyku, guc: hal == .uyku ? "bekleme modu" : "açık",
            uzaktanBaslatma: hal != .uzaktanKapali, elleKullaniliyor: hal == .elle,
            sayaclar: ["kahve": 1200, "sutlu_kahve": 300, "sicak_su_ml": nil, "sicak_su": 20, "sut": 10],
            bakimaKalan: ["temizlik": 150, "kirec_cozme": 500, "kirec_ve_temizlik": 450, "su_filtresi": nil],
            favoriler: favoriler, baglanti: "bagli", guncel: true, tazelikSn: 1)
        switch hal {
        case .uyku:
            d.halMetni = "Uykuda"
            d.baslatmaEngeli = "Isınırken kısa bir durulama yapar, yaklaşık 40 sn. Çıkıştan biraz su akar; fincanı sonra koy."
        case .isiniyor:
            d.halMetni = "Isınıyor · ~20 sn"
            d.baslatmaEngeli = "Bitince başlatabilirsin."
            d.asama = "durulama"
        case .hazir:
            d.halMetni = "Hazır"
            d.hazir = true
        case .hazirlaniyor:
            d.halMetni = "Hazırlanıyor · Sabah"
            d.baslatmaEngeli = "Şu an bir içecek hazırlanıyor."
            d.asama = "demleme"
            d.ilerleme = 40
            d.icecek = KahveIcecekGorunumu(ad: "Sabah", program: "Americano", favori: 1,
                                           ayarlar: favoriler[0].ayarlar)
        case .elle:
            d.halMetni = "Makinede kullanılıyor"
            d.baslatmaEngeli = "Biri makinede latte macchiato yapıyor. Bitince buradan devam edebilirsin."
            d.ilerleme = 60
            d.icecek = KahveIcecekGorunumu(ad: "Latte macchiato", program: "LatteMacchiato")
        case .uzaktanKapali:
            d.halMetni = "Hazır"
            d.hazir = true
            d.baslatmaEngeli = "Makinenin kendi ekranından, Home Connect ayarlarında açılır. Açılınca bu düğme kendiliğinden gelir."
        case .uyari:
            d.halMetni = "Su bitti"
            d.uyarilar = ["Su tankı boş"]
            d.baslatmaEngeli = "Doldurup yerine tak. Gerisini makine halleder, bu ekran kendiliğinden açılır."
        case .baglantiYok, .bilinmiyor:
            d.halMetni = "Bağlantı yok"
            d.baslatmaEngeli = "Fişi ve WiFi'ı kontrol et."
        }
        return d
    }

    private static func sertlik() -> [KahveSertlikSecenegi] {
        [("VeryMild", "Çok hafif"), ("Mild", "Hafif"), ("Normal", "Orta"), ("Strong", "Sert"), ("VeryStrong", "Çok sert")]
            .map { KahveSertlikSecenegi(deger: $0.0, ad: $0.1) }
    }

    private static func ic(_ anahtar: String, _ ad: String, _ grup: KahveGrubu, ml: [Int],
                           sert: Bool = true, sut: Bool = false, iki: Bool = true) -> KahveIcecegi {
        let boylar = zip(["Küçük", "Orta", "Büyük"], ml).map { KahveBoyu(ad: $0.0, ml: $0.1) }
        let alt = max((ml.first ?? 40) / 2, 20)
        return KahveIcecegi(anahtar: anahtar, ad: ad, grup: grup, secenekler: KahveSecenekleri(
            sertlik: sert ? sertlik() : nil,
            ml: KahveAraligi(enAz: alt, enCok: (ml.last ?? 100) + 60, adim: 10, varsayilan: ml[1], hazirlar: boylar),
            sutOrani: sut ? KahveAraligi(enAz: 0, enCok: 100, adim: 10, varsayilan: 50) : nil,
            fincan2: iki))
    }

    static let menu = KahveMenusu(icecekler: [
        ic("Ristretto", "Ristretto", .sade, ml: [20, 25, 30]),
        ic("Espresso", "Espresso", .sade, ml: [35, 40, 50]),
        ic("EspressoDoppio", "Duble espresso", .sade, ml: [70, 80, 100]),
        ic("EspressoMacchiato", "Espresso macchiato", .sade, ml: [40, 60, 80], sut: true),
        ic("Coffee", "Kahve", .sade, ml: [120, 150, 190]),
        ic("XLCoffee", "XL kahve", .sade, ml: [250, 300, 350]),
        ic("CaffeGrande", "Caffè grande", .sade, ml: [150, 200, 250]),
        ic("Cappuccino", "Kapuçino", .sutlu, ml: [120, 180, 240], sut: true),
        ic("LatteMacchiato", "Latte macchiato", .sutlu, ml: [220, 300, 400], sut: true),
        ic("CaffeLatte", "Caffè latte", .sutlu, ml: [180, 240, 300], sut: true),
        ic("MilkFroth", "Süt köpüğü", .suSut, ml: [80, 120, 180], sert: false, iki: false),
        ic("WarmMilk", "Sıcak süt", .suSut, ml: [100, 150, 200], sert: false, iki: false),
        ic("HotWater", "Sıcak su", .suSut, ml: [100, 200, 300], sert: false, iki: false),
        ic("Americano", "Americano", .dunya, ml: [120, 160, 220]),
        ic("FlatWhite", "Flat white", .dunya, ml: [120, 160, 200], sut: true),
        ic("Cortado", "Cortado", .dunya, ml: [60, 80, 100], sut: true),
        ic("WienerMelange", "Wiener Melange", .dunya, ml: [150, 180, 220], sut: true),
        ic("Galao", "Galão", .dunya, ml: [200, 250, 300], sut: true),
        ic("CafeConLeche", "Café con leche", .dunya, ml: [150, 200, 250], sut: true),
        ic("DeadEye", "Dead eye", .dunya, ml: [200, 240, 300]),
    ])
}
#endif
