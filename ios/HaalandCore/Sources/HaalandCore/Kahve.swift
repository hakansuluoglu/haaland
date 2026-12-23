import Foundation

// Kahve makinesi (ev sunucusundaki `kahve` cihazi) modelleri. Butun kurallar
// sunucudadir: hangi halde ne yazilacagi (`hal_metni`), baslatmanin neden
// engellendigi (`baslatma_engeli`), menudeki secenekler ve sinirlar sunucudan
// gelir. Uygulama yalniz cizer. Cozum hosgorulu: bilinmeyen alan yok sayilir,
// eksik ya da bicimi beklenmedik alan bos kalir — tek bozuk alan butun
// durumu dusurmez.

/// Makinenin hali (`hal`). Ekranin hangi kalibi cizecegini bu belirler.
public enum KahveHali: String, Sendable, Equatable, CaseIterable {
    case uyku
    case isiniyor
    case hazir
    case hazirlaniyor
    case elle
    case uzaktanKapali = "uzaktan_kapali"
    case uyari
    case baglantiYok = "baglanti_yok"
    /// Sunucu bu surumun bilmedigi bir hal yolladi: notr (baglanti_yok gibi)
    /// cizilir, `hal_metni` oldugu gibi gosterilir.
    case bilinmiyor

    init(ham: String?) {
        self = ham.flatMap(KahveHali.init(rawValue:)) ?? .bilinmiyor
    }
}

/// Bir icecegin ayarlari — `icecek` isteginin anahtarlariyla ayni.
public struct KahveAyarlari: Equatable, Sendable, Codable {
    /// Menudeki `sertlik` degerlerinden biri ("Strong" gibi).
    public var sertlik: String?
    public var ml: Int?
    /// 1 ya da 2.
    public var fincan: Int?
    public var sutOrani: Int?

    public init(sertlik: String? = nil, ml: Int? = nil, fincan: Int? = nil, sutOrani: Int? = nil) {
        self.sertlik = sertlik
        self.ml = ml
        self.fincan = fincan
        self.sutOrani = sutOrani
    }

    enum CodingKeys: String, CodingKey {
        case sertlik, ml, fincan
        case sutOrani = "sut_orani"
    }

    public init(from decoder: Decoder) throws {
        let k = try decoder.container(keyedBy: CodingKeys.self)
        sertlik = k.metin(.sertlik)
        ml = k.tamsayi(.ml)
        fincan = k.tamsayi(.fincan)
        sutOrani = k.tamsayi(.sutOrani)
    }
}

/// Makinede kayitli bir favori (1-15).
public struct KahveFavorisi: Identifiable, Equatable, Sendable, Decodable {
    public let no: Int
    public let ad: String
    /// Menu anahtari (`KahveIcecegi.anahtar`); bilinmiyorsa nil.
    public let program: String?
    public let ayarlar: KahveAyarlari
    public var id: Int { no }

    public init(no: Int, ad: String, program: String?, ayarlar: KahveAyarlari = KahveAyarlari()) {
        self.no = no
        self.ad = ad
        self.program = program
        self.ayarlar = ayarlar
    }

    enum CodingKeys: String, CodingKey { case no, ad, program, ayarlar }

    public init(from decoder: Decoder) throws {
        let k = try decoder.container(keyedBy: CodingKeys.self)
        no = try k.decode(Int.self, forKey: .no)
        ad = k.metin(.ad) ?? ""
        program = k.metin(.program)
        ayarlar = (try? k.decodeIfPresent(KahveAyarlari.self, forKey: .ayarlar)) ?? KahveAyarlari()
    }
}

/// Su an hazirlanan / makinede secili icecegin gorunumu. Sunucu duz metin
/// ("Favori 1 (Sabah)") ya da nesne (`{"ad": …, "program": …}`) yollayabilir.
public struct KahveIcecekGorunumu: Equatable, Sendable, Decodable {
    public let ad: String
    public let program: String?
    public let favori: Int?
    public let ayarlar: KahveAyarlari

    public init(ad: String, program: String? = nil, favori: Int? = nil, ayarlar: KahveAyarlari = KahveAyarlari()) {
        self.ad = ad
        self.program = program
        self.favori = favori
        self.ayarlar = ayarlar
    }

    enum CodingKeys: String, CodingKey { case ad, program, favori, ayarlar }

    public init(from decoder: Decoder) throws {
        if let tek = try? decoder.singleValueContainer(), let metin = try? tek.decode(String.self) {
            self.init(ad: metin)
            return
        }
        let k = try decoder.container(keyedBy: CodingKeys.self)
        self.init(ad: k.metin(.ad) ?? "", program: k.metin(.program), favori: k.tamsayi(.favori),
                  ayarlar: (try? k.decodeIfPresent(KahveAyarlari.self, forKey: .ayarlar)) ?? KahveAyarlari())
    }
}

/// `GET /durum/kahve`. Sunucu cevabi `{"tamam": true, "durum": {…}}` zarfinda
/// yollar (ev/sunucu.py `_durum_oku`); zarf yoksa alanlar ust duzeyden okunur.
public struct KahveDurumu: Equatable, Sendable, Decodable {
    public var hal: KahveHali
    /// Kutucugun alt satiri ("Uykuda", "Isınıyor · ~20 sn").
    public var halMetni: String
    /// Baslatma neden olmuyor (Turkce); nil = baslatilabilir.
    public var baslatmaEngeli: String?
    public var acik: Bool
    public var hazir: Bool
    public var guc: String?
    public var calisma: String?
    public var asama: String?
    /// 0-100, yalniz hazirlanirken.
    public var ilerleme: Int?
    public var icecek: KahveIcecekGorunumu?
    public var secili: KahveIcecekGorunumu?
    public var uzaktanBaslatma: Bool?
    public var elleKullaniliyor: Bool?
    public var uyarilar: [String]
    /// Omur boyu sayaclar ("kahve": 1200); deger bilinmiyorsa nil.
    public var sayaclar: [String: Int?]
    /// Bakima kalan fincan ("temizlik": 150).
    public var bakimaKalan: [String: Int?]
    public var favoriler: [KahveFavorisi]
    public var baglanti: String?
    public var guncel: Bool?
    public var tazelikSn: Int?

    public init(hal: KahveHali, halMetni: String = "", baslatmaEngeli: String? = nil,
                acik: Bool = false, hazir: Bool = false, guc: String? = nil, calisma: String? = nil,
                asama: String? = nil, ilerleme: Int? = nil, icecek: KahveIcecekGorunumu? = nil,
                secili: KahveIcecekGorunumu? = nil, uzaktanBaslatma: Bool? = nil,
                elleKullaniliyor: Bool? = nil, uyarilar: [String] = [], sayaclar: [String: Int?] = [:],
                bakimaKalan: [String: Int?] = [:], favoriler: [KahveFavorisi] = [],
                baglanti: String? = nil, guncel: Bool? = nil, tazelikSn: Int? = nil) {
        self.hal = hal
        self.halMetni = halMetni
        self.baslatmaEngeli = baslatmaEngeli
        self.acik = acik
        self.hazir = hazir
        self.guc = guc
        self.calisma = calisma
        self.asama = asama
        self.ilerleme = ilerleme
        self.icecek = icecek
        self.secili = secili
        self.uzaktanBaslatma = uzaktanBaslatma
        self.elleKullaniliyor = elleKullaniliyor
        self.uyarilar = uyarilar
        self.sayaclar = sayaclar
        self.bakimaKalan = bakimaKalan
        self.favoriler = favoriler
        self.baglanti = baglanti
        self.guncel = guncel
        self.tazelikSn = tazelikSn
    }

    enum CodingKeys: String, CodingKey {
        case durum, hal, acik, hazir, guc, calisma, asama, ilerleme, icecek, secili
        case uyarilar, sayaclar, favoriler, baglanti, guncel
        case halMetni = "hal_metni"
        case baslatmaEngeli = "baslatma_engeli"
        case uzaktanBaslatma = "uzaktan_baslatma"
        case elleKullaniliyor = "elle_kullaniliyor"
        case bakimaKalan = "bakima_kalan"
        case tazelikSn = "tazelik_sn"
    }

    public init(from decoder: Decoder) throws {
        // Her alan once zarfin icinden (`durum`), yoksa ust duzeyden: sunucu
        // `hal` / `hal_metni` / `baslatma_engeli`yi zarfin yanina da koyabilir.
        let dis = try decoder.container(keyedBy: CodingKeys.self)
        let kaplar = [try? dis.nestedContainer(keyedBy: CodingKeys.self, forKey: .durum), dis].compactMap { $0 }
        func ilk<T>(_ oku: (KeyedDecodingContainer<CodingKeys>) -> T?) -> T? {
            for k in kaplar { if let deger = oku(k) { return deger } }
            return nil
        }
        func nesne<T: Decodable>(_ tur: T.Type, _ anahtar: CodingKeys) -> T? {
            ilk { (try? $0.decodeIfPresent(tur, forKey: anahtar)) ?? nil }
        }
        hal = KahveHali(ham: ilk { $0.metin(.hal) })
        halMetni = ilk { $0.metin(.halMetni) } ?? ""
        baslatmaEngeli = ilk { $0.metin(.baslatmaEngeli) }.flatMap { $0.isEmpty ? nil : $0 }
        acik = ilk { $0.mantik(.acik) } ?? false
        hazir = ilk { $0.mantik(.hazir) } ?? false
        guc = ilk { $0.metin(.guc) }
        calisma = ilk { $0.metin(.calisma) }
        asama = ilk { $0.metin(.asama) }
        ilerleme = ilk { $0.tamsayi(.ilerleme) }.map { min(max($0, 0), 100) }
        icecek = nesne(KahveIcecekGorunumu.self, .icecek)
        secili = nesne(KahveIcecekGorunumu.self, .secili)
        uzaktanBaslatma = ilk { $0.mantik(.uzaktanBaslatma) }
        elleKullaniliyor = ilk { $0.mantik(.elleKullaniliyor) }
        uyarilar = nesne([String?].self, .uyarilar)?.compactMap { $0 } ?? []
        sayaclar = ilk { $0.contains(.sayaclar) ? $0.sayilar(.sayaclar) : nil } ?? [:]
        bakimaKalan = ilk { $0.contains(.bakimaKalan) ? $0.sayilar(.bakimaKalan) : nil } ?? [:]
        favoriler = nesne([Hosgorulu<KahveFavorisi>].self, .favoriler)?
            .compactMap(\.deger).sorted { $0.no < $1.no } ?? []
        baglanti = ilk { $0.metin(.baglanti) }
        guncel = ilk { $0.mantik(.guncel) }
        tazelikSn = ilk { $0.tamsayi(.tazelikSn) }
    }
}

// MARK: - menu

public enum KahveGrubu: String, Sendable, Equatable, CaseIterable {
    case sade
    case sutlu
    case suSut = "su_sut"
    case dunya
    /// Bu surumun bilmedigi grup.
    case diger
}

public struct KahveSertlikSecenegi: Equatable, Sendable, Decodable, Identifiable {
    /// Istekte yollanan deger ("Strong").
    public let deger: String
    /// Ekranda ("Sert").
    public let ad: String
    public var id: String { deger }

    public init(deger: String, ad: String) {
        self.deger = deger
        self.ad = ad
    }
}

public struct KahveBoyu: Equatable, Sendable, Decodable {
    public let ad: String
    public let ml: Int

    public init(ad: String, ml: Int) {
        self.ad = ad
        self.ml = ml
    }
}

/// Sayisal bir secenegin araligi (ml, sut orani).
public struct KahveAraligi: Equatable, Sendable, Decodable {
    public let enAz: Int
    public let enCok: Int
    public let adim: Int
    public let varsayilan: Int
    /// Yalniz ml'de: hazir boylar ("Küçük" 120 ml…).
    public let hazirlar: [KahveBoyu]

    public init(enAz: Int, enCok: Int, adim: Int = 1, varsayilan: Int, hazirlar: [KahveBoyu] = []) {
        self.enAz = enAz
        self.enCok = enCok
        self.adim = max(adim, 1)
        self.varsayilan = varsayilan
        self.hazirlar = hazirlar
    }

    enum CodingKeys: String, CodingKey {
        case adim, varsayilan, hazirlar
        case enAz = "en_az"
        case enCok = "en_cok"
    }

    public init(from decoder: Decoder) throws {
        let k = try decoder.container(keyedBy: CodingKeys.self)
        guard let enAz = k.tamsayi(.enAz), let enCok = k.tamsayi(.enCok) else {
            throw DecodingError.dataCorruptedError(forKey: .enAz, in: k, debugDescription: "aralik eksik")
        }
        self.init(enAz: enAz, enCok: enCok, adim: k.tamsayi(.adim) ?? 1,
                  varsayilan: k.tamsayi(.varsayilan) ?? enAz,
                  hazirlar: ((try? k.decodeIfPresent([Hosgorulu<KahveBoyu>].self, forKey: .hazirlar)) ?? nil)?
                    .compactMap(\.deger) ?? [])
    }

    /// Degeri araliga ve adima oturtur.
    public func oturt(_ deger: Int) -> Int {
        let sinirli = min(max(deger, enAz), enCok)
        let adimli = enAz + ((sinirli - enAz + adim / 2) / adim) * adim
        return min(adimli, enCok)
    }
}

public struct KahveSecenekleri: Equatable, Sendable, Decodable {
    public let sertlik: [KahveSertlikSecenegi]?
    public let ml: KahveAraligi?
    public let sutOrani: KahveAraligi?
    public let fincan2: Bool

    public init(sertlik: [KahveSertlikSecenegi]? = nil, ml: KahveAraligi? = nil,
                sutOrani: KahveAraligi? = nil, fincan2: Bool = false) {
        self.sertlik = sertlik
        self.ml = ml
        self.sutOrani = sutOrani
        self.fincan2 = fincan2
    }

    enum CodingKeys: String, CodingKey {
        case sertlik, ml, fincan2
        case sutOrani = "sut_orani"
    }

    public init(from decoder: Decoder) throws {
        let k = try decoder.container(keyedBy: CodingKeys.self)
        let s = ((try? k.decodeIfPresent([Hosgorulu<KahveSertlikSecenegi>].self, forKey: .sertlik)) ?? nil)?
            .compactMap(\.deger)
        sertlik = (s?.isEmpty ?? true) ? nil : s
        ml = (try? k.decodeIfPresent(KahveAraligi.self, forKey: .ml)) ?? nil
        sutOrani = (try? k.decodeIfPresent(KahveAraligi.self, forKey: .sutOrani)) ?? nil
        fincan2 = k.mantik(.fincan2) ?? false
    }
}

/// `GET /menu/kahve` icindeki bir icecek.
public struct KahveIcecegi: Identifiable, Equatable, Sendable, Decodable {
    /// Istekteki `program`.
    public let anahtar: String
    public let ad: String
    public let grup: KahveGrubu
    public let secenekler: KahveSecenekleri
    public var id: String { anahtar }

    public init(anahtar: String, ad: String, grup: KahveGrubu, secenekler: KahveSecenekleri = KahveSecenekleri()) {
        self.anahtar = anahtar
        self.ad = ad
        self.grup = grup
        self.secenekler = secenekler
    }

    enum CodingKeys: String, CodingKey { case anahtar, ad, grup, secenekler }

    public init(from decoder: Decoder) throws {
        let k = try decoder.container(keyedBy: CodingKeys.self)
        anahtar = try k.decode(String.self, forKey: .anahtar)
        ad = k.metin(.ad) ?? anahtar
        grup = k.metin(.grup).flatMap(KahveGrubu.init(rawValue:)) ?? .diger
        secenekler = (try? k.decodeIfPresent(KahveSecenekleri.self, forKey: .secenekler)) ?? nil
            ?? KahveSecenekleri()
    }
}

/// `GET /menu/kahve`.
public struct KahveMenusu: Equatable, Sendable, Decodable {
    public let icecekler: [KahveIcecegi]

    public init(icecekler: [KahveIcecegi]) {
        self.icecekler = icecekler
    }

    enum CodingKeys: String, CodingKey { case icecekler }

    public init(from decoder: Decoder) throws {
        let k = try decoder.container(keyedBy: CodingKeys.self)
        icecekler = try k.decode([Hosgorulu<KahveIcecegi>].self, forKey: .icecekler).compactMap(\.deger)
    }

    public func icecek(_ anahtar: String?) -> KahveIcecegi? {
        guard let anahtar else { return nil }
        return icecekler.first { $0.anahtar == anahtar }
    }

    public func grup(_ grup: KahveGrubu) -> [KahveIcecegi] {
        icecekler.filter { $0.grup == grup }
    }
}

// MARK: - istek

/// `POST /eylem/kahve/icecek` istegi. Sunucu `deger`de yalniz sayi ya da
/// metin kabul eder; bu yuzden istek JSON METNI olarak yollanir.
public struct KahveIcecekIstegi: Equatable, Sendable, Encodable {
    public var program: String
    public var sertlik: String?
    public var ml: Int?
    public var fincan: Int?
    public var sutOrani: Int?

    public init(program: String, sertlik: String? = nil, ml: Int? = nil, fincan: Int? = nil, sutOrani: Int? = nil) {
        self.program = program
        self.sertlik = sertlik
        self.ml = ml
        self.fincan = fincan
        self.sutOrani = sutOrani
    }

    public init(program: String, ayarlar: KahveAyarlari) {
        self.init(program: program, sertlik: ayarlar.sertlik, ml: ayarlar.ml,
                  fincan: ayarlar.fincan, sutOrani: ayarlar.sutOrani)
    }

    enum CodingKeys: String, CodingKey {
        case program, sertlik, ml, fincan
        case sutOrani = "sut_orani"
    }

    /// Anahtar sirali, bos alansiz JSON metni.
    public func jsonMetni() -> String {
        let kodlayici = JSONEncoder()
        kodlayici.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        guard let veri = try? kodlayici.encode(self) else { return "{}" }
        return String(decoding: veri, as: UTF8.self)
    }
}

/// `POST /eylem/<kimlik>/<ad>` govdesindeki `deger`: sunucu yalniz sayi ya da
/// metin kabul eder.
public enum EvEylemDegeri: Equatable, Sendable, Encodable {
    case metin(String)
    case sayi(Int)

    public func encode(to encoder: Encoder) throws {
        var k = encoder.singleValueContainer()
        switch self {
        case .metin(let m): try k.encode(m)
        case .sayi(let s): try k.encode(s)
        }
    }
}

public extension EvHatasi {
    /// Sunucunun kendi `hata` metni (Turkce, oldugu gibi gosterilir); metin
    /// yoksa `cumle`.
    var sunucuMetniYaDaCumle: String {
        switch self {
        case .erisimYok(let m) where !m.isEmpty: return m
        case .sunucuHatasi(_, let m) where !m.isEmpty: return m
        default: return cumle
        }
    }
}

// MARK: - hosgorulu cozum yardimcilari

/// Dizideki tek bozuk ogeyi atlamak icin: cozulemeyen oge `nil` olur.
struct Hosgorulu<T: Decodable>: Decodable {
    let deger: T?

    init(from decoder: Decoder) throws {
        deger = try? T(from: decoder)
    }
}

extension KeyedDecodingContainer {
    func metin(_ anahtar: Key) -> String? {
        (try? decodeIfPresent(String.self, forKey: anahtar)) ?? nil
    }

    func mantik(_ anahtar: Key) -> Bool? {
        (try? decodeIfPresent(Bool.self, forKey: anahtar)) ?? nil
    }

    /// Tamsayi; ondalikli gelirse yuvarlanir, metin / baska tur nil.
    func tamsayi(_ anahtar: Key) -> Int? {
        if let i = (try? decodeIfPresent(Int.self, forKey: anahtar)) ?? nil { return i }
        if let d = (try? decodeIfPresent(Double.self, forKey: anahtar)) ?? nil, d.isFinite {
            return Int(d.rounded())
        }
        return nil
    }

    /// `{ad: sayi|null}`; sayi olmayan deger nil sayilir, sozluk degilse bos.
    func sayilar(_ anahtar: Key) -> [String: Int?] {
        guard let ham = (try? decodeIfPresent([String: Hosgorulu<Double>].self, forKey: anahtar)) ?? nil else {
            return [:]
        }
        return ham.mapValues { $0.deger.flatMap { $0.isFinite ? Int($0.rounded()) : nil } }
    }
}
