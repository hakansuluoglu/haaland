import Testing
import Foundation
@testable import HaalandCore

/// `EvAdresSecici` ve `EvAdresleri` testleri. Aga cikilmaz: `SahteEvProtokolu`
/// (EvTestleri.swift) istekleri yakalar, host'a gore cevap verir. Protokolun
/// durumu statik oldugu icin testler `EvTestleri`'nin (`.serialized`) uzantisidir.
extension EvTestleri {
    /// Ornek adresler: ev agi (LAN) ve Tailscale.
    static let lan = URL(string: "http://192.168.1.50:8757")!
    static let ts = URL(string: "http://100.64.0.2:8757")!
    static let ikiAdres = [lan, ts]
    private static let sozGovdesi = #"{"eslesti": true, "cevap": "Salon ışığı açıldı."}"#
    private static let erisimGovdesi = #"{"duzey": "izinli", "ad": "telefon"}"#

    /// Hangi host'un ayakta oldugu, test icinde degistirilebilir.
    final class Ag: @unchecked Sendable {
        private let kilit = NSLock()
        private var _acik: Set<String>
        init(_ acik: Set<String>) { _acik = acik }
        var acik: Set<String> {
            get { kilit.withLock { _acik } }
            set { kilit.withLock { _acik = newValue } }
        }
    }

    /// Ayakta olan host'lara 200 (yol `/erisim` ise erisim, degilse soz
    /// govdesi), digerlerine baglanti hatasi.
    private func sahteAg(_ ag: Ag, kod: Int = 200) -> URLSession {
        SahteEvProtokolu.kur { istek, _ in
            guard let host = istek.url?.host, ag.acik.contains(host) else {
                return .failure(URLError(.cannotConnectToHost))
            }
            let govde = istek.url?.path == "/erisim" ? Self.erisimGovdesi : Self.sozGovdesi
            return .success((kod, Data(govde.utf8)))
        }
        return SahteEvProtokolu.oturum()
    }

    private func secici(_ ag: Ag, kod: Int = 200, adaylar: [URL] = EvTestleri.ikiAdres) -> EvAdresSecici {
        EvAdresSecici(adaylar: adaylar, oturum: sahteAg(ag, kod: kod))
    }

    private var gidilenler: [String] {
        SahteEvProtokolu.istekler.map { "\($0.yontem) \($0.url.host ?? "")\($0.url.path)" }
    }

    @Test func evAgiCevapVerirseOSecilir() async throws {
        let secici = secici(Ag(["192.168.1.50", "100.64.0.2"]))
        let cevap = try await secici.dene { try await $0.soz("salon ışığını aç") }

        #expect(cevap.cevap == "Salon ışığı açıldı.")
        #expect(gidilenler == ["GET 192.168.1.50/erisim", "POST 192.168.1.50/soz"])
        #expect(SahteEvProtokolu.istekler.first?.zamanAsimi == 1.5)
        #expect(await secici.adres() == Self.lan)
    }

    @Test func evAgiYoksaTailscaleYoklamasizSecilir() async throws {
        let secici = secici(Ag(["100.64.0.2"]))
        _ = try await secici.dene { try await $0.soz("film modu") }

        #expect(gidilenler == ["GET 192.168.1.50/erisim", "POST 100.64.0.2/soz"])
    }

    @Test func yasak403DeUlasildiSayilir() async throws {
        // Sunucu cevap verdi ("ev aginda degilim") — adres dogru, yol degismez.
        let secici = secici(Ag(["192.168.1.50"]), kod: 403)
        #expect(await secici.adres() == Self.lan)
    }

    @Test func secilenAdresHatirlanirTekrarYoklanmaz() async throws {
        let secici = secici(Ag(["192.168.1.50"]))
        _ = try await secici.dene { try await $0.soz("a") }
        _ = try await secici.dene { try await $0.soz("b") }

        #expect(gidilenler == ["GET 192.168.1.50/erisim", "POST 192.168.1.50/soz", "POST 192.168.1.50/soz"])
    }

    @Test func yolOlunceYenidenYoklanirVeDigerAdresteBirKezTekrarlanir() async throws {
        let ag = Ag(["192.168.1.50", "100.64.0.2"])
        let secici = secici(ag)
        _ = try await secici.dene { try await $0.soz("a") }

        ag.acik = ["100.64.0.2"]  // evden cikildi
        let cevap = try await secici.dene { try await $0.soz("b") }

        #expect(cevap.eslesti)
        #expect(gidilenler == [
            "GET 192.168.1.50/erisim", "POST 192.168.1.50/soz",
            "POST 192.168.1.50/soz",     // duser
            "GET 192.168.1.50/erisim",   // yeniden yoklama: LAN yok
            "POST 100.64.0.2/soz",       // Tailscale'de bir kez tekrar
        ])
        #expect(await secici.adres() == Self.ts)
    }

    @Test func eveDonulunceTailscaleDuserseEvAginaGecilir() async throws {
        let ag = Ag(["100.64.0.2"])
        let secici = secici(ag)
        #expect(await secici.adres() == Self.ts)

        ag.acik = ["192.168.1.50"]  // eve gelindi, Tailscale kapali
        _ = try await secici.dene { try await $0.soz("a") }
        #expect(await secici.adres() == Self.lan)
    }

    @Test func ayniAdresCikarsaTekrarYokHataDoner() async throws {
        let ag = Ag([])
        let secici = secici(ag)
        await #expect(throws: EvHatasi.ulasilamadi) {
            _ = try await secici.dene { try await $0.soz("a") }
        }
        // Yoklama -> TS (yoklamasiz) -> istek duser -> yeniden yoklama -> yine TS -> tekrar yok.
        #expect(gidilenler == ["GET 192.168.1.50/erisim", "POST 100.64.0.2/soz", "GET 192.168.1.50/erisim"])

        // Sonraki cagri yeniden yoklar (adres unutuldu).
        ag.acik = ["192.168.1.50"]
        _ = try await secici.dene { try await $0.soz("b") }
        #expect(await secici.adres() == Self.lan)
    }

    @Test func ulasilamadiDisindakiHatalarTekrarlanmaz() async throws {
        let secici = secici(Ag(["192.168.1.50", "100.64.0.2"]), kod: 404)
        await #expect(throws: EvHatasi.sunucuHatasi(kod: 404, mesaj: "")) {
            _ = try await secici.dene { try await $0.rutinCalistir("yok") }
        }
        #expect(gidilenler == ["GET 192.168.1.50/erisim", "POST 192.168.1.50/rutin/yok"])
    }

    @Test func tekAdresVarsaYoklamaYok() async throws {
        let tek = URL(string: "http://192.168.1.60:9000")!
        let secici = secici(Ag(["192.168.1.60", "192.168.1.50"]), adaylar: [tek])
        _ = try await secici.dene { try await $0.soz("a") }

        #expect(await secici.adaylar == [tek])
        #expect(gidilenler == ["POST 192.168.1.60/soz"])
    }

    // MARK: - adres yazilmamis (ilk acilis)

    @Test func adresYoksaHicbirSeyYollanmaz() async throws {
        let secici = secici(Ag(["192.168.1.50"]), adaylar: [])
        #expect(await secici.ayarli == false)
        #expect(await secici.adres() == nil)
        #expect(await secici.dogrula() == nil)
        await #expect(throws: EvHatasi.adresYok) {
            _ = try await secici.dene { try await $0.soz("a") }
        }
        await #expect(throws: EvHatasi.adresYok) {
            _ = try await secici.tekSeferDene { try await $0.soz("a") }
        }
        #expect(gidilenler.isEmpty)
    }

    @Test func adaylarDegisinceSecimUnutulurYeniAdresKullanilir() async throws {
        let ag = Ag(["192.168.1.50", "192.168.1.60"])
        let secici = secici(ag, adaylar: [])
        await #expect(throws: EvHatasi.adresYok) {
            _ = try await secici.dene { try await $0.soz("a") }
        }

        await secici.adaylariDegistir([Self.lan])
        _ = try await secici.dene { try await $0.soz("b") }
        #expect(await secici.adres() == Self.lan)

        let yeni = URL(string: "http://192.168.1.60:8757")!
        await secici.adaylariDegistir([yeni, yeni])   // tekrar atilir
        #expect(await secici.adaylar == [yeni])
        _ = try await secici.dene { try await $0.soz("c") }
        #expect(gidilenler == ["POST 192.168.1.50/soz", "POST 192.168.1.60/soz"])
    }

    // MARK: - EvAdresleri

    @Test func adreslerYazidanCozulurSiraEvAgiSonraUzak() {
        let a = EvAdresleri(evAgi: " http://192.168.1.50:8757 ", uzak: "http://100.64.0.2:8757")
        #expect(a.adaylar == [Self.lan, Self.ts])
        #expect(!a.bos)
        #expect(a.yol(Self.lan) == .evAgi)
        #expect(a.yol(Self.ts) == .uzak)
        #expect(a.yol(URL(string: "http://192.168.1.60:8757")!) == nil)
    }

    @Test func bosVeGecersizAdresYokSayilir() {
        #expect(EvAdresleri(evAgi: "", uzak: "").bos)
        #expect(EvAdresleri().bos)
        // Semasiz yazim gecmez (bkz. EvAdresi.coz).
        let yalnizUzak = EvAdresleri(evAgi: "192.168.1.50:8757", uzak: "http://100.64.0.2:8757")
        #expect(yalnizUzak.evAgi == nil)
        #expect(yalnizUzak.adaylar == [Self.ts])
    }

    @Test func ayniAdresIkiAlandaBirKezDenenir() {
        let a = EvAdresleri(evAgi: "http://192.168.1.50:8757", uzak: "http://192.168.1.50:8757")
        #expect(a.adaylar == [Self.lan])
        #expect(a.yol(Self.lan) == .evAgi)
    }
}
