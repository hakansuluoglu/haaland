import Testing
import Foundation
@testable import HaalandCore

struct CanliEtkinlikTestleri {
    private let saat = Date(timeIntervalSince1970: 1_766_000_000)

    private func tur(_ durum: KonusCevabi.Durum, cevap: String = "Tavan ışığı yüzde seksende.",
                     devam: Bool = false) -> KonusTuru {
        KonusTuru(id: 1, zaman: saat, duyulan: "Tavan ışığını yüzde seksene çıkar",
                  cevap: cevap, durum: durum, devam: devam)
    }

    @Test func dusunurkenSayacBaslangictan() {
        let d = KonusEtkinligi.dusunuyor(baslangic: saat)
        #expect(d.asama == .dusunuyor)
        #expect(d.metin == "Bir saniye…")
        #expect(d.zaman == saat)
        #expect(d.iyi)
    }

    @Test func cevapYesilNoktaVeYazilar() {
        let d = KonusEtkinligi.cevap(tur(.tamam))
        #expect(d.asama == .cevap)
        #expect(d.duyulan == "Tavan ışığını yüzde seksene çıkar")
        #expect(d.metin == "Tavan ışığı yüzde seksende.")
        #expect(d.kisa == "Tamam")
        #expect(d.iyi)
        #expect(d.zaman == saat)
    }

    @Test func soruVeSorunluCevaplar() {
        #expect(KonusEtkinligi.cevap(tur(.tamam, cevap: "Hangi ışığı?", devam: true)).kisa == "Soru")
        let bos = KonusEtkinligi.cevap(tur(.bos, cevap: ""))
        #expect(bos.metin == "Seni duyamadım.")
        #expect(!bos.iyi)
        #expect(KonusEtkinligi.cevap(tur(.hata)).kisa == "Sorun")
        #expect(KonusEtkinligi.cevap(tur(.sinir)).kisa == "Sınır")
        #expect(KonusEtkinligi.cevap(tur(.bilinmiyor)).iyi)
    }

    @Test func sorunVeAcGerek() {
        let s = KonusEtkinligi.sorun(KonusSorunu(.gecikti), zaman: saat)
        #expect(s.asama == .sorun)
        #expect(s.metin == "Cevap çok uzun sürdü")
        #expect(!s.iyi)
        let a = KonusEtkinligi.acGerek(zaman: saat)
        #expect(a.asama == .acGerek)
        #expect(a.metin == "Cevabı görmek için aç")
    }

    @Test func uzunYaziKisaltilir() {
        let uzun = String(repeating: "a", count: 500)
        let d = KonusEtkinligi.cevap(tur(.tamam, cevap: uzun))
        #expect(d.metin.count == KonusEtkinligi.metinSiniri)
        #expect(d.metin.hasSuffix("…"))
        #expect(KonusEtkinligi.kisalt("  kısa  ") == "kısa")
    }

    @Test func durumKodlanirVeBoyutSinirinAltinda() throws {
        let uzun = String(repeating: "ş", count: 2000)
        let d = KonusEtkinligi.cevap(KonusTuru(id: 1, zaman: saat, duyulan: uzun, cevap: uzun,
                                               durum: .tamam, devam: false))
        let veri = try JSONEncoder().encode(d)
        #expect(veri.count < 4096)
        #expect(try JSONDecoder().decode(KonusEtkinligi.Durum.self, from: veri) == d)
    }

    @Test func konusBaglantisiCozulur() throws {
        #expect(UygulamaBaglantisi(try #require(URL(string: "haaland://konus"))) == .konus)
        #expect(UygulamaBaglantisi(try #require(URL(string: "HAALAND://Konus"))) == .konus)
        #expect(UygulamaBaglantisi(try #require(URL(string: "haaland:///konus"))) == .konus)
        #expect(UygulamaBaglantisi(try #require(URL(string: "haaland:konus"))) == .konus)
        #expect(UygulamaBaglantisi(UygulamaBaglantisi.konusAdresi) == .konus)
        #expect(UygulamaBaglantisi(try #require(URL(string: "haaland://kahve"))) == nil)
        #expect(UygulamaBaglantisi(try #require(URL(string: "https://konus"))) == nil)
    }
}
