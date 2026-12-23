import Testing
import Foundation
@testable import HaalandCore

/// Eylem Dugmesi / Denetim Merkezi "Konuş" kontrolu: basis ne yapar, adada
/// hangi yazilar gorunur.
struct KonusKontroluTestleri {
    private let saat = Date(timeIntervalSince1970: 1_766_000_000)

    @Test func basisHaleGoreDinlerGonderirYaDaBekler() {
        var a = KonusAkisi()
        #expect(a.kontrolEylemi == .dinle)
        a.basla()
        #expect(a.kontrolEylemi == .gonder)
        _ = a.gonder()
        #expect(a.kontrolEylemi == .bekle)
        a.vazgec()
        a.sorunOldu(KonusSorunu(.baglanti))
        // Eve ulasilamiyor olsa da kontrol yeniden dener (ekranda "Tekrar dene" yok).
        #expect(a.kontrolEylemi == .dinle)
    }

    @Test func kontrolleBaslayanKayitElleriSerbestKilitli() {
        var a = KonusAkisi()
        let basladi = a.kontrolleBasla()
        #expect(basladi)
        #expect(a.hal == .dinliyor(kilitli: true))
    }

    @Test func kontrolSorunuTemizleyipBaslar() {
        var a = KonusAkisi()
        a.sorunOldu(KonusSorunu(.baglanti))
        #expect(!a.baslayabilir)
        let basladi = a.kontrolleBasla()
        #expect(basladi)
        #expect(a.hal == .dinliyor(kilitli: true))
    }

    @Test func dusunurkenKontrolBaslamaz() {
        var a = KonusAkisi()
        a.basla()
        _ = a.gonder()
        let basladi = a.kontrolleBasla()
        #expect(!basladi)
        #expect(a.hal == .dusunuyor)
    }

    @Test func dinlerkenAdaYazilari() {
        let d = KonusEtkinligi.dinliyor(baslangic: saat)
        #expect(d.asama == .dinliyor)
        #expect(d.zaman == saat)
        #expect(d.iyi)
        #expect(!KonusEtkinligi.dinlemeIpucu.isEmpty)
    }

    @Test func izinYoksaUygulamayiAcDer() {
        let d = KonusEtkinligi.izinGerek(reddedildi: false, zaman: saat)
        #expect(d.asama == .sorun)
        #expect(!d.iyi)
        #expect(d.metin == "Mikrofon izni yok")
        #expect(d.aciklama == "Uygulamayı bir kez açıp mikrofon izni ver")
        #expect(d.kisa == "İzin")
        // Daha once reddedildiyse izin uygulamadan sorulamaz: Ayarlar.
        let r = KonusEtkinligi.izinGerek(reddedildi: true, zaman: saat)
        #expect(r.aciklama == "Ayarlar’dan Haaland’a mikrofon izni ver")
    }

    @Test func sesGelmezseDuyamadim() {
        let d = KonusEtkinligi.duyamadi(zaman: saat)
        #expect(d.asama == .sorun)
        #expect(d.metin == "Seni duyamadım")
        #expect(d.kisa == "Duyamadı")
        #expect(d.aciklama != nil)
    }

    @Test func arkaPlandaMikrofonAcilmazsaUygulamadanKonusDer() {
        let d = KonusEtkinligi.mikrofonAcilmadi(zaman: saat)
        #expect(d.asama == .sorun)
        #expect(d.metin == "Mikrofon açılmadı")
        #expect(d.aciklama != nil)
    }

    @Test func adresYoksaAyarlaraYonlendirir() {
        let d = KonusEtkinligi.adresGerek(zaman: saat)
        #expect(d.asama == .sorun)
        #expect(!d.iyi)
        #expect(d.metin == "Sunucu adresi yok")
        #expect(d.aciklama == "Haaland’ı açıp Ayarlar’dan adresi yaz")
    }

    @Test func eskiDurumAciklamasizCozulur() throws {
        // Eski surumun kodladigi durum (aciklama alani yok).
        var eski = KonusEtkinligi.sorun(KonusSorunu(.mesgul), zaman: saat)
        eski.aciklama = nil
        let veri = try JSONEncoder().encode(eski)
        #expect(!String(decoding: veri, as: UTF8.self).contains("aciklama"))
        let d = try JSONDecoder().decode(KonusEtkinligi.Durum.self, from: veri)
        #expect(d.aciklama == nil)
        #expect(d.metin == eski.metin)
    }

    @Test func sorunDurumuAciklamaTasimaz() {
        // Canli Etkinlik tasarimindaki sorun hali degismez.
        #expect(KonusEtkinligi.sorun(KonusSorunu(.mesgul), zaman: saat).aciklama == nil)
    }
}
