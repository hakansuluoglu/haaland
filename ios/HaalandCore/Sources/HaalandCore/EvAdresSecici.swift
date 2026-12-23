import Foundation

/// Kullanicinin Ayarlar'a yazdigi iki ev sunucusu adresi (ev/sunucu.py,
/// varsayilan kapi 8757):
///   1. ev agi (LAN), orn. `http://192.168.1.50:8757` — evdeyken
///   2. uzak (Tailscale), orn. `http://100.64.0.2:8757` — disarida, istege bagli
///
/// Ikisi de bos olabilir (ilk acilis): o zaman `bos` dogrudur ve uygulama
/// adres sorar. Bos ya da gecersiz yazi (bkz. `EvAdresi.coz`) yok sayilir.
public struct EvAdresleri: Equatable, Sendable {
    /// Bir adresin hangi yol oldugu (ekrandaki "Ev ağı" / "Tailscale").
    public enum Yol: Equatable, Sendable {
        case evAgi
        case uzak
    }

    public let evAgi: URL?
    public let uzak: URL?

    public init(evAgi: URL? = nil, uzak: URL? = nil) {
        self.evAgi = evAgi
        self.uzak = uzak
    }

    /// Ayarlardaki ham yazilardan.
    public init(evAgi: String, uzak: String) {
        self.init(evAgi: EvAdresi.coz(evAgi), uzak: EvAdresi.coz(uzak))
    }

    /// Denenecek adresler, oncelik sirasiyla: once ev agi, sonra uzak.
    /// Ayni adres iki alana yazildiysa bir kez.
    public var adaylar: [URL] {
        var sonuc: [URL] = []
        for adres in [evAgi, uzak].compactMap({ $0 }) where !sonuc.contains(adres) {
            sonuc.append(adres)
        }
        return sonuc
    }

    /// Hic gecerli adres yok.
    public var bos: Bool { adaylar.isEmpty }

    /// `adres` hangi alandan; ikisi de degilse nil (orn. adresler az once degisti).
    public func yol(_ adres: URL) -> Yol? {
        if adres == evAgi { return .evAgi }
        if adres == uzak { return .uzak }
        return nil
    }
}

/// Ev sunucusuna hangi adresten gidilecegini secer.
///
/// Adaylar (`EvAdresleri.adaylar`: ev agi, sonra uzak) sirayla denenir:
/// sonuncu disindaki her aday kisa bir `GET /erisim` yoklamasiyla
/// (varsayilan 1,5 sn) sinanir; herhangi bir HTTP yaniti (403 dahil —
/// sunucu cevap verdi) "ulasildi" sayilir. Hicbiri cevap vermezse son aday
/// yoklamasiz secilir; asil istek sonucu soyler. Tek aday varsa yoklama yok.
/// Yalniz evde kullanan biri icin LAN hep ilk sirada.
///
/// Secilen adres oturum boyunca hatirlanir; bir istek `ulasilamadi` ile
/// duserse unutulur ve adaylar yeniden yoklanir. Yeni yoklama BASKA bir
/// adres bulursa istek orada bir kez tekrarlanir (onceki yol olu demektir);
/// ayni adres cikarsa tekrar yok, hata oldugu gibi doner.
///
/// Aday yoksa (adres yazilmamis) hicbir istek yollanmaz: `dene` ve
/// `tekSeferDene` `EvHatasi.adresYok` atar, `adres` ve `dogrula` nil doner.
/// Kullanici Ayarlar'da adresleri degistirince `adaylariDegistir`.
public actor EvAdresSecici {
    /// Denenecek adresler, oncelik sirasiyla. Bos olabilir.
    public private(set) var adaylar: [URL]
    private let oturum: URLSession
    private let yoklamaZamanAsimi: TimeInterval
    /// `dogrula`da son adayin yoklama suresi: Tailscale'in ilk paketi
    /// (DERP aktarmasi) ev agindan yavas gelebilir.
    private let sonYoklamaZamanAsimi: TimeInterval
    private var secili: URL?

    /// - Parameter adaylar: denenecek adresler, oncelik sirasiyla (tekrarlar atilir).
    public init(adaylar: [URL],
                oturum: URLSession = .shared,
                yoklamaZamanAsimi: TimeInterval = 1.5,
                sonYoklamaZamanAsimi: TimeInterval = 4) {
        self.adaylar = Self.tekil(adaylar)
        self.oturum = oturum
        self.yoklamaZamanAsimi = yoklamaZamanAsimi
        self.sonYoklamaZamanAsimi = max(yoklamaZamanAsimi, sonYoklamaZamanAsimi)
    }

    public init(adresler: EvAdresleri, oturum: URLSession = .shared) {
        self.init(adaylar: adresler.adaylar, oturum: oturum)
    }

    /// Adres yazilmis mi (en az bir aday).
    public var ayarli: Bool { !adaylar.isEmpty }

    /// Ayarlardaki adresler degisti: yeni adaylar, hatirlanan secim unutulur.
    public func adaylariDegistir(_ yeni: [URL]) {
        adaylar = Self.tekil(yeni)
        secili = nil
    }

    /// Kullanilacak adres: hatirlanan varsa o, yoksa yoklayarak secilen.
    /// Aday yoksa nil.
    public func adres() async -> URL? {
        if let secili { return secili }
        let bulunan = await yokla()
        secili = bulunan
        return bulunan
    }

    /// Hatirlanan adresi birakir; sonraki istek yeniden yoklar.
    public func unut() {
        secili = nil
    }

    /// Islemi secili adresteki `Ev` ile calistirir. `ulasilamadi` olursa
    /// adresi unutur, yeniden yoklar; baska bir adres bulunursa bir kez
    /// orada tekrarlar. Diger hatalar (403, 404, bozuk cevap) oldugu gibi
    /// doner — sunucuya ulasilmistir, yol degistirmek bir sey cozmez.
    public func dene<Sonuc: Sendable>(
        _ islem: @Sendable (Ev) async throws -> Sonuc
    ) async throws -> Sonuc {
        guard let ilk = await adres() else { throw EvHatasi.adresYok }
        do {
            return try await islem(ev(ilk))
        } catch EvHatasi.ulasilamadi {
            unut()
            guard let yeni = await adres(), yeni != ilk else { throw EvHatasi.ulasilamadi }
            do {
                return try await islem(ev(yeni))
            } catch EvHatasi.ulasilamadi {
                unut()
                throw EvHatasi.ulasilamadi
            }
        }
    }

    /// Tekrari tehlikeli istekler (`POST /konus`) icin `dene`.
    ///
    /// `dene`'den farki: (1) uzun istek yalniz az once cevap veren bir
    /// adrese gider — hatirlanan adres de, son aday da yoklanir; hicbiri
    /// cevap vermezse hicbir sey yollanmadan `ulasilamadi` atilir. Boylece
    /// evden cikinca hatirlanan ev agi adresine 100 sn asili kalinmaz.
    /// (2) Tekrar yalniz `islem` `EvHatasi.ulasilamadi` atarsa (istek
    /// sunucuya HIC ulasmadi, bkz. `Ev.konus`) ve yoklama baska bir adres
    /// bulursa, bir kez. Zaman asimi, yarida kopma ve her HTTP yaniti
    /// oldugu gibi doner — komut uygulanmis olabilir.
    public func tekSeferDene<Sonuc: Sendable>(
        _ islem: @Sendable (Ev) async throws -> Sonuc
    ) async throws -> Sonuc {
        guard ayarli else { throw EvHatasi.adresYok }
        guard let ilk = await hatirlananiDogrula() else { throw EvHatasi.ulasilamadi }
        do {
            return try await islem(ev(ilk))
        } catch EvHatasi.ulasilamadi {
            unut()
            guard let yeni = await dogrula(atla: ilk), yeni != ilk else {
                unut()
                throw EvHatasi.ulasilamadi
            }
            do {
                return try await islem(ev(yeni))
            } catch EvHatasi.ulasilamadi {
                unut()
                throw EvHatasi.ulasilamadi
            }
        }
    }

    /// Adaylari sirayla yoklar (sonuncusu dahil); ilk cevap vereni secer ve
    /// doner. Hicbiri cevap vermezse (ya da aday yoksa) secimi unutur, nil
    /// doner. Ekrandaki "Ev ağı / Tailscale / Bağlantı yok" gostergesi de
    /// bunu kullanir.
    @discardableResult
    public func dogrula() async -> URL? {
        await dogrula(atla: nil)
    }

    /// Hatirlanan adres hala cevap veriyorsa o (tek yoklama: disarida her
    /// konusmada once ev agini beklemek olmasin); vermiyorsa digerleri.
    private func hatirlananiDogrula() async -> URL? {
        guard let s = secili else { return await dogrula(atla: nil) }
        if await ulasiliyor(s, zamanAsimi: yoklamaSuresi(s)) { return s }
        return await dogrula(atla: s)
    }

    /// `atla`: az once cevap vermedigi bilinen aday, yeniden beklenmez.
    private func dogrula(atla: URL?) async -> URL? {
        for aday in adaylar where aday != atla {
            if await ulasiliyor(aday, zamanAsimi: yoklamaSuresi(aday)) {
                secili = aday
                return aday
            }
        }
        secili = nil
        return nil
    }

    // MARK: - ic

    private static func tekil(_ liste: [URL]) -> [URL] {
        var sonuc: [URL] = []
        for adres in liste where !sonuc.contains(adres) { sonuc.append(adres) }
        return sonuc
    }

    private func yoklamaSuresi(_ aday: URL) -> TimeInterval {
        aday == adaylar.last ? sonYoklamaZamanAsimi : yoklamaZamanAsimi
    }

    private func ev(_ taban: URL) -> Ev {
        Ev(taban: taban, oturum: oturum)
    }

    private func yokla() async -> URL? {
        let liste = adaylar
        guard let son = liste.last else { return nil }
        for aday in liste.dropLast() where await ulasiliyor(aday, zamanAsimi: yoklamaZamanAsimi) {
            return aday
        }
        return son
    }

    /// Sunucu bu adreste cevap veriyor mu (herhangi bir HTTP yaniti).
    private func ulasiliyor(_ taban: URL, zamanAsimi: TimeInterval) async -> Bool {
        var istek = URLRequest(url: taban.appendingPathComponent("erisim"))
        istek.httpMethod = "GET"
        istek.timeoutInterval = zamanAsimi
        istek.cachePolicy = .reloadIgnoringLocalCacheData
        guard let (_, cevap) = try? await oturum.data(for: istek) else { return false }
        return cevap is HTTPURLResponse
    }
}
