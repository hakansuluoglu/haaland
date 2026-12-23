import Foundation

private extension CharacterSet {
    /// RFC 3986 "unreserved": ALPHA / DIGIT / "-" / "." / "_" / "~". Yol
    /// parcasinda bunun disindaki her sey yuzde-kodlanir ("/", "?", "#", "%",
    /// bosluk, Turkce harfler dahil) — bkz. `Ev.adres`.
    static let evKorumasizKarakterler = CharacterSet(
        charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"
    )
}

public enum EvHatasi: Error, Equatable, Sendable {
    /// Sunucuya baglanilamadi: kapali, baska agdayiz, zaman asimi.
    case ulasilamadi
    /// Sunucu adresi hic yazilmamis (ilk acilis): hicbir istek yollanmadi,
    /// adres Ayarlar'dan girilmeli (bkz. `EvAdresSecici`).
    case adresYok
    /// 403 — sunucu bu cihaza cevap vermiyor: bilgisayar ev aginda degil,
    /// kilit kipi, ya da adres IP yerine alan adiyla yazilmis. Icindeki
    /// metin sunucunun `hata` alanidir.
    case erisimYok(String)
    /// 200 ve 403 disindaki her yanit (404 bilinmeyen rutin, 400, 5xx) +
    /// sunucunun `hata` metni (yoksa bos).
    case sunucuHatasi(kod: Int, mesaj: String)
    /// Yanit geldi ama beklenen bicimde degil.
    case bozukCevap
}

public extension EvHatasi {
    /// Kullaniciya soylenebilir / gosterilebilir tek cumle.
    var cumle: String {
        switch self {
        case .ulasilamadi:
            return "Ev sunucusuna ulaşamadım."
        case .adresYok:
            return "Ev sunucusunun adresi yok. Ayarlar’dan yaz."
        case .erisimYok(let mesaj):
            return mesaj.isEmpty ? "Ev sunucusu izin vermedi." : "Ev sunucusu izin vermedi: \(mesaj)."
        case .sunucuHatasi(let kod, let mesaj):
            return mesaj.isEmpty ? "Ev sunucusu hata verdi (\(kod))." : "Ev sunucusu: \(mesaj)."
        case .bozukCevap:
            return "Ev sunucusundan anlaşılmayan bir cevap geldi."
        }
    }
}

/// Kullanicinin yazdigi ev sunucusu adresi -> taban URL.
public enum EvAdresi {
    /// `http://192.168.1.50:8757` gibi: sema http ya da https, host dolu
    /// olmali. Semasiz yazim (`192.168.1.50:8757`) GECMEZ — `URL` onu
    /// "192.168.1.50" semali, hostsuz bir adres diye cozer ve her istek
    /// anlamsiz bir hatayla duserdi. Bos / gecersiz yazi `nil`.
    public static func coz(_ yazi: String) -> URL? {
        let temiz = yazi.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !temiz.isEmpty,
              // (gecersiz karakter — orn. bosluk — sessizce kodlanip kabul edilmesin)
              let bilesenler = URLComponents(string: temiz, encodingInvalidCharacters: false),
              let sema = bilesenler.scheme?.lowercased(), sema == "http" || sema == "https",
              let host = bilesenler.host, !host.isEmpty,
              let url = bilesenler.url
        else { return nil }
        return url
    }

    /// Uygulamanin icine gomulen panelin adresi: sunucu kokunde
    /// `/?gomulu=1` (ev/README.md "Uygulama içinde"). Tabanin yolu varsa
    /// korunur (`http://h:1/ev` -> `http://h:1/ev/?gomulu=1`).
    public static func gomuluPanel(_ taban: URL) -> URL {
        guard var b = URLComponents(url: taban, resolvingAgainstBaseURL: false) else { return taban }
        if !b.path.hasSuffix("/") { b.path += "/" }
        b.queryItems = [URLQueryItem(name: "gomulu", value: "1")]
        b.fragment = nil
        return b.url ?? taban
    }

    /// `adres` panelle ayni kaynakta mi (sema + host + kapi). Gomulu
    /// gorunum yalniz bunlari kendi icinde acar; digerleri tarayiciya gider.
    public static func ayniKaynak(_ adres: URL, _ taban: URL) -> Bool {
        func kapi(_ u: URL) -> Int? { u.port ?? (u.scheme?.lowercased() == "https" ? 443 : 80) }
        return adres.scheme?.lowercased() == taban.scheme?.lowercased()
            && adres.host?.lowercased() == taban.host?.lowercased()
            && kapi(adres) == kapi(taban)
    }
}

/// Evdeki bir cihaz (`GET /cihazlar`). Sunucu cizim bilgisi de yollar;
/// burada yalniz listelemek icin gerekenler cozulur.
public struct EvCihazi: Identifiable, Equatable, Sendable {
    public let kimlik: String
    public let ad: String
    public let oda: String
    public let tur: String
    /// Yalniz gorebilene gelir (izinli / yonetici): kamera gibi ozel cihaz.
    public let ozel: Bool
    /// Cihazin eylem adlari ("ac", "kapat", "parlaklik"...).
    public let eylemler: [String]
    public var id: String { kimlik }

    public init(kimlik: String, ad: String, oda: String, tur: String, ozel: Bool = false, eylemler: [String] = []) {
        self.kimlik = kimlik
        self.ad = ad
        self.oda = oda
        self.tur = tur
        self.ozel = ozel
        self.eylemler = eylemler
    }
}

/// Bir rutin (`GET /rutinler`): "film modu", "iyi geceler"...
public struct EvRutini: Identifiable, Equatable, Sendable {
    /// Sunucudaki anahtar; `POST /rutin/<kimlik>` bununla cagrilir.
    public let kimlik: String
    public let baslik: String
    /// Rutini sesle baslatan sozler.
    public let tetik: [String]
    public var id: String { kimlik }

    public init(kimlik: String, baslik: String, tetik: [String] = []) {
        self.kimlik = kimlik
        self.baslik = baslik
        self.tetik = tetik
    }

    /// Yazilan / soylenen ad bu rutini mi kastediyor? Baslik ya da tetik
    /// sozlerinden biri aranani icerir ya da aranan onu icerir ("Film
    /// modunu." -> "Film modu"). Buyuk / kucuk harf (Turkce: I-ı, İ-i) ve
    /// noktalama farki sayilmaz. Bos arama hicbir rutine uymaz.
    public func uyar(_ aranan: String) -> Bool {
        let a = Self.sade(aranan)
        guard !a.isEmpty else { return false }
        return ([baslik] + tetik).map(Self.sade).contains { ad in
            !ad.isEmpty && (ad.contains(a) || a.contains(ad))
        }
    }

    /// Aramada tam eslesen (sadelestirilmis hali ayni olan) rutin mi.
    public func tamUyar(_ aranan: String) -> Bool {
        let a = Self.sade(aranan)
        return !a.isEmpty && ([baslik] + tetik).map(Self.sade).contains(a)
    }

    /// Soylenen / yazilan ada gore arama. Tam eslesen rutin varsa YALNIZ
    /// onlar doner: "film modu" diyen, tetiginde "film modu bitti" gecen
    /// baska bir rutinle birlikte "hangisi?" sorusunu almaz. Yoksa `uyar`
    /// diyenlerin hepsi, listenin sirasiyla.
    public static func ara(_ aranan: String, icinde rutinler: [EvRutini]) -> [EvRutini] {
        let tam = rutinler.filter { $0.tamUyar(aranan) }
        return tam.isEmpty ? rutinler.filter { $0.uyar(aranan) } : tam
    }

    /// Kucuk harf (Turkce), yalniz harf / rakam, kelimeler tek boslukla.
    private static func sade(_ yazi: String) -> String {
        yazi.lowercased(with: Locale(identifier: "tr_TR"))
            .split { !($0.isLetter || $0.isNumber) }
            .joined(separator: " ")
    }
}

/// `POST /rutin/<kimlik>` sonucu.
public struct RutinSonucu: Equatable, Sendable, Decodable {
    public struct Adim: Equatable, Sendable, Decodable {
        /// Cihazin gorunen adi.
        public let ad: String?
        public let eylem: String?
        public let tamam: Bool
        public let hata: String?
    }

    /// Sesli ozet: "film modu — tamam".
    public let ozet: String
    public let adimlar: [Adim]

    enum CodingKeys: String, CodingKey { case ozet, adimlar }

    /// Yalniz `ozet` sarttir: adim listesi beklenmedik bicimde gelirse
    /// calismis bir rutin "bozuk cevap" diye raporlanmaz, liste bos kalir.
    public init(from decoder: Decoder) throws {
        let kap = try decoder.container(keyedBy: CodingKeys.self)
        ozet = try kap.decode(String.self, forKey: .ozet)
        adimlar = (try? kap.decode([Adim].self, forKey: .adimlar)) ?? []
    }
}

/// `POST /soz` cevabi.
public struct SozCevabi: Equatable, Sendable, Decodable {
    /// Soz bir cihaz komutuna ya da rutin tetigine uydu mu.
    public let eslesti: Bool
    /// Seslendirilecek cumle; eslesmese de doludur ("Bunu anlayamadım.").
    public let cevap: String
}

public enum ErisimDuzeyi: String, Equatable, Sendable, Decodable {
    /// Istek sunucunun kendi makinesinden.
    case yonetici
    /// Bu cihaz izin listesinde: her seyi gorur.
    case izinli
    /// Izin listesinde degil: ozel cihazlar (kamera) hic gorunmez.
    case misafir
}

/// `GET /erisim`: sunucu bu cihazi kim olarak goruyor.
public struct EvErisimi: Equatable, Sendable, Decodable {
    public let duzey: ErisimDuzeyi
    /// Izin listesindeki ad; misafirde alan yoktur, yoneticide null gelir.
    public let ad: String?
    /// Yalniz yoneticiye gelir.
    public let kilit: Bool?
}

/// Ev sunucusu (ev/sunucu.py, port 8757) istemcisi. Karar vermez, yalnizca
/// konusur. Kim neyi gorur sunucu belirler (cihazin MAC'ine gore duzey);
/// istemci hicbir sir tasimaz.
///
/// Zaman asimlari yerel ag icindir: okumalar kisa; rutin ve soz daha uzun,
/// cunku sunucu cihazlara sirayla ve bekleyerek yazar — kisa tutulursa rutin
/// calistigi halde "ulasilamadi" denirdi.
public actor Ev {
    let taban: URL
    let oturum: URLSession
    private let okumaZamanAsimi: TimeInterval
    private let eylemZamanAsimi: TimeInterval
    let cozucu = JSONDecoder()

    public init(taban: URL, oturum: URLSession = .shared,
                okumaZamanAsimi: TimeInterval = 3, eylemZamanAsimi: TimeInterval = 15) {
        self.taban = taban
        self.oturum = oturum
        self.okumaZamanAsimi = okumaZamanAsimi
        self.eylemZamanAsimi = eylemZamanAsimi
    }

    /// Bu cihazin gorebildigi cihazlar; odaya, sonra ada gore (Turkce) sirali.
    public func cihazlar() async throws -> [EvCihazi] {
        struct Kayit: Decodable {
            struct Eylem: Decodable { let ad: String }
            let ad: String
            let oda: String
            let tur: String
            let ozel: Bool?
            let eylemler: [Eylem]?
        }
        let ham = try await iste("GET", ["cihazlar"], zamanAsimi: okumaZamanAsimi)
        let sozluk: [String: Kayit] = try coz(ham)
        return sozluk
            .map { kimlik, k in
                EvCihazi(kimlik: kimlik, ad: k.ad, oda: k.oda, tur: k.tur,
                         ozel: k.ozel ?? false, eylemler: (k.eylemler ?? []).map(\.ad))
            }
            .sorted { Self.once(($0.oda, $0.ad, $0.kimlik), ($1.oda, $1.ad, $1.kimlik)) }
    }

    /// Bu cihazin gorebildigi rutinler; basliga gore (Turkce) sirali.
    public func rutinler() async throws -> [EvRutini] {
        struct Kayit: Decodable {
            let baslik: String
            let tetik: [String]?
        }
        let ham = try await iste("GET", ["rutinler"], zamanAsimi: okumaZamanAsimi)
        let sozluk: [String: Kayit] = try coz(ham)
        return sozluk
            .map { kimlik, k in EvRutini(kimlik: kimlik, baslik: k.baslik, tetik: k.tetik ?? []) }
            .sorted { Self.once(($0.baslik, $0.kimlik, ""), ($1.baslik, $1.kimlik, "")) }
    }

    /// Rutini calistirir. Bilinmeyen (ya da bu cihazin goremedigi) rutin:
    /// `EvHatasi.sunucuHatasi(kod: 404, …)`.
    public func rutinCalistir(_ kimlik: String) async throws -> RutinSonucu {
        try coz(try await iste("POST", ["rutin", kimlik], zamanAsimi: eylemZamanAsimi))
    }

    /// Soyleneni sunucuya yollar (`POST /soz`). Sunucu eslestirir ve
    /// calistirir; eslesmezse hata degil, `eslesti == false` doner.
    public func soz(_ metin: String) async throws -> SozCevabi {
        guard let govde = try? JSONEncoder().encode(["metin": metin]) else {
            throw EvHatasi.bozukCevap
        }
        return try coz(try await iste("POST", ["soz"], govde: govde, zamanAsimi: eylemZamanAsimi))
    }

    /// Sunucu bu cihazi kim olarak goruyor.
    public func erisim() async throws -> EvErisimi {
        try coz(try await iste("GET", ["erisim"], zamanAsimi: okumaZamanAsimi))
    }

    // MARK: - kahve makinesi (modeller: Kahve.swift)

    /// `GET /durum/<kimlik>`: makinenin hali, favoriler, sayaclar. Ev aginda
    /// degilken sunucu 503 + Turkce cumle doner (`sunucuHatasi`).
    public func kahveDurum(kimlik: String = "kahve") async throws -> KahveDurumu {
        try coz(try await iste("GET", ["durum", kimlik], zamanAsimi: okumaZamanAsimi))
    }

    /// `GET /menu/<kimlik>`: icecekler ve secenekleri.
    public func kahveMenu(kimlik: String = "kahve") async throws -> KahveMenusu {
        try coz(try await iste("GET", ["menu", kimlik], zamanAsimi: okumaZamanAsimi))
    }

    /// `POST /eylem/<kimlik>/<ad>`, govde `{"deger": …}` (deger yoksa `{}`).
    /// Ret (403 ev agi disi, 4xx/5xx makine hatasi) sunucunun metniyle
    /// `EvHatasi` olur. Tekrar DENENMEZ: icecek iki kez baslamasin.
    public func eylem(kimlik: String, ad: String, deger: EvEylemDegeri? = nil) async throws {
        struct Govde: Encodable { let deger: EvEylemDegeri? }
        let kodlayici = JSONEncoder()
        kodlayici.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        guard let govde = deger == nil ? Data("{}".utf8) : try? kodlayici.encode(Govde(deger: deger)) else {
            throw EvHatasi.bozukCevap
        }
        _ = try await iste("POST", ["eylem", kimlik, ad], govde: govde, zamanAsimi: eylemZamanAsimi)
    }

    // MARK: - ic

    private static let turkce = Locale(identifier: "tr_TR")

    /// Uc anahtarli siralama: Turkce alfabe (ç, ğ, ı, İ, ö, ş, ü yerinde),
    /// buyuk / kucuk harf ayirmadan; esitlikte bir sonraki anahtar.
    private static func once(_ a: (String, String, String), _ b: (String, String, String)) -> Bool {
        for (sol, sag) in [(a.0, b.0), (a.1, b.1), (a.2, b.2)] {
            let sonuc = sol.compare(sag, options: [.caseInsensitive], range: nil, locale: turkce)
            if sonuc != .orderedSame { return sonuc == .orderedAscending }
        }
        return false
    }

    /// Taban + yol parcalari. Her parca tek tek yuzde-kodlanir: rutin
    /// kimligindeki "/", "?", "#", "%" ya da Turkce harf yolu bolemez /
    /// kesemez (sunucu parcayi `unquote` ile geri cozer).
    func adres(_ parcalar: [String]) -> URL? {
        guard var bilesenler = URLComponents(url: taban, resolvingAgainstBaseURL: true) else {
            return nil
        }
        var yol = bilesenler.percentEncodedPath
        while yol.hasSuffix("/") { yol.removeLast() }
        for parca in parcalar {
            guard let kodlu = parca.addingPercentEncoding(withAllowedCharacters: .evKorumasizKarakterler) else {
                return nil
            }
            yol += "/" + kodlu
        }
        bilesenler.percentEncodedPath = yol
        bilesenler.percentEncodedQuery = nil
        bilesenler.fragment = nil
        return bilesenler.url
    }

    private func iste(_ yontem: String, _ parcalar: [String], govde: Data? = nil,
                      zamanAsimi: TimeInterval) async throws -> Data {
        guard let url = adres(parcalar) else { throw EvHatasi.ulasilamadi }
        var istek = URLRequest(url: url)
        istek.httpMethod = yontem
        istek.timeoutInterval = zamanAsimi
        istek.cachePolicy = .reloadIgnoringLocalCacheData
        if let govde {
            istek.httpBody = govde
            istek.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }

        let ham: Data
        let cevap: URLResponse
        do {
            (ham, cevap) = try await oturum.data(for: istek)
        } catch {
            throw EvHatasi.ulasilamadi
        }
        guard let http = cevap as? HTTPURLResponse else { throw EvHatasi.bozukCevap }
        switch http.statusCode {
        case 200:
            return ham
        case 403:
            throw EvHatasi.erisimYok(hataMetni(ham))
        default:
            throw EvHatasi.sunucuHatasi(kod: http.statusCode, mesaj: hataMetni(ham))
        }
    }

    /// Hata yanitindaki `{"hata": "…"}` metni; yoksa bos. Uzun metin kirpilir
    /// (seslendirilecek / diyalogda gosterilecek).
    func hataMetni(_ ham: Data) -> String {
        struct Hata: Decodable { let hata: String }
        guard let h = try? cozucu.decode(Hata.self, from: ham) else { return "" }
        return String(h.hata.prefix(200))
    }

    private func coz<T: Decodable>(_ ham: Data) throws -> T {
        guard let deger = try? cozucu.decode(T.self, from: ham) else {
            throw EvHatasi.bozukCevap
        }
        return deger
    }
}
