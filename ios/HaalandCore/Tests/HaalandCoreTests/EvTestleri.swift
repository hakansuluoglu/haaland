import Testing
import Foundation
@testable import HaalandCore

/// `Ev` istemcisinin testleri. Hicbir sey aga cikmaz, hicbir port acilmaz:
/// `SahteEvProtokolu` (asagida) `URLSession`'in icine yerlesir, istegi yakalar
/// ve hazir yaniti doner. Yanit govdeleri gercek sunucunun (ev/sunucu.py,
/// ev/tests/erisim_dunyasi.py'deki sahte ev) urettiklerinden kopyalandi.
///
/// Sahte protokolun durumu statik oldugu icin testler sirayla kosar
/// (`.serialized`); baska hicbir suite bu protokolu kullanmaz.
@Suite(.serialized)
struct EvTestleri {
    private static let taban = URL(string: "http://192.168.1.50:8757")!

    /// Yaniti hazirlanmis sahte oturumla bir `Ev`.
    private func ev(taban: URL = EvTestleri.taban, kod: Int = 200, _ govde: String) -> Ev {
        SahteEvProtokolu.kur { _, _ in .success((kod, Data(govde.utf8))) }
        return Ev(taban: taban, oturum: SahteEvProtokolu.oturum())
    }

    // MARK: - cihazlar

    private static let cihazlarGovdesi = """
    {"tv": {"ad": "Televizyon", "oda": "Salon", "tur": "tv", "surucu": "sahte",
            "eylemler": [{"ad": "ac", "deger": false, "not": ""}, {"ad": "kapat", "deger": false, "not": ""}],
            "panel": {"yoklama_sn": 8, "eylemler": {"ac": {"etiket": "Aç", "tip": "dugme", "grup": "guc", "sira": 10}}}},
     "lamba": {"ad": "Lamba", "oda": "Salon", "tur": "isik", "surucu": "sahte",
               "eylemler": [{"ad": "ac", "deger": false, "not": ""}, {"ad": "kapat", "deger": false, "not": ""},
                            {"ad": "parlaklik", "deger": true, "not": ""}],
               "panel": {"yoklama_sn": 8, "eylemler": {"parlaklik": {"etiket": "Parlaklık", "tip": "aralik",
                         "grup": "ana", "sira": 40, "en_az": 1, "en_cok": 100, "birim": "%"}}}},
     "kamera": {"ad": "Kamera", "oda": "Çalışma odası", "tur": "kamera", "surucu": "sahte", "ozel": true,
                "eylemler": [{"ad": "ac", "deger": false, "not": ""}]},
     "priz": {"ad": "Priz", "oda": "Çalışma odası", "tur": "diger", "surucu": "yok"}}
    """

    @Test func cihazlarListesiCozulurVeOdayaSonraAdaGoreSiralanir() async throws {
        let liste = try await ev(Self.cihazlarGovdesi).cihazlar()

        // Turkce sira: "Çalışma odası" < "Salon"; oda icinde ada gore.
        #expect(liste.map(\.kimlik) == ["kamera", "priz", "lamba", "tv"])
        #expect(liste[0] == EvCihazi(kimlik: "kamera", ad: "Kamera", oda: "Çalışma odası",
                                     tur: "kamera", ozel: true, eylemler: ["ac"]))
        #expect(liste[2].eylemler == ["ac", "kapat", "parlaklik"])
        #expect(liste[2].ozel == false)
        // Surucusu kurulamamis cihazda `eylemler` alani hic yoktur.
        #expect(liste[1].eylemler.isEmpty)

        let istek = try #require(SahteEvProtokolu.istekler.first)
        #expect(SahteEvProtokolu.istekler.count == 1)
        #expect(istek.yontem == "GET")
        #expect(istek.url.absoluteString == "http://192.168.1.50:8757/cihazlar")
        #expect(istek.govde == nil)
        #expect(istek.zamanAsimi == 3)
    }

    // MARK: - rutinler

    private static let rutinlerGovdesi = """
    {"iyi_geceler": {"baslik": "İyi geceler", "tetik": ["iyi geceler"],
                     "adimlar": [{"cihaz": "lamba", "ad": "Lamba", "eylem": "kapat", "deger": null}]},
     "film_modu": {"baslik": "Film modu", "tetik": ["film modu", "film vakti"],
                   "adimlar": [{"cihaz": "tv", "ad": "Televizyon", "eylem": "uygulama", "deger": "plex"},
                               {"cihaz": "lamba", "ad": "Lamba", "eylem": "parlaklik", "deger": 5}],
                   "mod_baslat": true},
     "calisma": {"baslik": "Çalışma modu", "tetik": [],
                 "adimlar": [], "zaman": {"saat": "09:00"}, "sonraki": 1800000000},
     "evden_cikis": {"baslik": "Evden çıkış", "tetik": ["evden çıkıyorum"],
                     "adimlar": [{"cihaz": "lamba", "ad": "Lamba", "eylem": "kapat", "deger": null}],
                     "kosul": {"lamba": "aciksa"}}}
    """

    @Test func rutinlerCozulurVeTurkceAlfabeyleSiralanir() async throws {
        let liste = try await ev(Self.rutinlerGovdesi).rutinler()

        // Kod noktasi sirasinda "Ç" ve "İ" sona duserdi; Turkce alfabede
        // Ç, C'den hemen sonra; İ, I'dan sonra gelir.
        #expect(liste.map(\.baslik) == ["Çalışma modu", "Evden çıkış", "Film modu", "İyi geceler"])
        #expect(liste[2] == EvRutini(kimlik: "film_modu", baslik: "Film modu",
                                     tetik: ["film modu", "film vakti"]))
        let istek = try #require(SahteEvProtokolu.istekler.first)
        #expect(istek.yontem == "GET")
        #expect(istek.url.absoluteString == "http://192.168.1.50:8757/rutinler")
        #expect(istek.zamanAsimi == 3)
    }

    // MARK: - rutin calistir

    private static let rutinSonucuGovdesi = """
    {"ozet": "evden çıkış — tamam. Ev ağında değilim; Lamba atlandı",
     "adimlar": [{"cihaz": "lamba", "ad": "Lamba", "eylem": "kapat", "deger": null, "tamam": false,
                  "hata": "Ev ağında değilim; cihazlara ulaşamam", "atlandi": true},
                 {"cihaz": "kamera", "ad": "Kamera", "eylem": "ac", "deger": null, "tamam": true,
                  "hata": null}]}
    """

    @Test func rutinCalistirPostYollarVeOzetiDondurur() async throws {
        let sonuc = try await ev(Self.rutinSonucuGovdesi).rutinCalistir("evden_cikis")

        #expect(sonuc.ozet == "evden çıkış — tamam. Ev ağında değilim; Lamba atlandı")
        #expect(sonuc.adimlar.map(\.tamam) == [false, true])
        #expect(sonuc.adimlar[0].ad == "Lamba")
        #expect(sonuc.adimlar[0].hata == "Ev ağında değilim; cihazlara ulaşamam")
        #expect(sonuc.adimlar[1].hata == nil)

        let istek = try #require(SahteEvProtokolu.istekler.first)
        #expect(istek.yontem == "POST")
        #expect(istek.url.absoluteString == "http://192.168.1.50:8757/rutin/evden_cikis")
        #expect(istek.govde == nil)
        // Sunucu cihazlara sirayla yazar: okuma zaman asimindan uzun.
        #expect(istek.zamanAsimi == 15)
    }

    /// Rutin kimligi sunucuda genelde ASCII'dir ("evden_cikis") ama dosya elle
    /// de duzenlenir. Kimlikteki Turkce harf, bosluk ve yol / sorgu ayraclari
    /// ("/", "?", "#", "%", "+") tek bir yol parcasi olarak, yuzde-kodlanmis
    /// gitmeli; sunucu parcayi `unquote` ile geri cozer.
    @Test func rutinKimligiYuzdeKodlanir() async throws {
        let kimlik = "çay saati/özel?şu#bu%20+ığ"
        _ = try await ev(#"{"ozet": "tamam", "adimlar": []}"#).rutinCalistir(kimlik)

        let istek = try #require(SahteEvProtokolu.istekler.first)
        // `url.path` cozulmus hali verir; kodlamayi ham adresten okuyoruz.
        let ham = istek.url.absoluteString
        #expect(ham == "http://192.168.1.50:8757/rutin/"
                + "%C3%A7ay%20saati%2F%C3%B6zel%3F%C5%9Fu%23bu%2520%2B%C4%B1%C4%9F")
        let parca = try #require(ham.components(separatedBy: "/rutin/").last)
        for ayrac in ["/", "?", "#", " ", "+"] {
            #expect(!parca.contains(ayrac), "'\(ayrac)' kodlanmadan gitti: \(parca)")
        }
        // Kayipsiz: yuzde-cozme sonrasi kimligin kendisi (sunucunun gorecegi).
        #expect(parca.removingPercentEncoding == kimlik)
        #expect(istek.url.query == nil)
        #expect(istek.url.fragment == nil)
    }

    @Test func rutinSonucundaAdimlarBozuksaOzetYineDoner() async throws {
        let sonuc = try await ev(#"{"ozet": "film modu — tamam", "adimlar": "bozuk"}"#).rutinCalistir("film_modu")
        #expect(sonuc.ozet == "film modu — tamam")
        #expect(sonuc.adimlar.isEmpty)
    }

    @Test func bilinmeyenRutin404SunucununMetniniTasir() async throws {
        let ev = ev(kod: 404, #"{"hata": "bilinmeyen rutin: çay_saati"}"#)
        await #expect(throws: EvHatasi.sunucuHatasi(kod: 404, mesaj: "bilinmeyen rutin: çay_saati")) {
            _ = try await ev.rutinCalistir("çay_saati")
        }
    }

    // MARK: - soz

    @Test func sozJsonGovdeyleGiderVeCevabiDondurur() async throws {
        let metin = "Işıkları \"kıs\", lütfen.\nÇok şık & güzel: %20 + ğüşiöç İI 🎬 \\ /"
        let cevap = try await ev(#"{"eslesti": true, "cevap": "tamam"}"#).soz(metin)

        #expect(cevap == SozCevabi(eslesti: true, cevap: "tamam"))
        let istek = try #require(SahteEvProtokolu.istekler.first)
        #expect(istek.yontem == "POST")
        #expect(istek.url.absoluteString == "http://192.168.1.50:8757/soz")
        #expect(istek.basliklar["Content-Type"] == "application/json")
        #expect(istek.zamanAsimi == 15)
        // Govde gecerli JSON ve metin bayt bayt ayni: Turkce harfler, tirnak,
        // satir sonu, ters bolu kayipsiz.
        let govde = try #require(istek.govde)
        let cozulen = try JSONDecoder().decode([String: String].self, from: govde)
        #expect(cozulen == ["metin": metin])
        // Tarayici degiliz: Origin yollanmaz (sunucu Origin'siz POST'u kabul eder).
        #expect(istek.basliklar["Origin"] == nil)
    }

    @Test func eslesmeyenSozHataDegildir() async throws {
        let cevap = try await ev(#"{"eslesti": false, "cevap": "Bunu anlayamadım."}"#).soz("bugün hava nasıl")
        #expect(cevap.eslesti == false)
        #expect(cevap.cevap == "Bunu anlayamadım.")
    }

    @Test func bosMetin400SunucununMetniniTasir() async throws {
        let ev = ev(kod: 400, #"{"hata": "metin boş"}"#)
        await #expect(throws: EvHatasi.sunucuHatasi(kod: 400, mesaj: "metin boş")) {
            _ = try await ev.soz("  ")
        }
    }

    // MARK: - erisim

    @Test func erisimDuzeyiUcBicimdeCozulur() async throws {
        let izinli = try await ev(#"{"duzey": "izinli", "ad": "Deniz telefon"}"#).erisim()
        #expect(izinli == EvErisimi(duzey: .izinli, ad: "Deniz telefon", kilit: nil))
        #expect(SahteEvProtokolu.istekler.first?.url.absoluteString == "http://192.168.1.50:8757/erisim")
        #expect(SahteEvProtokolu.istekler.first?.yontem == "GET")

        let misafir = try await ev(#"{"duzey": "misafir"}"#).erisim()
        #expect(misafir == EvErisimi(duzey: .misafir, ad: nil, kilit: nil))

        let yonetici = try await ev(#"{"duzey": "yonetici", "ad": null, "kilit": true}"#).erisim()
        #expect(yonetici == EvErisimi(duzey: .yonetici, ad: nil, kilit: true))
    }

    @Test func bilinmeyenDuzeyBozukCevaptir() async throws {
        let ev = ev(#"{"duzey": "kral"}"#)
        await #expect(throws: EvHatasi.bozukCevap) { _ = try await ev.erisim() }
    }

    // MARK: - hatalar

    @Test func baglantiHatasiUlasilamadiOlur() async throws {
        for kod in [URLError.Code.cannotConnectToHost, .timedOut, .notConnectedToInternet,
                    .networkConnectionLost, .cannotFindHost] {
            SahteEvProtokolu.kur { _, _ in .failure(URLError(kod)) }
            let ev = Ev(taban: Self.taban, oturum: SahteEvProtokolu.oturum())
            await #expect(throws: EvHatasi.ulasilamadi) { _ = try await ev.cihazlar() }
            await #expect(throws: EvHatasi.ulasilamadi) { _ = try await ev.rutinCalistir("film_modu") }
            await #expect(throws: EvHatasi.ulasilamadi) { _ = try await ev.soz("film modu") }
        }
    }

    /// 403'un uc kaynagi da (ev disi, kilit, Host kapisi) ayni hata turudur
    /// ve sunucunun metni kullaniciya gosterilmek uzere tasinir.
    @Test func yasak403SunucununMetniniTasir() async throws {
        let govdeler: [(String, String)] = [
            (#"{"hata": "Ev ağında değilim; erişim kapalı"}"#, "Ev ağında değilim; erişim kapalı"),
            (#"{"hata": "bu cihazın panele erişim izni yok", "duzey": "misafir"}"#,
             "bu cihazın panele erişim izni yok"),
            (#"{"hata": "bu adla erisim kapali; IP adresiyle gir"}"#, "bu adla erisim kapali; IP adresiyle gir"),
            ("<html>403</html>", ""),
        ]
        for (govde, beklenen) in govdeler {
            let ev = ev(kod: 403, govde)
            await #expect(throws: EvHatasi.erisimYok(beklenen)) { _ = try await ev.cihazlar() }
            await #expect(throws: EvHatasi.erisimYok(beklenen)) { _ = try await ev.rutinler() }
            await #expect(throws: EvHatasi.erisimYok(beklenen)) { _ = try await ev.rutinCalistir("film_modu") }
            await #expect(throws: EvHatasi.erisimYok(beklenen)) { _ = try await ev.soz("film modu") }
            await #expect(throws: EvHatasi.erisimYok(beklenen)) { _ = try await ev.erisim() }
        }
    }

    @Test func digerKodlarSunucuHatasidir() async throws {
        let ev500 = ev(kod: 500, #"{"hata": "sunucu hatasi"}"#)
        await #expect(throws: EvHatasi.sunucuHatasi(kod: 500, mesaj: "sunucu hatasi")) {
            _ = try await ev500.cihazlar()
        }
        let ev502 = ev(kod: 502, "kotu gecit")
        await #expect(throws: EvHatasi.sunucuHatasi(kod: 502, mesaj: "")) { _ = try await ev502.rutinler() }
    }

    @Test func uzunHataMetniKirpilir() async throws {
        let uzun = String(repeating: "ş", count: 900)
        let ev = ev(kod: 403, #"{"hata": "\#(uzun)"}"#)
        await #expect(throws: EvHatasi.erisimYok(String(repeating: "ş", count: 200))) {
            _ = try await ev.erisim()
        }
    }

    @Test func ikiYuzAmaBozukGovdeBozukCevaptir() async throws {
        for govde in ["", "<html>panel</html>", "[1, 2]", #"{"hata": "x"}"#, "null"] {
            let ev = ev(govde)
            await #expect(throws: EvHatasi.bozukCevap) { _ = try await ev.cihazlar() }
            await #expect(throws: EvHatasi.bozukCevap) { _ = try await ev.rutinCalistir("film_modu") }
            await #expect(throws: EvHatasi.bozukCevap) { _ = try await ev.soz("film modu") }
            await #expect(throws: EvHatasi.bozukCevap) { _ = try await ev.erisim() }
        }
        // /rutinler: sozluk bekler; bos sozluk gecerlidir (hic rutin yok).
        let bos = try await ev("{}").rutinler()
        #expect(bos.isEmpty)
    }

    // MARK: - taban adres

    @Test func tabanSonundakiEgikCizgiVeOnEkKorunur() async throws {
        for (taban, beklenen) in [
            ("http://192.168.1.50:8757/", "http://192.168.1.50:8757/rutin/film_modu"),
            ("http://evsunucu.local:8757", "http://evsunucu.local:8757/rutin/film_modu"),
            ("http://192.168.1.50:8757/ev/", "http://192.168.1.50:8757/ev/rutin/film_modu"),
            ("http://192.168.1.50:8757/?eski=1#x", "http://192.168.1.50:8757/rutin/film_modu"),
            ("http://[fd7a::1]:8757", "http://[fd7a::1]:8757/rutin/film_modu"),
        ] {
            _ = try await ev(taban: URL(string: taban)!, #"{"ozet": "tamam", "adimlar": []}"#)
                .rutinCalistir("film_modu")
            #expect(SahteEvProtokolu.istekler.first?.url.absoluteString == beklenen)
        }
    }

    @Test func zamanAsimlariAyarlanabilir() async throws {
        SahteEvProtokolu.kur { _, _ in .success((200, Data(#"{"duzey": "misafir"}"#.utf8))) }
        let ev = Ev(taban: Self.taban, oturum: SahteEvProtokolu.oturum(),
                    okumaZamanAsimi: 1.5, eylemZamanAsimi: 7)
        _ = try await ev.erisim()
        _ = try? await ev.soz("film modu")
        #expect(SahteEvProtokolu.istekler.map(\.zamanAsimi) == [1.5, 7])
    }
}

/// Ag ve paylasilan durum gerektirmeyen parcalar: adres cozme, hata cumleleri.
@Suite
struct EvYardimciTestleri {
    @Test func gecerliAdresler() {
        #expect(EvAdresi.coz("http://192.168.1.50:8757")?.absoluteString == "http://192.168.1.50:8757")
        #expect(EvAdresi.coz("  http://192.168.1.50:8757/ \n")?.absoluteString == "http://192.168.1.50:8757/")
        #expect(EvAdresi.coz("HTTP://evsunucu.local:8757")?.host == "evsunucu.local")
        #expect(EvAdresi.coz("https://ev.local")?.scheme == "https")
        #expect(EvAdresi.coz("http://100.64.0.22:8757")?.port == 8757)
        #expect(EvAdresi.coz("http://[fd7a::1]:8757") != nil)
    }

    /// Semasiz yazim en olasi kullanici hatasidir; `URL(string:)` onu kabul
    /// edip "192.168.1.50" semali anlamsiz bir adres uretir — burada reddedilir.
    @Test func gecersizAdresler() {
        for yazi in ["", "   ", "192.168.1.50:8757", "192.168.1.50", "evsunucu.local:8757",
                     "ftp://192.168.1.50", "http://", "http:///rutinler", "file:///etc/hosts",
                     "ev sunucusu", "http://ev sunucusu:8757"] {
            #expect(EvAdresi.coz(yazi) == nil, "kabul edildi: '\(yazi)'")
        }
    }

    @Test func rutinAdiylaArama() {
        let film = EvRutini(kimlik: "film_modu", baslik: "Film modu", tetik: ["film vakti", "sinema zamanı"])
        let gece = EvRutini(kimlik: "iyi_geceler", baslik: "İyi geceler", tetik: ["iyi geceler"])
        let isik = EvRutini(kimlik: "isiklar", baslik: "IŞIKLAR", tetik: [])

        // Dikte bicimi: buyuk harf, nokta, ek almis kelime.
        for aranan in ["film modu", "Film modu.", "FİLM MODU", "film modunu", "Film vakti!", "sinema", "film"] {
            #expect(film.uyar(aranan), "uymadi: '\(aranan)'")
        }
        #expect(!film.uyar("iyi geceler"))
        #expect(!film.uyar(""))
        #expect(!film.uyar(" .,! "))
        // Turkce buyuk / kucuk harf: İ-i ve I-ı ayri ciftlerdir.
        #expect(gece.uyar("iyi geceler"))
        #expect(gece.uyar("İYİ GECELER"))
        #expect(isik.uyar("ışıklar"))
        #expect(!isik.uyar("isiklar"))

        #expect(film.tamUyar("Film modu."))
        #expect(film.tamUyar("sinema zamanı"))
        #expect(!film.tamUyar("film"))
        #expect(!film.tamUyar(""))
    }

    /// Gercek rutin listesinden (ev/rutinler.json): "film bitti"nin tetikleri
    /// "film modu" sozunu icerir. Tam eslesen varken yalniz o donmeli; yoksa
    /// "film modu" diyen kullaniciya "hangisi?" diye sorulurdu.
    @Test func aramadaTamEslesenVarsaYalnizODoner() {
        let film = EvRutini(kimlik: "film_modu", baslik: "Film modu",
                            tetik: ["film modu", "film modunu aç", "film izleyelim", "sinema modu"])
        let bitti = EvRutini(kimlik: "film_bitti", baslik: "Film bitti",
                             tetik: ["film bitti", "film modu bitti", "film modunu kapat", "film modundan çık"])
        let gece = EvRutini(kimlik: "iyi_geceler", baslik: "İyi geceler", tetik: ["iyi geceler", "good night"])
        let hepsi = [bitti, film, gece]

        #expect(EvRutini.ara("Film modu.", icinde: hepsi) == [film])
        #expect(EvRutini.ara("film modunu kapat", icinde: hepsi) == [bitti])
        #expect(EvRutini.ara("İYİ GECELER", icinde: hepsi) == [gece])
        // Tam eslesen yoksa uyanlarin hepsi, listenin sirasiyla.
        #expect(EvRutini.ara("film", icinde: hepsi) == [bitti, film])
        #expect(EvRutini.ara("kahve", icinde: hepsi).isEmpty)
        #expect(EvRutini.ara("", icinde: hepsi).isEmpty)
    }

    @Test func hataCumleleriSoylenebilir() {
        #expect(EvHatasi.ulasilamadi.cumle == "Ev sunucusuna ulaşamadım.")
        #expect(EvHatasi.adresYok.cumle == "Ev sunucusunun adresi yok. Ayarlar’dan yaz.")
        #expect(EvHatasi.erisimYok("Ev ağında değilim; erişim kapalı").cumle
                == "Ev sunucusu izin vermedi: Ev ağında değilim; erişim kapalı.")
        #expect(EvHatasi.erisimYok("").cumle == "Ev sunucusu izin vermedi.")
        #expect(EvHatasi.sunucuHatasi(kod: 404, mesaj: "bilinmeyen rutin: film_modu").cumle
                == "Ev sunucusu: bilinmeyen rutin: film_modu.")
        #expect(EvHatasi.sunucuHatasi(kod: 500, mesaj: "").cumle == "Ev sunucusu hata verdi (500).")
        #expect(EvHatasi.bozukCevap.cumle == "Ev sunucusundan anlaşılmayan bir cevap geldi.")
    }
}

/// `Ev`'in `URLSession`'a verdigi istekleri yakalayip hazir yanit donen sahte
/// protokol. Gercek aga hic cikmaz. Durum statik ve kilitli; `kur` her
/// cagrida yakalanan istekleri sifirlar.
final class SahteEvProtokolu: URLProtocol, @unchecked Sendable {
    struct Istek: Sendable {
        let yontem: String
        let url: URL
        let basliklar: [String: String]
        let govde: Data?
        let zamanAsimi: TimeInterval
    }

    typealias Yanitlayici = @Sendable (URLRequest, Data?) -> Result<(Int, Data), URLError>

    private static let kilit = NSLock()
    nonisolated(unsafe) private static var _yanitlayici: Yanitlayici?
    nonisolated(unsafe) private static var _istekler: [Istek] = []

    static func kur(_ yanitlayici: @escaping Yanitlayici) {
        kilit.withLock {
            _yanitlayici = yanitlayici
            _istekler = []
        }
    }

    static var istekler: [Istek] { kilit.withLock { _istekler } }

    static func oturum() -> URLSession {
        let yapilandirma = URLSessionConfiguration.ephemeral
        yapilandirma.protocolClasses = [SahteEvProtokolu.self]
        return URLSession(configuration: yapilandirma)
    }

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        let govde = Self.govdeyiOku(request)
        let yanitlayici = Self.kilit.withLock {
            Self._istekler.append(Istek(
                yontem: request.httpMethod ?? "",
                url: request.url!,
                basliklar: request.allHTTPHeaderFields ?? [:],
                govde: govde,
                zamanAsimi: request.timeoutInterval))
            return Self._yanitlayici
        }
        switch yanitlayici?(request, govde) ?? .failure(URLError(.badServerResponse)) {
        case .failure(let hata):
            client?.urlProtocol(self, didFailWithError: hata)
        case .success(let (kod, veri)):
            let yanit = HTTPURLResponse(url: request.url!, statusCode: kod, httpVersion: "HTTP/1.1",
                                        headerFields: ["Content-Type": "application/json; charset=utf-8"])!
            client?.urlProtocol(self, didReceive: yanit, cacheStoragePolicy: .notAllowed)
            client?.urlProtocol(self, didLoad: veri)
            client?.urlProtocolDidFinishLoading(self)
        }
    }

    override func stopLoading() {}

    /// `URLProtocol`'e gelen istekte `httpBody` bostur; govde akis olarak gelir.
    private static func govdeyiOku(_ istek: URLRequest) -> Data? {
        if let govde = istek.httpBody { return govde }
        guard let akis = istek.httpBodyStream else { return nil }
        akis.open()
        defer { akis.close() }
        var veri = Data()
        var tampon = [UInt8](repeating: 0, count: 4096)
        while akis.hasBytesAvailable {
            let okunan = akis.read(&tampon, maxLength: tampon.count)
            if okunan <= 0 { break }
            veri.append(tampon, count: okunan)
        }
        return veri
    }
}
