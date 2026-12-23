import Foundation

/// `POST /konus` cevabi (ev/konus.py sozlesmesi, 200).
public struct KonusCevabi: Equatable, Sendable, Decodable {
    public enum Durum: String, Equatable, Sendable {
        /// Cumle islendi.
        case tamam
        /// Soz anlasilamadi (sessizlik, gurultu); `cevap` "Seni duyamadım." gibi.
        case bos
        /// Gunluk bulut siniri doldu; ses hep null.
        case sinir
        /// Beyin cevap veremedi; `cevap` ozur cumlesi.
        case hata
        /// Sunucu yeni bir durum yollarsa cevap yine gosterilir.
        case bilinmiyor
    }

    public let durum: Durum
    /// Yaziya dokulen soz; bos olabilir.
    public let duyulan: String
    /// Haaland'in cevabi; bos olabilir.
    public let cevap: String
    /// Cevabin MP3'u (base64'ten cozulmus). nil: sunucu ses uretemedi,
    /// `cevap` yazi olarak gosterilir.
    public let ses: Data?
    /// Haaland soru sordu: bir sonraki kayit hemen acilabilir (kendiliginden degil).
    public let devam: Bool
    /// Cumleyi hangi katman isledi (hata ayiklama).
    public let yol: String?
    /// Bu turda gercekten degisen cihazlar, ilk degisen basta. Sunucu bir
    /// sey degismediyse alani hic yollamaz: bos.
    public let degisen: [DegisenCihaz]

    public init(durum: Durum, duyulan: String, cevap: String, ses: Data? = nil,
                devam: Bool = false, yol: String? = nil, degisen: [DegisenCihaz] = []) {
        self.durum = durum
        self.duyulan = duyulan
        self.cevap = cevap
        self.ses = ses
        self.devam = devam
        self.yol = yol
        self.degisen = degisen
    }

    enum CodingKeys: String, CodingKey { case durum, duyulan, cevap, ses, devam, yol, degisen }

    /// Hosgoru: bilinmeyen durum, eksik metin, bozuk base64 cevabi
    /// dusurmez — kullanici en azindan yaziyi gorur.
    public init(from decoder: Decoder) throws {
        let k = try decoder.container(keyedBy: CodingKeys.self)
        let hamDurum = (try? k.decodeIfPresent(String.self, forKey: .durum)) ?? nil
        durum = hamDurum.flatMap(Durum.init(rawValue:)) ?? .bilinmiyor
        duyulan = ((try? k.decodeIfPresent(String.self, forKey: .duyulan)) ?? nil) ?? ""
        cevap = ((try? k.decodeIfPresent(String.self, forKey: .cevap)) ?? nil) ?? ""
        let hamSes = (try? k.decodeIfPresent(String.self, forKey: .ses)) ?? nil
        ses = hamSes.flatMap { Data(base64Encoded: $0, options: .ignoreUnknownCharacters) }
            .flatMap { $0.isEmpty ? nil : $0 }
        devam = ((try? k.decodeIfPresent(Bool.self, forKey: .devam)) ?? nil) ?? false
        yol = (try? k.decodeIfPresent(String.self, forKey: .yol)) ?? nil
        // Bozuk tek kayit listeyi, liste de cevabi dusurmez.
        let ogeler = ((try? k.decodeIfPresent([EsnekDegisen].self, forKey: .degisen)) ?? nil) ?? []
        degisen = Array(ogeler.compactMap(\.deger).prefix(DegisenCihaz.listeSiniri))
    }
}

/// `/konus` cevabinin `degisen` kaydi: turda degisen bir cihaz (ya da tek
/// kayit olarak bir rutin) ve yeni kisa degeri (ev/konus.py sozlesmesi).
public struct DegisenCihaz: Equatable, Hashable, Sendable, Decodable {
    /// Cihazin kayit kimligi (panelde vurgulanir); rutinde rutinin kimligi.
    public let kimlik: String
    /// "Tavan ışığı" / rutinde rutinin basligi ("Film modu").
    public let ad: String
    /// "isik", "klima", "tv", ... ya da "rutin".
    public let tur: String
    /// Kisa deger: "%80", "Kapalı", "22°", "Kademe 1", rutinde "6 cihaz".
    public let ozet: String
    /// Yalniz rutinde: dokundugu cihazlarin kimlikleri.
    public let cihazlar: [String]

    /// Sunucu en cok 8 yollar; fazlasi alinmaz.
    public static let listeSiniri = 8

    public init(kimlik: String, ad: String, tur: String, ozet: String, cihazlar: [String] = []) {
        self.kimlik = kimlik
        self.ad = ad
        self.tur = tur
        self.ozet = ozet
        self.cihazlar = cihazlar
    }

    enum CodingKeys: String, CodingKey { case kimlik, ad, tur, ozet, cihazlar }

    /// Hosgoru: `ozet` yoksa kayit yoktur; diger eksikler bos sayilir.
    public init(from decoder: Decoder) throws {
        let k = try decoder.container(keyedBy: CodingKeys.self)
        let ozet = ((try? k.decodeIfPresent(String.self, forKey: .ozet)) ?? nil)?
            .trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        guard !ozet.isEmpty else {
            throw DecodingError.dataCorruptedError(forKey: .ozet, in: k, debugDescription: "ozet yok")
        }
        self.ozet = ozet
        kimlik = ((try? k.decodeIfPresent(String.self, forKey: .kimlik)) ?? nil) ?? ""
        ad = ((try? k.decodeIfPresent(String.self, forKey: .ad)) ?? nil) ?? ""
        tur = ((try? k.decodeIfPresent(String.self, forKey: .tur)) ?? nil) ?? ""
        let hamCihazlar = ((try? k.decodeIfPresent([EsnekMetin].self, forKey: .cihazlar)) ?? nil) ?? []
        cihazlar = hamCihazlar.compactMap(\.deger).filter { !$0.isEmpty }
    }

    public var rutinMi: Bool { tur == "rutin" }

    /// Panelde isaretlenecek cihazlar: cihazin kendisi, rutinde dokundugu cihazlar.
    public var vurgulanacaklar: [String] {
        rutinMi ? cihazlar : (kimlik.isEmpty ? [] : [kimlik])
    }

    /// Turun SF Symbol'u (ada, Canli Etkinlik). Bilinmeyen tur: ev.
    public static func simge(tur: String) -> String {
        switch tur {
        case "isik": "lamp.table"
        case "klima": "air.conditioner.horizontal"
        case "tv": "tv"
        case "soundbar": "hifispeaker"
        case "temizleyici": "air.purifier"
        case "supurge": "fan"
        case "kahve": "cup.and.saucer"
        case "kamera": "video"
        case "rutin": "sparkles"
        default: "house"
        }
    }

    public var simge: String { Self.simge(tur: tur) }
}

extension Array where Element == DegisenCihaz {
    /// Paneldeki isaretlenecek cihazlar, sirali ve tekrarsiz.
    public var vurgulanacaklar: [String] {
        var gorulen = Set<String>()
        return flatMap(\.vurgulanacaklar).filter { gorulen.insert($0).inserted }
    }
}

/// Listedeki bozuk bir kaydi atlamak icin: cozulemezse nil.
private struct EsnekDegisen: Decodable {
    let deger: DegisenCihaz?
    init(from decoder: Decoder) throws { deger = try? DegisenCihaz(from: decoder) }
}

private struct EsnekMetin: Decodable {
    let deger: String?
    init(from decoder: Decoder) throws { deger = try? decoder.singleValueContainer().decode(String.self) }
}

/// `/konus` turunun sunucuya ulastiktan sonraki hatalari. Istek HIC
/// ulasmadiysa (baglanti kurulamadi) `EvHatasi.ulasilamadi` atilir —
/// yalniz o durumda baska adreste bir kez denemek guvenlidir.
public enum KonusHatasi: Error, Equatable, Sendable {
    /// 409: ses dugumunde ya da baska telefonda tur suruyor.
    case mesgul
    /// 404: bu cihaz konusamaz (misafir de bunu alir).
    case izinYok
    /// 403: kilit kipi ya da ev kapisi.
    case erisimYok
    /// 503: dinleyici calismiyor / sesli sohbet kapali.
    case dinlemiyor
    /// 504 ya da istemci zaman asimi. Komut uygulanmis olabilir: TEKRAR YOLLANMAZ.
    case zamanAsimi
    /// Istek yollandiktan sonra baglanti koptu. Komut uygulanmis olabilir.
    case yaridaKaldi
    /// 400 / 413 / 415: ses kabul edilmedi.
    case sesGecersiz(kod: Int)
    /// 502 ve beklenmeyen diger kodlar.
    case sunucuHatasi(kod: Int)
    /// 200 geldi ama govde cozulemedi.
    case bozukCevap
}

extension Ev {
    /// Istemci zaman asimi: STT + Claude + arac + TTS. Sunucunun kendi
    /// beklemesinden (90 sn) uzun olmali (sozlesme: en az 100 sn).
    public static let konusZamanAsimi: TimeInterval = 110

    /// Kaydi sunucuya yollar, cevabi doner. Govde `httpBody` ile gider
    /// (Content-Length zorunlu; akis/chunked 400 alir).
    ///
    /// Hata sozlesmesi (`EvAdresSecici.tekSeferDene` buna dayanir):
    /// `EvHatasi.ulasilamadi` YALNIZ istek sunucuya hic ulasmadiysa atilir.
    /// Zaman asimi, yarida kopma ve her HTTP yaniti `KonusHatasi`dir —
    /// bunlarda komut uygulanmis olabilir, tekrar yollanmaz.
    public func konus(_ wav: Data, zamanAsimi: TimeInterval = Ev.konusZamanAsimi) async throws -> KonusCevabi {
        guard let url = adres(["konus"]) else { throw EvHatasi.ulasilamadi }
        var istek = URLRequest(url: url)
        istek.httpMethod = "POST"
        istek.timeoutInterval = zamanAsimi
        istek.cachePolicy = .reloadIgnoringLocalCacheData
        istek.httpBody = wav
        // Content-Length'i URLSession httpBody'den kendisi yazar (ayrilmis baslik).
        istek.setValue("audio/wav", forHTTPHeaderField: "Content-Type")

        let ham: Data
        let cevap: URLResponse
        do {
            (ham, cevap) = try await oturum.data(for: istek)
        } catch let hata as URLError {
            throw Self.konusBaglantiHatasi(hata)
        } catch is CancellationError {
            throw CancellationError()
        } catch {
            throw KonusHatasi.yaridaKaldi
        }
        guard let http = cevap as? HTTPURLResponse else { throw KonusHatasi.bozukCevap }
        switch http.statusCode {
        case 200:
            guard let deger = try? cozucu.decode(KonusCevabi.self, from: ham) else {
                throw KonusHatasi.bozukCevap
            }
            return deger
        case 409: throw KonusHatasi.mesgul
        case 404: throw KonusHatasi.izinYok
        case 403: throw KonusHatasi.erisimYok
        case 503: throw KonusHatasi.dinlemiyor
        case 504: throw KonusHatasi.zamanAsimi
        case 400, 413, 415: throw KonusHatasi.sesGecersiz(kod: http.statusCode)
        default: throw KonusHatasi.sunucuHatasi(kod: http.statusCode)
        }
    }

    /// Istegin hic yola cikmadigi kesin olan baglanti hatalari. Listede
    /// olmayan her sey (zaman asimi dahil) "ulasmis olabilir" sayilir.
    static let ulasmadigiKesinHatalar: Set<URLError.Code> = [
        .cannotConnectToHost, .cannotFindHost, .dnsLookupFailed, .notConnectedToInternet,
        .internationalRoamingOff, .dataNotAllowed, .callIsActive, .badURL, .unsupportedURL,
        .appTransportSecurityRequiresSecureConnection,
    ]

    static func konusBaglantiHatasi(_ hata: URLError) -> Error {
        if ulasmadigiKesinHatalar.contains(hata.code) { return EvHatasi.ulasilamadi }
        switch hata.code {
        case .cancelled: return CancellationError()
        case .timedOut: return KonusHatasi.zamanAsimi
        default: return KonusHatasi.yaridaKaldi
        }
    }
}

/// Ekranda gosterilen sorun: kisa durum yazisi, baslik, aciklama.
/// Metinler burada (test edilir), ekranlar yalniz gosterir.
public struct KonusSorunu: Equatable, Sendable {
    public enum Tur: Equatable, Sendable {
        case baglanti, mesgul, izinYok, erisimYok, dinlemiyor, gecikti, yaridaKaldi,
             sesGecersiz, mikrofonIzni, kayit, beklenmedik
        /// Sunucu adresi hic yazilmamis (ilk acilis).
        case adresYok
    }

    public let tur: Tur

    public init(_ tur: Tur) { self.tur = tur }

    /// Herhangi bir hatadan; tanimadigi hata "beklenmedik"tir.
    public init(hata: Error) {
        switch hata {
        case EvHatasi.ulasilamadi: tur = .baglanti
        case EvHatasi.adresYok: tur = .adresYok
        case let h as KonusHatasi:
            switch h {
            case .mesgul: tur = .mesgul
            case .izinYok: tur = .izinYok
            case .erisimYok: tur = .erisimYok
            case .dinlemiyor: tur = .dinlemiyor
            case .zamanAsimi: tur = .gecikti
            case .yaridaKaldi: tur = .yaridaKaldi
            case .sesGecersiz: tur = .sesGecersiz
            case .sunucuHatasi, .bozukCevap: tur = .beklenmedik
            }
        case is Wav.Hata: tur = .sesGecersiz
        default: tur = .beklenmedik
        }
    }

    /// Ev sunucusuna hic ulasilamiyor (ya da adresi yok): konus dugmesi
    /// kapanir, "Bağlantı yok".
    public var baglantiYok: Bool { tur == .baglanti || tur == .adresYok }

    /// Logonun yanindaki kisa durum. Adanin yanindaki 108 pt'lik yere de
    /// sigmali (13 pt, en cok %80'e kuculur): yazi ~115 pt'yi gecmesin.
    public var durumYazisi: String {
        switch tur {
        case .baglanti: "Sunucu cevapsız"
        case .mesgul: "Meşgul"
        case .izinYok, .erisimYok: "İzin yok"
        case .dinlemiyor: "Dinlemiyor"
        case .gecikti: "Gecikti"
        case .yaridaKaldi: "Bağlantı koptu"
        case .sesGecersiz: "Ses gitmedi"
        case .mikrofonIzni: "Mikrofon kapalı"
        case .kayit: "Mikrofon açılmadı"
        case .beklenmedik: "Bir sorun var"
        case .adresYok: "Adres yok"
        }
    }

    public var baslik: String {
        switch tur {
        case .baglanti: "Eve ulaşamıyorum"
        case .mesgul: "Şu an başka biri konuşuyor"
        case .izinYok: "Bu cihaz Haaland’la konuşamıyor"
        case .erisimYok: "Şu an konuşamıyorum"
        case .dinlemiyor: "Haaland şu an dinlemiyor"
        case .gecikti: "Cevap çok uzun sürdü"
        case .yaridaKaldi: "Bağlantı yarıda koptu"
        case .sesGecersiz: "Ses gönderilemedi"
        case .mikrofonIzni: "Mikrofon izni yok"
        case .kayit: "Mikrofon açılmadı"
        case .beklenmedik: "Bir şeyler ters gitti"
        case .adresYok: "Sunucu adresi yok"
        }
    }

    public var aciklama: String {
        switch tur {
        case .baglanti: "Evde değilsen Tailscale kapalı olabilir. Aç, sonra tekrar dene."
        case .mesgul: "Biraz sonra tekrar dene."
        case .izinYok: "Ev panelinden bu cihaza izin verilmesi gerek."
        case .erisimYok: "Ev kilitli ya da evde değilsin."
        case .dinlemiyor: "Ses servisi kapalı. Biraz sonra tekrar dene."
        case .gecikti, .yaridaKaldi: "Söylediğini yapmış olabilir, bir kontrol et."
        case .sesGecersiz: "Kayıt bozuk ya da çok uzun. Bir daha söyle."
        case .mikrofonIzni: "Ayarlar’dan Haaland’a mikrofon izni ver, sonra tekrar dene."
        case .kayit: "Mikrofon başka bir uygulamada olabilir. Bir daha dene."
        case .beklenmedik: "Ev sunucusundan beklenmedik bir cevap geldi. Biraz sonra tekrar dene."
        case .adresYok: "Ayarlar’dan ev sunucusunun adresini yaz."
        }
    }

    /// Ekranda gosterilen aciklama. Tailscale yalniz Ayarlar'da bir Tailscale
    /// adresi varsa anilir (panelin "Eve ulaşılamıyor" ekraniyla ayni);
    /// yoksa baglanti sorunu adresi kontrol ettirir.
    public func aciklama(tailscaleVar: Bool) -> String {
        if tur == .baglanti, !tailscaleVar {
            return "Sunucu kapalı olabilir ya da ev ağında değilsin. Adresi Ayarlar’dan kontrol et."
        }
        return aciklama
    }
}
