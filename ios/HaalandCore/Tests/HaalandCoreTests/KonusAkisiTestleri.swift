import Testing
import Foundation
@testable import HaalandCore

struct KonusAkisiTestleri {
    // #expect / #require icinde mutating cagri olmaz; once yerel degiskene.
    private func gonder(_ a: inout KonusAkisi) -> Int? { let n = a.gonder(); return n }
    private func basla(_ a: inout KonusAkisi) -> Bool { let b = a.basla(); return b }

    private let tamam = KonusCevabi(durum: .tamam, duyulan: "Salon ışığını aç",
                                    cevap: "Salon ışığını açtım.", ses: Data([1, 2]), devam: false)
    private let soru = KonusCevabi(durum: .tamam, duyulan: "Işığı aç", cevap: "Hangi ışığı?", devam: true)

    @Test func basiliTutBirakCevap() throws {
        var a = KonusAkisi()
        #expect(a.hal == .hazir)
        #expect(basla(&a))
        #expect(a.hal == .dinliyor(kilitli: false))
        let n = try #require(gonder(&a))
        #expect(a.hal == .dusunuyor)
        let zaman = Date(timeIntervalSince1970: 1000)
        a.cevapGeldi(tamam, nesil: n, zaman: zaman)

        guard case .cevap(let tur) = a.hal else { Issue.record("cevap bekleniyordu"); return }
        #expect(tur.duyulan == "Salon ışığını aç")
        #expect(tur.cevap == "Salon ışığını açtım.")
        #expect(tur.zaman == zaman)
        #expect(a.gecmis == [tur])
        #expect(!a.devamBekleniyor)
        #expect(a.baslayabilir)
    }

    @Test func dokunupBirakinceKilitlenirBitirdeGider() throws {
        var a = KonusAkisi()
        a.basla()
        a.kilitle()
        #expect(a.hal == .dinliyor(kilitli: true))
        #expect(gonder(&a) != nil)
        #expect(a.hal == .dusunuyor)
    }

    @Test func kayittaVazgecHaziraDonerHicbirSeyGitmez() {
        var a = KonusAkisi()
        a.basla()
        a.vazgec()
        #expect(a.hal == .hazir)
        #expect(gonder(&a) == nil)
        #expect(a.gecmis.isEmpty)
    }

    @Test func dusunurkenVazgecilirseGelenCevapYokSayilir() throws {
        var a = KonusAkisi()
        a.basla()
        let n = try #require(gonder(&a))
        a.vazgec()
        #expect(a.hal == .hazir)
        a.cevapGeldi(tamam, nesil: n)
        a.hataGeldi(KonusHatasi.mesgul, nesil: n)
        #expect(a.hal == .hazir)
        #expect(a.gecmis.isEmpty)
    }

    @Test func eskiTurunCevabiYeniTuruBozmaz() throws {
        var a = KonusAkisi()
        a.basla()
        let eski = try #require(gonder(&a))
        a.vazgec()
        a.basla()
        let yeni = try #require(gonder(&a))
        a.cevapGeldi(soru, nesil: eski)
        #expect(a.hal == .dusunuyor)
        a.cevapGeldi(soru, nesil: yeni)
        #expect(a.devamBekleniyor)
    }

    @Test func soruCevabindaDevamOnerilirAmaKayitKendiliginenAcilmaz() throws {
        var a = KonusAkisi()
        a.basla()
        let n = try #require(gonder(&a))
        a.cevapGeldi(soru, nesil: n)
        #expect(a.devamBekleniyor)
        #expect(!a.dinliyor)
        #expect(basla(&a))
        #expect(a.hal == .dinliyor(kilitli: false))
    }

    @Test func hataSoruneDonerTekrarDeneHaziraDonerYenidenYollamaz() throws {
        var a = KonusAkisi()
        a.basla()
        let n = try #require(gonder(&a))
        a.hataGeldi(KonusHatasi.zamanAsimi, nesil: n)
        #expect(a.hal == .sorun(KonusSorunu(.gecikti)))
        a.tekrarDene()
        #expect(a.hal == .hazir)
        // Yeni bir gonderim yok: nesil ancak yeni kayitla artar.
        #expect(gonder(&a) == nil)
    }

    @Test func baglantiYokkenKonusulamazBaglantiGelinceHazir() {
        var a = KonusAkisi()
        a.sorunOldu(KonusSorunu(.baglanti))
        #expect(!a.baslayabilir)
        #expect(!basla(&a))
        a.baglantiGeldi()
        #expect(a.hal == .hazir)
        #expect(basla(&a))
    }

    @Test func adresYokkenKonusulamazAdresYazilincaSorunDegisir() {
        var a = KonusAkisi()
        a.yoklamadaUlasilamadi(adresVar: false)
        #expect(a.hal == .sorun(KonusSorunu(.adresYok)))
        #expect(!a.baslayabilir)
        #expect(!basla(&a))
        // Adres yazildi ama cevap yok: "adres yok" kalmaz.
        a.yoklamadaUlasilamadi(adresVar: true)
        #expect(a.hal == .sorun(KonusSorunu(.baglanti)))
        // Adres silindi.
        a.yoklamadaUlasilamadi(adresVar: false)
        #expect(a.hal == .sorun(KonusSorunu(.adresYok)))
        a.baglantiGeldi()
        #expect(a.hal == .hazir)
        #expect(basla(&a))
    }

    @Test func yoklamaSurenTuruVeBaskaSorunuBozmaz() throws {
        var a = KonusAkisi()
        a.basla()
        a.yoklamadaUlasilamadi(adresVar: true)
        #expect(a.hal == .dinliyor(kilitli: false))
        _ = try #require(gonder(&a))
        a.yoklamadaUlasilamadi(adresVar: false)
        #expect(a.hal == .dusunuyor)

        var b = KonusAkisi()
        b.sorunOldu(KonusSorunu(.mesgul))
        b.yoklamadaUlasilamadi(adresVar: true)
        #expect(b.hal == .sorun(KonusSorunu(.mesgul)))
    }

    @Test func digerSorunlardaDugmeAcikKalir() {
        var a = KonusAkisi()
        a.sorunOldu(KonusSorunu(.mesgul))
        #expect(a.baslayabilir)
        a.baglantiGeldi()   // baglanti sorunu degil: degismez
        #expect(a.hal == .sorun(KonusSorunu(.mesgul)))
        #expect(basla(&a))
    }

    @Test func dusunurkenYerelSorunTuruBozmaz() throws {
        var a = KonusAkisi()
        a.basla()
        _ = try #require(gonder(&a))
        a.sorunOldu(KonusSorunu(.baglanti))
        #expect(a.hal == .dusunuyor)
        #expect(!basla(&a))
    }

    @Test func kisaKayitSessizceHaziraDoner() {
        var a = KonusAkisi()
        a.basla()
        a.kayitKisa()
        #expect(a.hal == .hazir)
    }

    @Test func gecmisSinirliKalir() throws {
        var a = KonusAkisi()
        for i in 0..<(KonusAkisi.gecmisSiniri + 3) {
            a.basla()
            let c = KonusCevabi(durum: .tamam, duyulan: "\(i)", cevap: "c\(i)")
            let n = try #require(gonder(&a))
            a.cevapGeldi(c, nesil: n)
        }
        #expect(a.gecmis.count == KonusAkisi.gecmisSiniri)
        #expect(a.gecmis.last?.duyulan == "\(KonusAkisi.gecmisSiniri + 2)")
        #expect(a.gecmis.first?.duyulan == "3")
    }

    // MARK: - sorun metinleri

    @Test func hatalarDogruSorunaCevrilir() {
        #expect(KonusSorunu(hata: EvHatasi.ulasilamadi).tur == .baglanti)
        #expect(KonusSorunu(hata: EvHatasi.adresYok).tur == .adresYok)
        #expect(KonusSorunu(hata: KonusHatasi.mesgul).tur == .mesgul)
        #expect(KonusSorunu(hata: KonusHatasi.izinYok).tur == .izinYok)
        #expect(KonusSorunu(hata: KonusHatasi.erisimYok).tur == .erisimYok)
        #expect(KonusSorunu(hata: KonusHatasi.dinlemiyor).tur == .dinlemiyor)
        #expect(KonusSorunu(hata: KonusHatasi.zamanAsimi).tur == .gecikti)
        #expect(KonusSorunu(hata: KonusHatasi.yaridaKaldi).tur == .yaridaKaldi)
        #expect(KonusSorunu(hata: KonusHatasi.sesGecersiz(kod: 413)).tur == .sesGecersiz)
        #expect(KonusSorunu(hata: KonusHatasi.sunucuHatasi(kod: 502)).tur == .beklenmedik)
        #expect(KonusSorunu(hata: KonusHatasi.bozukCevap).tur == .beklenmedik)
        #expect(KonusSorunu(hata: Wav.Hata.cokKisa).tur == .sesGecersiz)
        #expect(KonusSorunu(hata: CocoaError(.fileNoSuchFile)).tur == .beklenmedik)
    }

    @Test func sorunMetinleriKisaVeTurkce() {
        #expect(KonusSorunu(.mesgul).baslik == "Şu an başka biri konuşuyor")
        #expect(KonusSorunu(.izinYok).baslik == "Bu cihaz Haaland’la konuşamıyor")
        #expect(KonusSorunu(.erisimYok).aciklama == "Ev kilitli ya da evde değilsin.")
        #expect(KonusSorunu(.dinlemiyor).baslik == "Haaland şu an dinlemiyor")
        #expect(KonusSorunu(.gecikti).aciklama == "Söylediğini yapmış olabilir, bir kontrol et.")
        #expect(KonusSorunu(.baglanti).baslik == "Eve ulaşamıyorum")
        #expect(KonusSorunu(.baglanti).durumYazisi == "Sunucu cevapsız")
        #expect(KonusSorunu(.baglanti).baglantiYok)
        #expect(!KonusSorunu(.gecikti).baglantiYok)
        #expect(KonusSorunu(.adresYok).baslik == "Sunucu adresi yok")
        #expect(KonusSorunu(.adresYok).aciklama == "Ayarlar’dan ev sunucusunun adresini yaz.")
        #expect(KonusSorunu(.adresYok).baglantiYok)
        // Tailscale yalniz baglanti sorununda anilir.
        let hepsi: [KonusSorunu.Tur] = [.mesgul, .izinYok, .erisimYok, .dinlemiyor, .gecikti, .yaridaKaldi,
                                        .sesGecersiz, .mikrofonIzni, .kayit, .beklenmedik, .adresYok]
        for t in hepsi {
            #expect(!KonusSorunu(t).aciklama.contains("Tailscale"))
            #expect(!KonusSorunu(t).baslik.isEmpty)
            #expect(KonusSorunu(t).aciklama(tailscaleVar: false) == KonusSorunu(t).aciklama)
        }
        // Tailscale adresi yazilmamissa baglanti sorunu Tailscale'i acmayi
        // onermez (varsayilan kurulumda o adres bostur).
        let b = KonusSorunu(.baglanti)
        #expect(b.aciklama(tailscaleVar: true) == "Evde değilsen Tailscale kapalı olabilir. Aç, sonra tekrar dene.")
        #expect(b.aciklama(tailscaleVar: false)
                == "Sunucu kapalı olabilir ya da ev ağında değilsin. Adresi Ayarlar’dan kontrol et.")
    }
}
