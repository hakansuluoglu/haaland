import Testing
import Foundation
@testable import HaalandCore

/// Kahve makinesi istemcisi (`Ev.kahveDurum`, `kahveMenu`, `eylem`) ve
/// modellerin hosgorulu cozumu. Aga cikilmaz: `SahteEvProtokolu`
/// (EvTestleri.swift) istekleri yakalar. Protokolun durumu statik oldugu icin
/// testler `EvTestleri`'nin (`.serialized`) uzantisidir.
///
/// Govdeler sunucu sozlesmesinden (ev/sunucu.py `_durum_oku` zarfi + kahve
/// surucusunun alanlari; sayac ve bakim anahtarlari ev/homeconnect_yerel/
/// kahve.py SAYACLAR / BAKIM). Sayac, bakim ve favori adi degerleri
/// uydurmadir; ev/tests/hc_sahte.py ile ayni.
extension EvTestleri {
    private static let kahveTaban = URL(string: "http://192.168.1.50:8757")!

    private func kahveEv(kod: Int = 200, _ govde: String) -> Ev {
        SahteEvProtokolu.kur { _, _ in .success((kod, Data(govde.utf8))) }
        return Ev(taban: Self.kahveTaban, oturum: SahteEvProtokolu.oturum())
    }

    static let kahveDurumGovdesi = """
    {"tamam": true, "durum": {
      "acik": false, "guc": "bekleme modu", "calisma": "Hazır", "hazir": false,
      "asama": null, "ilerleme": null, "icecek": null,
      "secili": {"ad": "Sabah", "program": "Americano", "favori": 1},
      "uzaktan_baslatma": true, "elle_kullaniliyor": false,
      "uyarilar": [],
      "sayaclar": {"kahve": 1200, "sutlu_kahve": 300, "sicak_su_ml": null, "sicak_su": 20, "sut": 10},
      "bakima_kalan": {"kirec_cozme": 500, "temizlik": 150, "kirec_ve_temizlik": 450, "su_filtresi": null},
      "favoriler": [
        {"no": 2, "ad": "Cappuccino", "program": "Cappuccino",
         "ayarlar": {"sertlik": "Strong", "sut_orani": 70, "ml": 180}},
        {"no": 1, "ad": "Sabah", "program": "Americano",
         "ayarlar": {"sertlik": "Strong", "ml": 160, "fincan": 1}},
        {"no": 3, "ad": "Öğle", "program": "DeadEye", "ayarlar": {"sertlik": "Strong", "ml": 240}}],
      "baglanti": "bagli", "guncel": true, "tazelik_sn": 2,
      "hal": "uyku", "hal_metni": "Uykuda", "baslatma_engeli": "Makine uykuda; önce hazırla.",
      "yeni_bir_alan": {"ne": "bilinmiyor"}}}
    """

    // MARK: - durum

    @Test func kahveDurumuZarftanCozulur() async throws {
        let d = try await kahveEv(Self.kahveDurumGovdesi).kahveDurum()

        #expect(d.hal == .uyku)
        #expect(d.halMetni == "Uykuda")
        #expect(d.baslatmaEngeli == "Makine uykuda; önce hazırla.")
        #expect(d.acik == false)
        #expect(d.guc == "bekleme modu")
        #expect(d.ilerleme == nil)
        #expect(d.icecek == nil)
        #expect(d.secili == KahveIcecekGorunumu(ad: "Sabah", program: "Americano", favori: 1))
        #expect(d.uzaktanBaslatma == true)
        #expect(d.sayaclar["kahve"] == 1200)
        #expect(d.sayaclar["sicak_su_ml"] == .some(nil))
        #expect(d.bakimaKalan["temizlik"] == 150)
        #expect(d.bakimaKalan["kirec_ve_temizlik"] == 450)
        // Favoriler numaraya gore sirali.
        #expect(d.favoriler.map(\.no) == [1, 2, 3])
        #expect(d.favoriler[0] == KahveFavorisi(no: 1, ad: "Sabah", program: "Americano",
                                                ayarlar: KahveAyarlari(sertlik: "Strong", ml: 160, fincan: 1)))
        #expect(d.favoriler[1].ayarlar.sutOrani == 70)
        #expect(d.tazelikSn == 2)

        let istek = try #require(SahteEvProtokolu.istekler.first)
        #expect(istek.yontem == "GET")
        #expect(istek.url.absoluteString == "http://192.168.1.50:8757/durum/kahve")
        #expect(istek.zamanAsimi == 3)
    }

    @Test func kahveDurumuZarfsizDaCozulur() async throws {
        let d = try await kahveEv(#"{"hal": "hazirlaniyor", "hal_metni": "Sabah · %40", "ilerleme": 40.4, "icecek": "Favori 1 (Sabah)"}"#)
            .kahveDurum()
        #expect(d.hal == .hazirlaniyor)
        #expect(d.ilerleme == 40)
        // Eski surucu icecegi duz metin yollar.
        #expect(d.icecek?.ad == "Favori 1 (Sabah)")
        #expect(d.baslatmaEngeli == nil)
        #expect(d.favoriler.isEmpty)
    }

    @Test func zarfinYanindakiAlanlarDaOkunur() async throws {
        // Surucunun sozlugu zarfta, sunucunun ekledigi hal alanlari yaninda.
        let govde = """
        {"tamam": true, "hal": "hazir", "hal_metni": "Hazır", "baslatma_engeli": null,
         "durum": {"acik": true, "hazir": true, "sayaclar": {"kahve": 1200},
                   "favoriler": [{"no": 1, "ad": "Sabah", "program": "Americano"}]}}
        """
        let d = try await kahveEv(govde).kahveDurum()
        #expect(d.hal == .hazir)
        #expect(d.halMetni == "Hazır")
        #expect(d.baslatmaEngeli == nil)
        #expect(d.acik)
        #expect(d.sayaclar["kahve"] == 1200)
        #expect(d.favoriler.map(\.ad) == ["Sabah"])
    }

    @Test func bilinmeyenHalNotrVeBozukAlanlarBosKalir() async throws {
        let govde = """
        {"tamam": true, "durum": {"hal": "yeni_hal", "hal_metni": "Garip", "ilerleme": "yuzde kirk",
         "uyarilar": "bozuk", "sayaclar": {"kahve": "cok", "sut": 1}, "bakima_kalan": [1, 2],
         "favoriler": [{"no": 1, "ad": "Sabah"}, {"ad": "numarasiz"}, 7],
         "secili": 42, "acik": "evet", "baslatma_engeli": ""}}
        """
        let d = try await kahveEv(govde).kahveDurum()
        #expect(d.hal == .bilinmiyor)
        #expect(d.halMetni == "Garip")
        #expect(d.ilerleme == nil)
        #expect(d.uyarilar.isEmpty)
        #expect(d.sayaclar["kahve"] == .some(nil))
        #expect(d.sayaclar["sut"] == 1)
        #expect(d.bakimaKalan.isEmpty)
        // Bozuk favoriler atlanir; saglam olan kalir.
        #expect(d.favoriler == [KahveFavorisi(no: 1, ad: "Sabah", program: nil)])
        #expect(d.secili == nil)
        #expect(d.acik == false)
        // Bos engel metni "engel yok" demektir.
        #expect(d.baslatmaEngeli == nil)
    }

    @Test func butunHallerCozulur() {
        let beklenen: [String: KahveHali] = [
            "uyku": .uyku, "isiniyor": .isiniyor, "hazir": .hazir, "hazirlaniyor": .hazirlaniyor,
            "elle": .elle, "uzaktan_kapali": .uzaktanKapali, "uyari": .uyari, "baglanti_yok": .baglantiYok,
        ]
        for (ham, hal) in beklenen {
            #expect(KahveHali(ham: ham) == hal)
        }
        #expect(KahveHali(ham: nil) == .bilinmiyor)
    }

    @Test func evdeDegilken503MetniTasinir() async throws {
        let ev = kahveEv(kod: 503, #"{"hata": "Ev ağında değilim; cihazlara ulaşamam"}"#)
        do {
            _ = try await ev.kahveDurum()
            Issue.record("hata bekleniyordu")
        } catch let hata as EvHatasi {
            #expect(hata == .sunucuHatasi(kod: 503, mesaj: "Ev ağında değilim; cihazlara ulaşamam"))
            #expect(hata.sunucuMetniYaDaCumle == "Ev ağında değilim; cihazlara ulaşamam")
        }
    }

    // MARK: - menu

    static let kahveMenuGovdesi = """
    {"icecekler": [
      {"anahtar": "Americano", "ad": "Americano", "grup": "dunya",
       "secenekler": {"sertlik": [{"deger": "Mild", "ad": "Hafif"}, {"deger": "Normal", "ad": "Orta"},
                                  {"deger": "Strong", "ad": "Sert"}, {"deger": "VeryStrong", "ad": "Çok sert"}],
                      "ml": {"en_az": 100, "en_cok": 300, "adim": 10, "varsayilan": 160,
                             "hazirlar": [{"ad": "Küçük", "ml": 120}, {"ad": "Orta", "ml": 160}, {"ad": "Büyük", "ml": 220}]},
                      "sut_orani": null, "fincan2": true}},
      {"anahtar": "HotWater", "ad": "Sıcak su", "grup": "su_sut",
       "secenekler": {"sertlik": null, "ml": {"en_az": 50, "en_cok": 500, "adim": 10, "varsayilan": 200, "hazirlar": []},
                      "sut_orani": null, "fincan2": false}},
      {"anahtar": "Cappuccino", "ad": "Kapuçino", "grup": "sutlu",
       "secenekler": {"sertlik": [], "ml": null, "sut_orani": {"en_az": 0, "en_cok": 100, "adim": 10, "varsayilan": 50},
                      "fincan2": true, "yeni": 1}},
      {"anahtar": "Gizemli", "grup": "uzay"},
      {"ad": "anahtarsiz"}
    ]}
    """

    @Test func kahveMenusuCozulur() async throws {
        let menu = try await kahveEv(Self.kahveMenuGovdesi).kahveMenu()

        #expect(menu.icecekler.map(\.anahtar) == ["Americano", "HotWater", "Cappuccino", "Gizemli"])
        let americano = try #require(menu.icecek("Americano"))
        #expect(americano.grup == .dunya)
        #expect(americano.secenekler.sertlik?.map(\.deger) == ["Mild", "Normal", "Strong", "VeryStrong"])
        #expect(americano.secenekler.ml?.varsayilan == 160)
        #expect(americano.secenekler.ml?.hazirlar.map(\.ml) == [120, 160, 220])
        #expect(americano.secenekler.sutOrani == nil)
        #expect(americano.secenekler.fincan2)

        let su = try #require(menu.icecek("HotWater"))
        #expect(su.grup == .suSut)
        #expect(su.secenekler.sertlik == nil)
        #expect(su.secenekler.fincan2 == false)

        let kapucino = try #require(menu.icecek("Cappuccino"))
        // Bos sertlik listesi "sertlik yok" demektir.
        #expect(kapucino.secenekler.sertlik == nil)
        #expect(kapucino.secenekler.sutOrani == KahveAraligi(enAz: 0, enCok: 100, adim: 10, varsayilan: 50))

        let gizemli = try #require(menu.icecek("Gizemli"))
        #expect(gizemli.grup == .diger)
        #expect(gizemli.ad == "Gizemli")
        #expect(gizemli.secenekler == KahveSecenekleri())

        #expect(menu.grup(.sutlu).map(\.anahtar) == ["Cappuccino"])
        #expect(menu.icecek(nil) == nil)

        let istek = try #require(SahteEvProtokolu.istekler.first)
        #expect(istek.yontem == "GET")
        #expect(istek.url.absoluteString == "http://192.168.1.50:8757/menu/kahve")
    }

    @Test func araliktaOturtmaAdimaVeSinirlaraUyar() {
        let a = KahveAraligi(enAz: 100, enCok: 300, adim: 10, varsayilan: 160)
        #expect(a.oturt(164) == 160)
        #expect(a.oturt(165) == 170)
        #expect(a.oturt(20) == 100)
        #expect(a.oturt(999) == 300)
        let tek = KahveAraligi(enAz: 0, enCok: 100, adim: 0, varsayilan: 50)
        #expect(tek.adim == 1)
        #expect(tek.oturt(37) == 37)
    }

    // MARK: - eylemler

    @Test func icecekIstegiDegerdeJsonMetniOlarakGider() async throws {
        let ev = kahveEv(#"{"tamam": true}"#)
        let istek = KahveIcecekIstegi(program: "Cappuccino", sertlik: "Strong", ml: 180, fincan: 2, sutOrani: 70)
        try await ev.eylem(kimlik: "kahve", ad: "icecek", deger: .metin(istek.jsonMetni()))

        let giden = try #require(SahteEvProtokolu.istekler.first)
        #expect(giden.yontem == "POST")
        #expect(giden.url.absoluteString == "http://192.168.1.50:8757/eylem/kahve/icecek")
        #expect(giden.basliklar["Content-Type"] == "application/json")
        #expect(giden.zamanAsimi == 15)

        // Dis govde: {"deger": "<metin>"} — sunucu sozluk / dizi `deger`i 400'le reddeder.
        let govde = try #require(giden.govde)
        let dis = try #require(try JSONSerialization.jsonObject(with: govde) as? [String: Any])
        let metin = try #require(dis["deger"] as? String)
        let ic = try #require(try JSONSerialization.jsonObject(with: Data(metin.utf8)) as? [String: Any])
        #expect(ic["program"] as? String == "Cappuccino")
        #expect(ic["sertlik"] as? String == "Strong")
        #expect(ic["ml"] as? Int == 180)
        #expect(ic["fincan"] as? Int == 2)
        #expect(ic["sut_orani"] as? Int == 70)
        #expect(metin == #"{"fincan":2,"ml":180,"program":"Cappuccino","sertlik":"Strong","sut_orani":70}"#)
    }

    @Test func icecekIstegiBosAlanlariYollamaz() {
        let istek = KahveIcecekIstegi(program: "Espresso")
        #expect(istek.jsonMetni() == #"{"program":"Espresso"}"#)
        let favoriden = KahveIcecekIstegi(program: "Americano", ayarlar: KahveAyarlari(sertlik: "Strong", ml: 160))
        #expect(favoriden.jsonMetni() == #"{"ml":160,"program":"Americano","sertlik":"Strong"}"#)
    }

    @Test func favoriSayiylaAcDegersizGider() async throws {
        let ev = kahveEv(#"{"tamam": true}"#)
        try await ev.eylem(kimlik: "kahve", ad: "favori", deger: .sayi(1))
        let favori = try #require(SahteEvProtokolu.istekler.first)
        #expect(favori.url.absoluteString == "http://192.168.1.50:8757/eylem/kahve/favori")
        #expect(favori.govde == Data(#"{"deger":1}"#.utf8))

        let ev2 = kahveEv(#"{"tamam": true, "sonuc": "Makine durulamaya başladı"}"#)
        try await ev2.eylem(kimlik: "kahve", ad: "ac")
        let ac = try #require(SahteEvProtokolu.istekler.first)
        #expect(ac.url.absoluteString == "http://192.168.1.50:8757/eylem/kahve/ac")
        #expect(ac.govde == Data("{}".utf8))
    }

    @Test func evDisinda403MetniOldugGibiGosterilir() async throws {
        let mesaj = "Kahve yalnız ev ağından başlatılır; fincanı göremem."
        let ev = kahveEv(kod: 403, #"{"hata": "\#(mesaj)"}"#)
        do {
            try await ev.eylem(kimlik: "kahve", ad: "favori", deger: .sayi(1))
            Issue.record("hata bekleniyordu")
        } catch let hata as EvHatasi {
            #expect(hata == .erisimYok(mesaj))
            #expect(hata.sunucuMetniYaDaCumle == mesaj)
        }
    }

    @Test func metinsizHataGenelCumleyeDuser() {
        #expect(EvHatasi.sunucuHatasi(kod: 502, mesaj: "").sunucuMetniYaDaCumle == "Ev sunucusu hata verdi (502).")
        #expect(EvHatasi.ulasilamadi.sunucuMetniYaDaCumle == "Ev sunucusuna ulaşamadım.")
    }
}
