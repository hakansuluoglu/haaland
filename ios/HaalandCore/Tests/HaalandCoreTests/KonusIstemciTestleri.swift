import Testing
import Foundation
@testable import HaalandCore

/// `Ev.konus` ve `EvAdresSecici.tekSeferDene` testleri. Aga cikilmaz:
/// `SahteEvProtokolu` (EvTestleri.swift) istekleri yakalar. Protokolun
/// durumu statik oldugu icin testler `EvTestleri`'nin (`.serialized`)
/// uzantisidir.
extension EvTestleri {
    private static let konusTaban = URL(string: "http://192.168.1.50:8757")!
    private static let wav = Wav.kodla([Int16](repeating: 0, count: 8_000))
    private static let tamamGovdesi = """
    {"durum": "tamam", "duyulan": "salon ışığını aç", "cevap": "Salon ışığını açtım.",
     "ses": "SUQzBA==", "devam": false, "yol": "ev"}
    """

    private func konusEv(kod: Int = 200, _ govde: String) -> Ev {
        SahteEvProtokolu.kur { _, _ in .success((kod, Data(govde.utf8))) }
        return Ev(taban: Self.konusTaban, oturum: SahteEvProtokolu.oturum())
    }

    // MARK: - istek ve cevap

    @Test func konusWavGovdesiyleUzunZamanAsimliPostYollar() async throws {
        let cevap = try await konusEv(Self.tamamGovdesi).konus(Self.wav)

        #expect(cevap.durum == .tamam)
        #expect(cevap.duyulan == "salon ışığını aç")
        #expect(cevap.cevap == "Salon ışığını açtım.")
        #expect(cevap.ses == Data("ID3\u{04}".utf8))
        #expect(cevap.devam == false)
        #expect(cevap.yol == "ev")

        let istek = try #require(SahteEvProtokolu.istekler.first)
        #expect(SahteEvProtokolu.istekler.count == 1)
        #expect(istek.yontem == "POST")
        #expect(istek.url.absoluteString == "http://192.168.1.50:8757/konus")
        #expect(istek.basliklar["Content-Type"] == "audio/wav")
        #expect(istek.govde == Self.wav)
        #expect(istek.zamanAsimi >= 100)
    }

    @Test func sesNullIseYaziKalirDevamOkunur() async throws {
        let govde = #"{"durum": "sinir", "duyulan": "", "cevap": "Bugünlük sınır doldu.", "ses": null, "devam": true, "yol": null}"#
        let cevap = try await konusEv(govde).konus(Self.wav)
        #expect(cevap.durum == .sinir)
        #expect(cevap.ses == nil)
        #expect(cevap.cevap == "Bugünlük sınır doldu.")
        #expect(cevap.devam)
        #expect(cevap.yol == nil)
    }

    @Test func cevapCozumuHosgorulu() throws {
        let coz = { (s: String) in try JSONDecoder().decode(KonusCevabi.self, from: Data(s.utf8)) }
        // Bilinmeyen durum, eksik alanlar, bozuk base64 cevabi dusurmez.
        let c = try coz(#"{"durum": "yeni_bir_sey", "ses": "@@@ bozuk"}"#)
        #expect(c.durum == .bilinmiyor)
        #expect(c.duyulan == "")
        #expect(c.cevap == "")
        #expect(c.ses == nil)
        #expect(c.devam == false)
        #expect(try coz(#"{"durum": "bos", "cevap": "Seni duyamadım.", "ses": ""}"#).ses == nil)
        #expect(try coz(#"{"durum": "bos", "cevap": "Seni duyamadım."}"#).durum == .bos)
    }

    @Test func httpKodlariKonusHatalarinaCevrilir() async throws {
        let beklenen: [(Int, KonusHatasi)] = [
            (409, .mesgul), (404, .izinYok), (403, .erisimYok), (503, .dinlemiyor), (504, .zamanAsimi),
            (400, .sesGecersiz(kod: 400)), (413, .sesGecersiz(kod: 413)), (415, .sesGecersiz(kod: 415)),
            (502, .sunucuHatasi(kod: 502)), (500, .sunucuHatasi(kod: 500)),
        ]
        for (kod, hata) in beklenen {
            let ev = konusEv(kod: kod, #"{"hata": "x", "mesgul": true}"#)
            await #expect(throws: hata) { _ = try await ev.konus(Self.wav) }
        }
        let bozuk = konusEv("bu json degil")
        await #expect(throws: KonusHatasi.bozukCevap) { _ = try await bozuk.konus(Self.wav) }
    }

    @Test func baglantiHatalariUlastiMiDiyeAyrilir() {
        // Istek hic yola cikmadi: baska adreste denemek guvenli.
        for kod: URLError.Code in [.cannotConnectToHost, .cannotFindHost, .dnsLookupFailed, .notConnectedToInternet] {
            #expect(Ev.konusBaglantiHatasi(URLError(kod)) as? EvHatasi == .ulasilamadi)
        }
        // Ulasmis olabilir: asla tekrar yok.
        #expect(Ev.konusBaglantiHatasi(URLError(.timedOut)) as? KonusHatasi == .zamanAsimi)
        #expect(Ev.konusBaglantiHatasi(URLError(.networkConnectionLost)) as? KonusHatasi == .yaridaKaldi)
        #expect(Ev.konusBaglantiHatasi(URLError(.badServerResponse)) as? KonusHatasi == .yaridaKaldi)
        #expect(Ev.konusBaglantiHatasi(URLError(.cancelled)) is CancellationError)
    }

    // MARK: - adres secici: tekrar yalniz ulasmadiysa

    /// LAN ve Tailscale ayakta; `/erisim` yoklamasina 200, `/konus`'a
    /// verilen sonuc.
    private func konusAgi(lan: Bool = true, ts: Bool = true,
                          konus: @escaping @Sendable (String) -> Result<(Int, Data), URLError>) -> URLSession {
        SahteEvProtokolu.kur { istek, _ in
            let host = istek.url?.host ?? ""
            let acik = (host == "192.168.1.50" && lan) || (host == "100.64.0.2" && ts)
            guard acik else { return .failure(URLError(.cannotConnectToHost)) }
            if istek.url?.path == "/erisim" {
                return .success((200, Data(#"{"duzey": "izinli", "ad": "telefon"}"#.utf8)))
            }
            return konus(host)
        }
        return SahteEvProtokolu.oturum()
    }

    private var konusIstekleri: [String] {
        SahteEvProtokolu.istekler.map { "\($0.yontem) \($0.url.host ?? "")\($0.url.path)" }
    }

    @Test func zamanAsimindaBaskaAdresteTekrarYollanmaz() async throws {
        let secici = EvAdresSecici(adaylar: Self.ikiAdres, oturum: konusAgi { host in
            host == "192.168.1.50" ? .failure(URLError(.timedOut)) : .success((200, Data(Self.tamamGovdesi.utf8)))
        })
        await #expect(throws: KonusHatasi.zamanAsimi) {
            _ = try await secici.tekSeferDene { try await $0.konus(Self.wav) }
        }
        #expect(konusIstekleri == ["GET 192.168.1.50/erisim", "POST 192.168.1.50/konus"])
    }

    @Test func yaridaKopunacaTekrarYollanmaz() async throws {
        let secici = EvAdresSecici(adaylar: Self.ikiAdres, oturum: konusAgi { host in
            host == "192.168.1.50" ? .failure(URLError(.networkConnectionLost)) : .success((200, Data(Self.tamamGovdesi.utf8)))
        })
        await #expect(throws: KonusHatasi.yaridaKaldi) {
            _ = try await secici.tekSeferDene { try await $0.konus(Self.wav) }
        }
        #expect(konusIstekleri.filter { $0.hasPrefix("POST") }.count == 1)
    }

    @Test func http504veHerHttpYanitindaTekrarYok() async throws {
        for kod in [504, 409, 503, 502, 500] {
            let secici = EvAdresSecici(adaylar: Self.ikiAdres, oturum: konusAgi { _ in .success((kod, Data(#"{"hata": "x"}"#.utf8))) })
            await #expect(throws: (any Error).self) {
                _ = try await secici.tekSeferDene { try await $0.konus(Self.wav) }
            }
            #expect(konusIstekleri == ["GET 192.168.1.50/erisim", "POST 192.168.1.50/konus"])
        }
    }

    @Test func istekHicUlasmadiysaDigerAdresteBirKezDenenir() async throws {
        // Yoklamadan hemen sonra ev agi duser (evden cikiliyor).
        let ag = Ag(["192.168.1.50", "100.64.0.2"])
        SahteEvProtokolu.kur { istek, _ in
            guard let host = istek.url?.host, ag.acik.contains(host) else {
                return .failure(URLError(.cannotConnectToHost))
            }
            if istek.url?.path == "/erisim" { return .success((200, Data("{}".utf8))) }
            if host == "192.168.1.50" {
                ag.acik = ["100.64.0.2"]
                return .failure(URLError(.cannotConnectToHost))
            }
            return .success((200, Data(Self.tamamGovdesi.utf8)))
        }
        let secici = EvAdresSecici(adaylar: Self.ikiAdres, oturum: SahteEvProtokolu.oturum())
        let cevap = try await secici.tekSeferDene { try await $0.konus(Self.wav) }
        #expect(cevap.durum == .tamam)
        #expect(konusIstekleri == [
            "GET 192.168.1.50/erisim", "POST 192.168.1.50/konus",   // yoklama cevap verdi ama istek ulasmadi
            "GET 100.64.0.2/erisim",                                // yeniden yoklama (dusen atlanir)
            "POST 100.64.0.2/konus",                                // bir kez tekrar
        ])
    }

    @Test func hicbirAdresCevapVermezseHicbirSeyYollanmaz() async throws {
        let secici = EvAdresSecici(adaylar: Self.ikiAdres, oturum: konusAgi(lan: false, ts: false) { _ in
            .success((200, Data(Self.tamamGovdesi.utf8)))
        })
        await #expect(throws: EvHatasi.ulasilamadi) {
            _ = try await secici.tekSeferDene { try await $0.konus(Self.wav) }
        }
        #expect(konusIstekleri == ["GET 192.168.1.50/erisim", "GET 100.64.0.2/erisim"])
        // Son aday daha uzun yoklanir (Tailscale'in ilk paketi yavas olabilir).
        #expect(SahteEvProtokolu.istekler.map(\.zamanAsimi) == [1.5, 4])
    }

    /// Evden cikildi: hatirlanan LAN adresine uzun istek gitmez, once yoklanir.
    @Test func hatirlananAdresUzunIstektenOnceYenidenYoklanir() async throws {
        let ag = Ag(["192.168.1.50", "100.64.0.2"])
        SahteEvProtokolu.kur { istek, _ in
            guard let host = istek.url?.host, ag.acik.contains(host) else {
                return .failure(URLError(.timedOut))   // disarida LAN adresi asili kalir
            }
            if istek.url?.path == "/erisim" { return .success((200, Data("{}".utf8))) }
            return .success((200, Data(Self.tamamGovdesi.utf8)))
        }
        let secici = EvAdresSecici(adaylar: Self.ikiAdres, oturum: SahteEvProtokolu.oturum())
        _ = try await secici.tekSeferDene { try await $0.konus(Self.wav) }
        #expect(await secici.adres() == Self.lan)

        ag.acik = ["100.64.0.2"]
        _ = try await secici.tekSeferDene { try await $0.konus(Self.wav) }
        #expect(konusIstekleri.suffix(3) == [
            "GET 192.168.1.50/erisim", "GET 100.64.0.2/erisim", "POST 100.64.0.2/konus",
        ])
        #expect(konusIstekleri.filter { $0 == "POST 192.168.1.50/konus" }.count == 1)
    }

    /// Disarida (Tailscale hatirlaniyor) her konusmada once ev agi beklenmez.
    @Test func hatirlananAdresCevapVerirseTekYoklamaYeter() async throws {
        let secici = EvAdresSecici(adaylar: Self.ikiAdres, oturum: konusAgi(lan: false) { _ in .success((200, Data(Self.tamamGovdesi.utf8))) })
        _ = try await secici.tekSeferDene { try await $0.konus(Self.wav) }
        #expect(await secici.adres() == Self.ts)

        _ = try await secici.tekSeferDene { try await $0.konus(Self.wav) }
        #expect(konusIstekleri.suffix(2) == ["GET 100.64.0.2/erisim", "POST 100.64.0.2/konus"])
        #expect(konusIstekleri.count == 5)   // ilk tur: LAN + TS yoklama + POST; ikinci: TS yoklama + POST
    }

    @Test func dogrulaSecimiGunceller() async throws {
        let ag = Ag(["100.64.0.2"])
        SahteEvProtokolu.kur { istek, _ in
            guard let host = istek.url?.host, ag.acik.contains(host) else {
                return .failure(URLError(.cannotConnectToHost))
            }
            return .success((200, Data("{}".utf8)))
        }
        let secici = EvAdresSecici(adaylar: Self.ikiAdres, oturum: SahteEvProtokolu.oturum())
        #expect(await secici.dogrula() == Self.ts)
        ag.acik = []
        #expect(await secici.dogrula() == nil)
        ag.acik = ["192.168.1.50", "100.64.0.2"]
        #expect(await secici.dogrula() == Self.lan)
    }
}
