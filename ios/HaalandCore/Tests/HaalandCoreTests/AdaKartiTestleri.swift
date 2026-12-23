import Testing
import Foundation
@testable import HaalandCore

struct AdaKartiTestleri {
    private func tur(_ id: Int, _ cevap: String = "Tavan ışığı yüzde seksende.") -> KonusTuru {
        KonusTuru(id: id, zaman: Date(timeIntervalSince1970: 1000), duyulan: "Tavan ışığını yüzde seksene çıkar",
                  cevap: cevap, durum: .tamam, devam: false)
    }

    @Test func turBoyuncaKartAkisiIzler() {
        var k = AdaKarti()
        #expect(k.hal == .kapali)
        #expect(!k.durumCubuguGizli)
        k.akisDegisti(.dinliyor(kilitli: false))
        #expect(k.hal == .dinliyor(kilitli: false))
        #expect(k.durumCubuguGizli)
        k.akisDegisti(.dinliyor(kilitli: true))
        #expect(k.hal == .dinliyor(kilitli: true))
        k.akisDegisti(.dusunuyor)
        #expect(k.hal == .dusunuyor)
        k.akisDegisti(.cevap(tur(1)))
        #expect(k.hal == .cevap(tur(1)))
    }

    @Test func sesBitinceOzeteSonraAdayaDoner() {
        var k = AdaKarti()
        k.akisDegisti(.cevap(tur(1)))
        k.sesBitti()
        #expect(k.hal == .ozet(tur(1)))
        #expect(k.durumCubuguGizli)
        k.ozetBitti(1)
        #expect(k.hal == .kapali)
        #expect(!k.durumCubuguGizli)
    }

    @Test func kapananCevapAyniTurdaYenidenAcilmaz() {
        var k = AdaKarti()
        k.akisDegisti(.cevap(tur(1)))
        k.sesBitti()
        k.ozetBitti(1)
        k.akisDegisti(.cevap(tur(1)))
        #expect(k.hal == .kapali)
        // Yeni tur yeniden acar.
        k.akisDegisti(.dinliyor(kilitli: false))
        k.akisDegisti(.dusunuyor)
        k.akisDegisti(.cevap(tur(2)))
        #expect(k.hal == .cevap(tur(2)))
    }

    @Test func dokunmakAyniYoldanKapatir() {
        var k = AdaKarti()
        k.akisDegisti(.cevap(tur(1)))
        k.kapat()
        #expect(k.hal == .ozet(tur(1)))
        k.kapat()
        #expect(k.hal == .kapali)
        k.akisDegisti(.cevap(tur(1)))
        #expect(k.hal == .kapali)
    }

    @Test func dinlerkenVeDusunurkenDokunmakKapatmaz() {
        var k = AdaKarti()
        k.akisDegisti(.dinliyor(kilitli: false))
        k.kapat()
        #expect(k.hal == .dinliyor(kilitli: false))
        k.akisDegisti(.dusunuyor)
        k.kapat()
        k.sesBitti()
        #expect(k.hal == .dusunuyor)
    }

    @Test func vazgecKartiDogrudanKapatir() {
        var k = AdaKarti()
        k.akisDegisti(.dinliyor(kilitli: false))
        k.akisDegisti(.hazir)
        #expect(k.hal == .kapali)
        k.akisDegisti(.dinliyor(kilitli: false))
        k.akisDegisti(.dusunuyor)
        k.akisDegisti(.hazir)
        #expect(k.hal == .kapali)
    }

    @Test func kartAcikkenYenidenBasmakDinlemeyeGecer() {
        var k = AdaKarti()
        k.akisDegisti(.cevap(tur(1)))
        k.akisDegisti(.dinliyor(kilitli: false))
        #expect(k.hal == .dinliyor(kilitli: false))
        // Eski ozet zamanlayicisi yeni karta dokunmaz.
        k.ozetBitti(1)
        #expect(k.hal == .dinliyor(kilitli: false))
    }

    @Test func ozetSurerkenHazirGelmesiOzetiBozmaz() {
        var k = AdaKarti()
        k.akisDegisti(.cevap(tur(1)))
        k.sesBitti()
        k.akisDegisti(.hazir)
        #expect(k.hal == .ozet(tur(1)))
    }

    @Test func acilistaBaglantiYokKartAcmaz() {
        var k = AdaKarti()
        k.akisDegisti(.sorun(KonusSorunu(.baglanti)))
        #expect(k.hal == .kapali)
        // Mikrofon izni gibi basisin sonucu olan sorun acar.
        k.akisDegisti(.sorun(KonusSorunu(.mikrofonIzni)))
        #expect(k.hal == .sorun(KonusSorunu(.mikrofonIzni)))
    }

    @Test func turSirasindaBaglantiKoparsaGosterilir() {
        var k = AdaKarti()
        k.akisDegisti(.dinliyor(kilitli: false))
        k.akisDegisti(.dusunuyor)
        k.akisDegisti(.sorun(KonusSorunu(.baglanti)))
        #expect(k.hal == .sorun(KonusSorunu(.baglanti)))
        k.sorunBitti(KonusSorunu(.mesgul))
        #expect(k.hal == .sorun(KonusSorunu(.baglanti)))
        k.sorunBitti(KonusSorunu(.baglanti))
        #expect(k.hal == .kapali)
    }

    @Test func okumaSuresiSinirlarIcinde() {
        #expect(AdaKarti.okumaSuresi("") == 4)
        #expect(AdaKarti.okumaSuresi("Tamam.") == 4)
        let orta = AdaKarti.okumaSuresi(String(repeating: "kelime ", count: 10))
        #expect(orta == 5.5)
        #expect(AdaKarti.okumaSuresi(String(repeating: "kelime ", count: 100)) == 12)
    }

    @Test func adaYeriUstBosluktan() throws {
        // iPhone 15 Pro: 393 pt, ust bosluk 59 -> 126x37, ustten 11.
        let a = try #require(AdaCercevesi.tahmin(ekranGenisligi: 393, ustBosluk: 59))
        #expect(a == AdaCercevesi(x: 133.5, y: 11, genislik: 126, yukseklik: 37))
        // 16 Pro / 17 Pro: 402 pt, 62 -> ustten 14.
        let b = try #require(AdaCercevesi.tahmin(ekranGenisligi: 402, ustBosluk: 62))
        #expect(b.y == 14)
        #expect(b.x == 138)
        // Centikli ve adasiz cihazlar.
        #expect(AdaCercevesi.tahmin(ekranGenisligi: 390, ustBosluk: 47) == nil)
        #expect(AdaCercevesi.tahmin(ekranGenisligi: 375, ustBosluk: 20) == nil)
        #expect(AdaCercevesi.tahmin(ekranGenisligi: 1200, ustBosluk: 0) == nil)
    }
}
