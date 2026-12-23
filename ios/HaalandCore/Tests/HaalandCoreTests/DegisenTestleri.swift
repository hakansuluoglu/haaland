import Testing
import Foundation
@testable import HaalandCore
#if canImport(AppKit)
import AppKit
#endif

/// `/konus` cevabinin `degisen` alani: cozum, ada ozeti, panel isareti ve
/// Canli Etkinlik durumunun boyutu.
struct DegisenTestleri {
    private let saat = Date(timeIntervalSince1970: 1_766_000_000)
    private let coz = { (s: String) in try JSONDecoder().decode(KonusCevabi.self, from: Data(s.utf8)) }

    private static let lamba = DegisenCihaz(kimlik: "tavan", ad: "Tavan ışığı", tur: "isik", ozet: "%80")
    private static let klima = DegisenCihaz(kimlik: "klima", ad: "Klima", tur: "klima", ozet: "22°")
    private static let film = DegisenCihaz(kimlik: "film_modu", ad: "Film modu", tur: "rutin",
                                           ozet: "6 cihaz", cihazlar: ["tv", "tavan", "soundbar"])

    private func tur(_ degisen: [DegisenCihaz], durum: KonusCevabi.Durum = .tamam,
                     devam: Bool = false) -> KonusTuru {
        KonusTuru(id: 1, zaman: saat, duyulan: "Tavan ışığını yüzde seksene çıkar",
                  cevap: "Tavan ışığı yüzde seksende.", durum: durum, devam: devam, degisen: degisen)
    }

    // MARK: - cozum

    @Test func degisenCozulur() throws {
        let c = try coz("""
        {"durum": "tamam", "duyulan": "x", "cevap": "y", "ses": null, "devam": false, "yol": "ev",
         "degisen": [{"kimlik": "tavan", "ad": "Tavan ışığı", "tur": "isik", "ozet": "%80"},
                     {"kimlik": "film_modu", "ad": "Film modu", "tur": "rutin", "ozet": "6 cihaz",
                      "cihazlar": ["tv", "tavan", "soundbar"]}]}
        """)
        #expect(c.degisen == [Self.lamba, Self.film])
    }

    @Test func degisenYoksaBosEskiCevapAyni() throws {
        let c = try coz(#"{"durum": "tamam", "duyulan": "x", "cevap": "y", "ses": null, "devam": false, "yol": "sohbet"}"#)
        #expect(c.degisen.isEmpty)
        #expect(c.cevap == "y")
        #expect(try coz(#"{"durum": "tamam", "degisen": null}"#).degisen.isEmpty)
        #expect(try coz(#"{"durum": "tamam", "degisen": "bozuk"}"#).degisen.isEmpty)
    }

    @Test func bozukKayitAtlanirCevapDusmez() throws {
        let c = try coz("""
        {"durum": "tamam", "cevap": "Tamam.", "degisen": [
          "bozuk", 5, null, {"kimlik": "a"}, {"kimlik": "b", "ozet": "  "},
          {"ozet": "Açık"},
          {"kimlik": "r", "tur": "rutin", "ozet": "2 cihaz", "cihazlar": ["tv", 7, null, ""]},
          {"kimlik": "tavan", "ad": 5, "tur": "isik", "ozet": "%80", "yeni_alan": true}]}
        """)
        #expect(c.cevap == "Tamam.")
        #expect(c.degisen.map(\.ozet) == ["Açık", "2 cihaz", "%80"])
        #expect(c.degisen[0].kimlik == "" && c.degisen[0].tur == "")
        #expect(c.degisen[1].cihazlar == ["tv"])
        #expect(c.degisen[2].ad == "")
    }

    @Test func enCokSekizKayit() throws {
        let ogeler = (0..<20).map { #"{"kimlik": "c\#($0)", "tur": "isik", "ozet": "%\#($0)"}"# }
        let c = try coz(#"{"durum": "tamam", "degisen": [\#(ogeler.joined(separator: ","))]}"#)
        #expect(c.degisen.count == DegisenCihaz.listeSiniri)
    }

    @Test func akisDegiseniTuraTasir() {
        var akis = KonusAkisi()
        akis.basla()
        let n = akis.gonder()!
        akis.cevapGeldi(KonusCevabi(durum: .tamam, duyulan: "x", cevap: "y", degisen: [Self.lamba]), nesil: n)
        guard case .cevap(let t) = akis.hal else { Issue.record("cevap yok"); return }
        #expect(t.degisen == [Self.lamba])
        #expect(akis.gecmis.last?.degisen == [Self.lamba])
    }

    // MARK: - panel isareti

    @Test func vurgulanacaklarCihazVeRutininCihazlari() {
        #expect(Self.lamba.vurgulanacaklar == ["tavan"])
        #expect(Self.film.vurgulanacaklar == ["tv", "tavan", "soundbar"])
        #expect([Self.lamba, Self.film, Self.klima].vurgulanacaklar == ["tavan", "tv", "soundbar", "klima"])
        #expect(DegisenCihaz(kimlik: "", ad: "", tur: "isik", ozet: "Açık").vurgulanacaklar.isEmpty)
        #expect([DegisenCihaz]().vurgulanacaklar.isEmpty)
    }

    // MARK: - ada ozeti

    @Test func adaIlkDegisenVeEk() {
        let tek = KonusEtkinligi.cevap(tur([Self.lamba]))
        #expect(tek.degisen == .init(simge: "lamp.table", deger: "%80", ek: 0))
        #expect(tek.degisen?.yazi == "%80")
        #expect(tek.kisa == "Tamam")        // geri donus yazisi yine dolu

        let uc = KonusEtkinligi.cevap(tur([Self.klima, Self.lamba, Self.film]))
        #expect(uc.degisen == .init(simge: "air.conditioner.horizontal", deger: "22°", ek: 2))
        #expect(uc.degisen?.yazi == "22° +2")

        let rutin = KonusEtkinligi.degisenOzeti(tur([Self.film]))
        #expect(rutin == .init(simge: "sparkles", deger: "6 cihaz", ek: 0))
    }

    @Test func degisenYoksaBugunkuYazilar() {
        #expect(KonusEtkinligi.cevap(tur([])).degisen == nil)
        #expect(KonusEtkinligi.cevap(tur([])).kisa == "Tamam")
        #expect(KonusEtkinligi.cevap(tur([], devam: true)).kisa == "Soru")
        // sorunla biten turda deger gosterilmez
        #expect(KonusEtkinligi.cevap(tur([Self.lamba], durum: .hata)).degisen == nil)
        #expect(KonusEtkinligi.cevap(tur([Self.lamba], durum: .hata)).kisa == "Sorun")
        #expect(KonusEtkinligi.sorun(KonusSorunu(.mesgul), zaman: saat).degisen == nil)
    }

    @Test func uzunDegerKisalir() {
        let uzun = DegisenCihaz(kimlik: "s", ad: "Süpürge", tur: "supurge",
                                ozet: String(repeating: "ğ", count: 200))
        let o = KonusEtkinligi.degisenOzeti(tur([uzun]))
        #expect(o?.deger.count == KonusEtkinligi.degerSiniri)
        #expect(o?.deger.hasSuffix("…") == true)
    }

    @Test func bilinmeyenTurEvSimgesi() {
        #expect(DegisenCihaz.simge(tur: "cay_makinesi") == "house")
        #expect(DegisenCihaz.simge(tur: "") == "house")
    }

    #if canImport(AppKit)
    /// Her tur simgesi sistemde gercekten var (yoksa adada bos kutu cikardi).
    @Test func turSimgeleriVar() {
        for tur in ["isik", "klima", "tv", "soundbar", "temizleyici", "supurge", "kahve",
                    "kamera", "rutin", "bilinmeyen"] {
            let ad = DegisenCihaz.simge(tur: tur)
            #expect(NSImage(systemSymbolName: ad, accessibilityDescription: nil) != nil, "\(tur): \(ad)")
        }
    }
    #endif

    // MARK: - Canli Etkinlik boyutu (ActivityKit ~4 KB)

    private struct EtkinlikPaketi: Encodable {
        let attributes: KonusEtkinligi
        let state: KonusEtkinligi.Durum
    }

    @Test func enKotuDurumDortKilobaytinAltinda() throws {
        let uzun = String(repeating: "ğüşİ", count: 1000)
        let degisen = (0..<20).map {
            DegisenCihaz(kimlik: uzun, ad: uzun, tur: "temizleyici", ozet: "\(uzun)\($0)",
                         cihazlar: Array(repeating: uzun, count: 50))
        }
        let d = KonusEtkinligi.cevap(KonusTuru(id: 1, zaman: saat, duyulan: uzun, cevap: uzun,
                                               durum: .tamam, devam: false, degisen: degisen))
        #expect(d.degisen?.ek == 19)
        let paket = try JSONEncoder().encode(EtkinlikPaketi(attributes: KonusEtkinligi(baslangic: saat), state: d))
        #expect(paket.count < 4096, "\(paket.count) bayt")
        let veri = try JSONEncoder().encode(d)
        #expect(try JSONDecoder().decode(KonusEtkinligi.Durum.self, from: veri) == d)
    }

    @Test func eskiSurumunDurumuCozulur() throws {
        // `degisen` alani olmayan (bugunku) durum: nil
        let eski = try JSONEncoder().encode(KonusEtkinligi.cevap(tur([])))
        var sozluk = try #require(JSONSerialization.jsonObject(with: eski) as? [String: Any])
        sozluk.removeValue(forKey: "degisen")
        let veri = try JSONSerialization.data(withJSONObject: sozluk)
        #expect(try JSONDecoder().decode(KonusEtkinligi.Durum.self, from: veri).degisen == nil)
    }
}
