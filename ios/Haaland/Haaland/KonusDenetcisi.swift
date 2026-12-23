import Foundation
import Observation
import AVFoundation
import os
#if os(iOS)
import UIKit
#endif
import HaalandCore

/// Eller serbest kaydin (Eylem Dugmesi) adim adim izi: nerede takildigi
/// Konsol'da (uygulamanin paket kimligi / "konus-kontrol") gorunsun.
enum KonusIzi {
    static let kayit = Logger(subsystem: Bundle.main.bundleIdentifier ?? "haaland",
                              category: "konus-kontrol")
}

/// Ev sunucusuna hangi yoldan ulasiliyor (ekrandaki "Ev ağı" hapi).
enum EvBaglantisi: Equatable {
    case bilinmiyor
    case evAgi
    case tailscale
    /// Ayarlardaki adreslerden biri degil (adresler az once degisti).
    case diger(String)
    case yok

    init(_ adres: URL?, adresler: EvAdresleri) {
        guard let adres else { self = .yok; return }
        switch adresler.yol(adres) {
        case .evAgi: self = .evAgi
        case .uzak: self = .tailscale
        case nil: self = .diger(adres.host ?? adres.absoluteString)
        }
    }

    var ad: String {
        switch self {
        case .bilinmiyor: "Aranıyor"
        case .evAgi: "Ev ağı"
        case .tailscale: "Tailscale"
        case .diger(let host): host
        case .yok: "Bağlantı yok"
        }
    }
}

/// Sesli komut cevabindan sonra panelde isaretlenecek cihazlar (`/konus`
/// `degisen`). Her cevap yeni bir istek: ayni cihaz ust uste de yanar.
struct VurguIstegi: Equatable {
    /// Cevabin tur kimligi (KonusTuru.id).
    let tur: Int
    let kimlikler: [String]
    let zaman: Date

    /// Bundan eski istek, sekme sonradan acilinca artik gosterilmez.
    static let gecerlilik: TimeInterval = 60

    func gecerli(_ simdi: Date = Date()) -> Bool {
        simdi.timeIntervalSince(zaman) < Self.gecerlilik
    }
}

/// Konus ekraninin beyni: durum makinesi (HaalandCore `KonusAkisi`) +
/// kayit + ag + ses calma. iPhone ekrani, Mac penceresi, Mac menu
/// cubugu ve ⌥Boşluk kisayolu AYNI ornegi paylasir.
@Observable
@MainActor
final class KonusDenetcisi {
    /// Surecteki tek ornek: uygulama ekranlari ve Eylem Dugmesi niyeti
    /// (`KonusKontrolNiyeti`, uygulama acilmadan calisir) ayni ornegi kullanir.
    static let paylasilan = KonusDenetcisi()

    private(set) var akis = KonusAkisi()
    private(set) var baglanti: EvBaglantisi = .bilinmiyor
    /// Son yoklamada cevap veren ev sunucusu adresi (yoksa nil). Mac
    /// penceresindeki gomulu panel bunu izler, adres degisince yeniden yukler.
    private(set) var evAdresi: URL?
    /// Kayit olceri: en yeni sonda, 0...1.
    private(set) var seviyeler: [Double] = []
    private(set) var kayitBaslangici: Date?
    /// "Tekrar dene" yoklamasi suruyor.
    private(set) var yoklaniyor = false
    /// Son cevabin degistirdigi cihazlar: gomulu panel (iPhone Ev sekmesi,
    /// Mac penceresi) bunu izleyip isaretler.
    private(set) var vurguIstegi: VurguIstegi?
    let calici = SesCalici()
    #if os(iOS)
    /// Canli Etkinlik + arka planda turun bitmesi icin ek sure (yalniz iPhone).
    let canli = CanliEtkinlikYoneticisi()
    #endif

    static let olcerCubugu = 26
    /// Bundan kisa basis "dokun" sayilir: kayit acik kalir, "bitir"e dokunulur.
    static let dokunmaSiniri: TimeInterval = 0.35

    /// Ev sunucusu adres secicisi; kahve sayfasi da bunu paylasir.
    let secici: EvAdresSecici
    /// Ayarlardaki adresler (secicinin adaylari bunlardan). Bos: ilk acilis.
    private(set) var adresler: EvAdresleri
    private let kaydedici = SesKaydedici()
    private var istekGorevi: Task<Void, Never>?
    private var sureGorevi: Task<Void, Never>?
    private var basisZamani: Date?
    private var bekleyenSeviye: Double = 0
    private var sonSeviyeZamani = Date.distantPast
    /// Suren tur Eylem Dugmesi / "Konuş" kontroluyle acildi (eller serbest):
    /// susunca kendiliginden gider, arka planda da surer, cevap arka planda
    /// da calinir. Tur bitince (cevap, sorun, vazgec) false.
    private(set) var elleriSerbest = false
    private var bekci = SessizlikBekcisi()

    var hal: KonusAkisi.Hal { akis.hal }

    init(adresler: EvAdresleri = Ayarlar.kayitliAdresler()) {
        self.adresler = adresler
        self.secici = EvAdresSecici(adresler: adresler)
        kaydedici.seviyeGeldi = { [weak self] seviye, sure in
            Task { @MainActor in self?.seviyeEkle(seviye, sure: sure) }
        }
        calici.bitti = { [weak self] in self?.sesOturumunuBirak() }
    }

    /// Denenen adresler, "Denenen: ev ağı · Tailscale" satiri icin.
    var denenenler: String {
        adresler.adaylar.compactMap { adresler.yol($0) }
            .map { $0 == .evAgi ? "ev ağı" : "Tailscale" }
            .joined(separator: " · ")
    }

    /// Ayarlarda adresler degisti (ya da "Kaydet ve bağlan"): secici yeni
    /// adaylarla bastan yoklar; panel ve kahve sayfasi ayni seciciyi kullanir.
    func adresleriUygula(_ yeni: EvAdresleri) async {
        if yeni != adresler {
            adresler = yeni
            await secici.adaylariDegistir(yeni.adaylar)
        }
        // Eski adreslerle suren yoklama bitsin; sonuc yeni adreslerden gelsin.
        while yoklaniyor { try? await Task.sleep(for: .milliseconds(100)) }
        await baglantiyiYokla()
    }

    // MARK: - basili tut / dokun

    /// Konus dugmesine basildi. Kilitli kayittaysa bu dokunus kaydi yollar.
    func basildi() {
        if case .dinliyor(kilitli: true) = akis.hal {
            gonder()
            return
        }
        guard akis.baslayabilir else { return }
        basisZamani = Date()
        kaydiBaslat()
    }

    /// Dugme birakildi. `vazgec`: parmak yukari kaydirildi.
    func birakildi(vazgec: Bool = false) {
        guard case .dinliyor(kilitli: false) = akis.hal else { return }
        if vazgec {
            vazgecildi()
            return
        }
        let basis = basisZamani.map { Date().timeIntervalSince($0) } ?? 1
        if basis < Self.dokunmaSiniri {
            akis.kilitle()
        } else {
            gonder()
        }
    }

    /// Kaydi bitirip yollar (birakma, "Dokun, gönder", 30 sn siniri).
    func gonder() {
        guard akis.dinliyor else { return }
        #if os(iOS)
        // Eller serbest kayitta ses akisi durduysa (arama, Siri, askiya
        // alinma) kayit eksik / bayat: yollanmaz.
        if elleriSerbestAkisDurdu() { return akisKesildi() }
        #endif
        sureGorevi?.cancel()
        let ornekler = kaydedici.durdur()
        kayitBitti()
        yolla(ornekler)
    }

    /// Kaydedilen ornekleri WAV'a sarip sunucuya yollar.
    private func yolla(_ ornekler: [Int16]) {
        guard ornekler.count >= Wav.enAzOrnek else {
            akis.kayitKisa()
            #if os(iOS)
            if elleriSerbest {
                elleriSerbest = false
                canli.dinlemeBitti(KonusEtkinligi.duyamadi(zaman: Date()))
            }
            #endif
            sesOturumunuBirak()
            return
        }
        let wav = Wav.kodla(ornekler)
        guard let nesil = akis.gonder() else { return }
        #if os(iOS)
        canli.turBasladi()
        #endif
        let secici = self.secici
        istekGorevi = Task { [weak self] in
            do {
                let cevap = try await secici.tekSeferDene { try await $0.konus(wav) }
                self?.cevapGeldi(cevap, nesil: nesil)
            } catch is CancellationError {
                // vazgecildi
            } catch {
                self?.hataGeldi(error, nesil: nesil)
            }
        }
    }

    /// Kayitta vazgec (yukari kaydirma / "Vazgeç") ya da dusunurken "Dokun, vazgeç".
    func vazgecildi() {
        switch akis.hal {
        case .dinliyor:
            sureGorevi?.cancel()
            kaydedici.iptal()
            kayitBitti()
            #if os(iOS)
            if elleriSerbest { canli.dinlemeBitti(nil) }
            #endif
        case .dusunuyor:
            // Istek zaten gitti: sunucu isi bitirebilir, cevabi yok sayilir.
            istekGorevi?.cancel()
            istekGorevi = nil
            #if os(iOS)
            canli.vazgecildi()
            #endif
        default:
            return
        }
        elleriSerbest = false
        akis.vazgec()
        sesOturumunuBirak()
    }

    /// Uygulama arka plana gecti. Basili tutarken uygulamadan cikilmis
    /// (ya da kilitli kayit acik kalmis) olabilir: kayit yollanmaz, vazgecilir
    /// — kullanicinin bitirmedigi cumle ev komutu olarak gitmesin. Eylem
    /// Dugmesiyle acilan kayit ise arka planda surer (susunca gider).
    func arkaPlanaGecti() {
        guard akis.dinliyor, !elleriSerbest else { return }
        vazgecildi()
    }

    // MARK: - Eylem Dugmesi / "Konuş" kontrolu (yalniz iPhone)

    #if os(iOS)
    /// Kontrole basildi (`KonusKontrolNiyeti`; uygulama arkada, telefon
    /// kilitli olabilir). Dinlemiyorsa: once Canli Etkinlik "Dinliyor", sonra
    /// mikrofon. Dinliyorsa: kayit yollanir. Cevap bekleniyorsa: yok sayilir.
    /// Adada gosterilemeyen sorunlar hata olarak firlatilir (sistem gosterir).
    func kontrolBasildi() async throws {
        let iz = KonusIzi.kayit
        let uygulama = UIApplication.shared.applicationState
        iz.info("kontrol: basildi; uygulama=\(uygulama.rawValue) hal=\(String(describing: self.akis.hal), privacy: .public)")
        switch akis.kontrolEylemi {
        case .gonder:
            iz.info("kontrol: ikinci basis, yollaniyor")
            gonder()
            return
        case .bekle:
            iz.info("kontrol: cevap bekleniyor, basis yok sayildi")
            return
        case .dinle:
            break
        }

        guard !adresler.bos else {
            // Sunucu adresi yok: kayit acmanin anlami yok, hicbir sey yollanamaz.
            iz.error("kontrol: sunucu adresi yok")
            akis.sorunOldu(KonusSorunu(.adresYok))
            guard canli.uyariGoster(KonusEtkinligi.adresGerek(zaman: Date())) else {
                throw KonusKontrolHatasi.adresYok
            }
            return
        }

        let izin = AVAudioApplication.shared.recordPermission
        guard izin == .granted else {
            // Izin arka planda sorulamaz: uygulamayi bir kez acmasi gerek.
            let reddedildi = izin == .denied
            iz.error("kontrol: mikrofon izni yok (reddedildi=\(reddedildi))")
            akis.sorunOldu(KonusSorunu(.mikrofonIzni))
            guard canli.uyariGoster(KonusEtkinligi.izinGerek(reddedildi: reddedildi, zaman: Date())) else {
                throw KonusKontrolHatasi.mikrofonIzni(reddedildi: reddedildi)
            }
            return
        }

        // 1) Canli Etkinlik KAYITTAN ONCE (AudioRecordingIntent kosulu).
        let baslangic = Date()
        let etkinlik = canli.dinlemeBasladi(baslangic)
        iz.info("kontrol: dinliyor etkinligi \(etkinlik ? "basladi" : "BASLAMADI", privacy: .public)")
        guard etkinlik || UIApplication.shared.applicationState == .active else {
            // Apple: etkinliksiz arka plan kaydi durdurulur. Yarim kayit
            // baslatmak yerine acik hata (sistem gosterir).
            canli.dinlemeBitti(nil)
            throw KonusKontrolHatasi.adaYok
        }
        dokun(.medium)

        // 2) Mikrofon.
        calici.unut()
        do {
            try kaydiAc()
        } catch {
            let kod = (error as NSError).code
            iz.error("kontrol: mikrofon acilmadi: \(String(describing: error), privacy: .public) kod=\(kod)")
            kaydedici.iptal()
            sesOturumunuBirak()
            akis.sorunOldu(KonusSorunu(.kayit))
            guard canli.dinlemeBitti(KonusEtkinligi.mikrofonAcilmadi(zaman: Date())) else {
                throw KonusKontrolHatasi.mikrofonAcilmadi
            }
            return
        }
        guard akis.kontrolleBasla() else {
            // Bu arada uygulamada baska bir tur baslamis.
            kaydedici.iptal()
            canli.dinlemeBitti(nil)
            return
        }
        elleriSerbest = true
        bekci = SessizlikBekcisi()
        seviyeler = []
        kayitBaslangici = baslangic
        sureGorevi = Task { [weak self] in
            // Her saniye: mikrofon sesi geliyor mu (hic gelmediyse 2 sn'de,
            // kesilirse 2 sn sonra biter); 30 sn dolunca yollar.
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(1))
                guard !Task.isCancelled, let self, self.elleriSerbest, self.akis.dinliyor else { return }
                if self.elleriSerbestAkisDurdu() { return self.akisKesildi() }
                if Date().timeIntervalSince(baslangic) >= Wav.enUzunSn { return self.gonder() }
            }
        }
        iz.info("kontrol: kayit basladi")
    }

    private func elleriSerbestAkisDurdu() -> Bool {
        guard elleriSerbest, let b = kayitBaslangici else { return false }
        return bekci.akisDurdu(duvarSuresi: Date().timeIntervalSince(b))
    }

    /// Eller serbest kayitta mikrofon sesi gelmedi / kesildi: YOLLANMAZ.
    private func akisKesildi() {
        let duvar = kayitBaslangici.map { Date().timeIntervalSince($0) } ?? 0
        KonusIzi.kayit.error("kontrol: ses akisi durdu (ses=\(self.bekci.gecen) sn, saat=\(duvar) sn); yollanmadi")
        sureGorevi?.cancel()
        kaydedici.iptal()
        kayitBitti()
        elleriSerbest = false
        akis.sorunOldu(KonusSorunu(.kayit))
        canli.dinlemeBitti(KonusEtkinligi.mikrofonAcilmadi(zaman: Date()))
        sesOturumunuBirak()
    }

    /// Uygulama adadaki "Konuş"la acildi: mikrofon izni hic sorulmadiysa
    /// simdi sorulur (Eylem Dugmesi "Uygulamayı bir kez açıp mikrofon izni
    /// ver" dediyse kullanici bunun icin geldi). Kayit baslamaz.
    func mikrofonIzniniSor() {
        guard AVAudioApplication.shared.recordPermission == .undetermined else { return }
        Task {
            let izin = await AVAudioApplication.requestRecordPermission()
            if izin, case .sorun(let s) = akis.hal, s.tur == .mikrofonIzni { akis.tekrarDene() }
        }
    }

    /// Canli Etkinlik'teki "Gönder" (`KonusuGonderNiyeti`): kaydi beklemeden yollar.
    func kontrolGonder() {
        KonusIzi.kayit.info("kontrol: Gönder'e dokunuldu (dinliyor=\(self.akis.dinliyor))")
        gonder()
    }

    /// Eller serbest kayitta hic konusma duyulmadi: hicbir sey yollanmaz.
    private func sesGelmedi() {
        KonusIzi.kayit.info("kontrol: konusma duyulmadi, yollanmadi")
        sureGorevi?.cancel()
        kaydedici.iptal()
        kayitBitti()
        akis.kayitKisa()
        elleriSerbest = false
        canli.dinlemeBitti(KonusEtkinligi.duyamadi(zaman: Date()))
        dokun(.light)
        sesOturumunuBirak()
    }

    /// Mikrofonu acar. Arka planda ozel (karistirilmaz) oturum reddedilirse
    /// (OSStatus '!int' / '!pla') bir kez `.mixWithOthers` ile denenir.
    private func kaydiAc() throws {
        do {
            try sesOturumunuKayitIcinAc(karisik: false)
            try kaydedici.baslat()
        } catch {
            KonusIzi.kayit.error("kontrol: oturum/motor reddedildi kod=\((error as NSError).code); karisik oturum deneniyor")
            kaydedici.iptal()
            try sesOturumunuKayitIcinAc(karisik: true)
            try kaydedici.baslat()
        }
    }

    /// Dokunsal geri bildirim. Uygulama arkadayken sistem cogu zaman
    /// calmaz; Eylem Dugmesinin kendi titresimi yine olur.
    private func dokun(_ guc: UIImpactFeedbackGenerator.FeedbackStyle) {
        UIImpactFeedbackGenerator(style: guc).impactOccurred()
    }
    #endif

    /// "Tekrar dene": baglantiyi yoklar; kaydi YENIDEN YOLLAMAZ.
    func tekrarDene() async {
        guard case .sorun(let sorun) = akis.hal else { return }
        if sorun.baglantiYok {
            yoklaniyor = true
            let adres = await secici.dogrula()
            yoklaniyor = false
            yoklamaBitti(adres)
        } else {
            akis.tekrarDene()
        }
    }

    /// Acilista / uygulama one gelince: ev sunucusuna hangi yoldan ulasiliyor.
    func baglantiyiYokla() async {
        guard !yoklaniyor else { return }
        yoklaniyor = true
        let adres = await secici.dogrula()
        yoklaniyor = false
        yoklamaBitti(adres)
    }

    /// Yoklamanin sonucu: hap guncellenir; ulasilamadiysa "Sunucu adresi
    /// yok" ya da "Eve ulaşamıyorum", ulasildiysa baglanti sorunu kalkar.
    private func yoklamaBitti(_ adres: URL?) {
        adresGeldi(adres)
        if adres == nil {
            akis.yoklamadaUlasilamadi(adresVar: !adresler.bos)
        } else {
            akis.baglantiGeldi()
        }
    }

    /// Ev panelinin adresi (Mac'te "Ev paneli" hapi tarayicida acar).
    /// Adres yazilmamissa nil.
    func panelAdresi() async -> URL? {
        await secici.adres()
    }

    /// Eve su an ulasilan adres: yoklar (suren bir yoklama varsa onu
    /// bekler). Ulasilamiyorsa nil; ekrandaki baglanti durumu da guncellenir.
    func evAdresiniBul() async -> URL? {
        if yoklaniyor {
            while yoklaniyor { try? await Task.sleep(for: .milliseconds(100)) }
            return evAdresi
        }
        await baglantiyiYokla()
        return evAdresi
    }

    // MARK: - Mac kisayolu (⌥Boşluk)

    private var kisayolBasili = false

    /// Kisayol basili tutulunca dinler, birakinca yollar; kisa basis
    /// dokunus sayilir (bir daha basinca yollanir). Dusunurken yok sayilir.
    func kisayol(basildi: Bool) {
        if basildi {
            guard !kisayolBasili else { return }   // tus tekrari
            kisayolBasili = true
            self.basildi()
        } else {
            kisayolBasili = false
            birakildi()
        }
    }

    #if DEBUG
    /// Uctan uca denetim (mikrofonsuz): 1 sn 440 Hz, 48 kHz float stereo,
    /// 4800 karelik parcalarla gercek donusturucuden gecer ve gercek
    /// `POST /konus` olarak (`-evAdresi` ile verilen) sunucuya gider.
    func sentetikTur() {
        let k = SesKaydedici()
        let bicim = AVAudioFormat(standardFormatWithSampleRate: 48_000, channels: 2)!
        do { try k.hazirla(kaynak: bicim) } catch { print("SENTETIK donusturucu yok: \(error)"); return }
        var faz = 0.0
        for _ in 0..<10 {
            let a = AVAudioPCMBuffer(pcmFormat: bicim, frameCapacity: 4800)!
            a.frameLength = 4800
            for i in 0..<4800 {
                let o = Float(0.5 * sin(faz + 2 * .pi * 440 * Double(i) / 48_000))
                a.floatChannelData![0][i] = o
                a.floatChannelData![1][i] = o
            }
            faz += 2 * .pi * 440 * 4800 / 48_000
            k.ekle(a)
        }
        let ornekler = k.durdur()
        let tepe = ornekler.map { abs(Int($0)) }.max() ?? 0
        print("SENTETIK ornek=\(ornekler.count) sessizOlmayan=\(ornekler.filter { abs(Int($0)) > 100 }.count) tepe=\(tepe)")
        akis.basla()
        yolla(ornekler)
    }

    /// Gorsel denetim: `HAALAND_KONUS_ONIZLEME=dinliyor|dusunuyor|cevap|soru`
    /// ile acilinca ekran o halde baslar (mikrofon / ag kullanilmaz).
    func onizle(_ ad: String) {
        let gecmis = [("Salon ışığını kıs", "Salon ışığını yüzde otuza indirdim."),
                      ("Yatak odası klimasını 22 dereceye ayarla", "Yatak odası kliması 22 derecede, soğutuyor.")]
        for (d, c) in gecmis {
            akis.basla()
            if let n = akis.gonder() { akis.cevapGeldi(KonusCevabi(durum: .tamam, duyulan: d, cevap: c), nesil: n) }
        }
        switch ad {
        case "dinliyor":
            akis.basla()
            seviyeler = (0..<20).map { i in [0.0, 0.07, 0.22, 0.44, 0.30, 0.63, 0.89, 0.56, 0.37, 0.70][i % 10] }
            kayitBaslangici = Date().addingTimeInterval(-4)
        case "dusunuyor":
            akis.basla()
            _ = akis.gonder()
        case "cevap", "soru":
            akis.basla()
            let degisen = Self.onizlemeDegisenleri()
            if let n = akis.gonder() {
                if !degisen.isEmpty {
                    // T3iKapanis / LACevap'taki ornek
                    akis.cevapGeldi(KonusCevabi(durum: .tamam, duyulan: "Tavan ışığını yüzde seksene çıkar",
                                                cevap: "Tavan ışığı yüzde seksende.", degisen: degisen), nesil: n)
                } else {
                    akis.cevapGeldi(KonusCevabi(durum: .tamam, duyulan: "Salon ışığını aç",
                                                cevap: ad == "soru" ? "Hangi ışığı?" : "Salon ışığını açtım, yüzde seksende.",
                                                devam: ad == "soru"), nesil: n)
                }
            }
            if case .cevap(let tur) = akis.hal {
                // panel ilk cizimini yapsin diye biraz sonra
                Task {
                    try? await Task.sleep(for: .seconds(2.5))
                    self.vurguIste(tur)
                }
            }
        default:
            akis.basla()
            akis.vazgec()
        }
    }

    /// `HAALAND_DEGISEN="kimlik:tur:ozet;..."` (ornek "salon_isik:isik:%80").
    static func onizlemeDegisenleri() -> [DegisenCihaz] {
        guard let ham = ProcessInfo.processInfo.environment["HAALAND_DEGISEN"] else { return [] }
        return ham.split(separator: ";").compactMap { parca in
            let p = parca.split(separator: ":", maxSplits: 2).map(String.init)
            guard p.count == 3 else { return nil }
            return DegisenCihaz(kimlik: p[0], ad: p[0], tur: p[1], ozet: p[2])
        }
    }
    #endif

    // MARK: - ic

    private func kaydiBaslat() {
        switch AVAudioApplication.shared.recordPermission {
        case .granted:
            break
        case .denied:
            akis.sorunOldu(KonusSorunu(.mikrofonIzni))
            return
        default:
            // Ilk kez: izin sorulur; kayit kendiliginden baslamaz, kullanici
            // izinden sonra yeniden basar.
            Task {
                let izin = await AVAudioApplication.requestRecordPermission()
                if !izin { self.akis.sorunOldu(KonusSorunu(.mikrofonIzni)) }
            }
            return
        }

        calici.unut()
        do {
            try sesOturumunuKayitIcinAc()
            try kaydedici.baslat()
        } catch {
            sesOturumunuBirak()
            akis.sorunOldu(KonusSorunu(.kayit))
            return
        }
        akis.basla()
        seviyeler = []
        kayitBaslangici = Date()
        sureGorevi = Task { [weak self] in
            try? await Task.sleep(for: .seconds(Wav.enUzunSn))
            guard !Task.isCancelled else { return }
            self?.gonder()
        }
    }

    private func adresGeldi(_ adres: URL?) {
        baglanti = EvBaglantisi(adres, adresler: adresler)
        evAdresi = adres
    }

    private func kayitBitti() {
        kayitBaslangici = nil
        basisZamani = nil
    }

    private func seviyeEkle(_ seviye: Double, sure: TimeInterval) {
        guard akis.dinliyor else { return }
        #if os(iOS)
        if elleriSerbest, case .bitir(let sebep) = bekci.ekle(seviye: seviye, sure: sure) {
            KonusIzi.kayit.info("kontrol: kayit bitti sebep=\(String(describing: sebep), privacy: .public) sure=\(self.bekci.gecen)")
            switch sebep {
            case .sustu, .sure:
                dokun(.light)
                gonder()
            case .sesYok:
                sesGelmedi()
            }
            return
        }
        #else
        _ = sure
        #endif
        bekleyenSeviye = max(bekleyenSeviye, seviye)
        let simdi = Date()
        guard simdi.timeIntervalSince(sonSeviyeZamani) >= 0.11 else { return }
        sonSeviyeZamani = simdi
        seviyeler.append(bekleyenSeviye)
        bekleyenSeviye = 0
        if seviyeler.count > Self.olcerCubugu { seviyeler.removeFirst(seviyeler.count - Self.olcerCubugu) }
    }

    private func cevapGeldi(_ cevap: KonusCevabi, nesil: Int) {
        guard case .dusunuyor = akis.hal else { return }   // vazgecilmis tur
        akis.cevapGeldi(cevap, nesil: nesil)
        guard case .cevap(let tur) = akis.hal else { return }   // eskimis tur
        Task { adresGeldi(await secici.adres()) }
        vurguIste(tur)
        #if os(iOS)
        let elleriSerbestti = elleriSerbest
        elleriSerbest = false
        canli.cevapGeldi(tur)
        // Uygulama icinden baslayan tur arka planda ses calmaz: yuklenir,
        // uygulamaya donunce "Tekrar dinle". Eylem Dugmesiyle baslayan tur
        // calar (ses oturumu kayittan beri acik; UIBackgroundModes audio).
        if UIApplication.shared.applicationState != .active, !elleriSerbestti {
            if let ses = cevap.ses { calici.yukle(ses) }
            sesOturumunuBirak()
            return
        }
        #else
        _ = tur
        #endif
        if let ses = cevap.ses, calici.cal(ses) { return }
        sesOturumunuBirak()
    }

    private func vurguIste(_ tur: KonusTuru) {
        let kimlikler = tur.degisen.vurgulanacaklar
        guard !kimlikler.isEmpty else { return }
        vurguIstegi = VurguIstegi(tur: tur.id, kimlikler: kimlikler, zaman: tur.zaman)
    }

    private func hataGeldi(_ hata: Error, nesil: Int) {
        guard case .dusunuyor = akis.hal else { return }
        elleriSerbest = false
        akis.hataGeldi(hata, nesil: nesil)
        guard case .sorun(let s) = akis.hal else { return }   // eskimis tur
        if s.baglantiYok { adresGeldi(nil) }
        #if os(iOS)
        canli.sorunOldu(s)
        #endif
        sesOturumunuBirak()
    }

    // MARK: - iOS ses oturumu

    /// Kayit ve hemen ardindan cevabin calinmasi icin tek kategori:
    /// playAndRecord + hoparlor (yoksa cevap ahizeden kisik gelir).
    /// `karisik`: baska uygulamanin sesini kesmeden (arka planda ozel oturum
    /// reddedilirse Eylem Dugmesi yolu bunu dener).
    private func sesOturumunuKayitIcinAc(karisik: Bool = false) throws {
        #if os(iOS)
        let oturum = AVAudioSession.sharedInstance()
        var secenekler: AVAudioSession.CategoryOptions = [.defaultToSpeaker, .allowBluetoothHFP]
        if karisik { secenekler.insert(.mixWithOthers) }
        try oturum.setCategory(.playAndRecord, mode: .default, options: secenekler)
        try oturum.setActive(true)
        #else
        _ = karisik
        #endif
    }

    /// Kayit da calma da bitti: baska uygulamalarin sesi geri gelsin.
    private func sesOturumunuBirak() {
        #if os(iOS)
        guard !kaydedici.calisiyor, !calici.caliyor else { return }
        if case .dusunuyor = akis.hal { return }
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        #endif
    }
}
