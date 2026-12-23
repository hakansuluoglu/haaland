#if os(iOS)
import Foundation
import UIKit
import ActivityKit
import os
import HaalandCore

/// Bir `/konus` turunun uygulama disindaki yuzu: Canli Etkinlik (ada + kilit
/// ekrani) ve uygulama arka plana gecince turun bitmesi icin istenen ek sure.
///
/// Arka plan karari (tur ev komutu calistirir, IKI KEZ GITMEMELI):
/// `URLSessionConfiguration.background` KULLANILMAZ. Apple belgesi
/// (`timeoutIntervalForRequest`): "Any upload or download tasks created by a
/// background session are automatically retried if the original request
/// fails due to a timeout" — sistem ayni kaydi yeniden yollayabilir; ustelik
/// arka plan oturumlari baglanti gelene dek bekler, isi ayri bir surec
/// yurutur. Bunun yerine bugunku on plan istegi `beginBackgroundTask` ile
/// ~30 sn korunur (turlarin cogu 15 sn'nin altinda). Sure biterse istek
/// oldugu gibi birakilir (iptal edilip yeniden YOLLANMAZ); etkinlik "Cevabı
/// görmek için aç" der. Uygulama uyaninca istek ya cevaplanir ya
/// `yaridaKaldi` olur ("Söylediğini yapmış olabilir").
///
/// Biten etkinlik adadan hemen kalkar (kilit ekraninda kalir). Bu yuzden
/// cevap arka planda gelince etkinlik once GUNCELLENIR, kalan ek sure kadar
/// adada durur, sonra biter ve birkac dakika kilit ekraninda kalir.
///
/// Eller serbest kayit (Eylem Dugmesi / "Konuş" kontrolu): etkinlik KAYITTAN
/// ONCE, niyetin `perform()`u icinde "Dinliyor" ile baslar (Apple:
/// AudioRecordingIntent kayit basladiginda Canli Etkinlik baslatmali, yoksa
/// kayit durur). Tur boyunca AYNI etkinlik guncellenir (dinliyor →
/// dusunuyor → cevap): `perform()` dondukten sonra arka planda yeni
/// etkinlik istemek reddedilebilir.
@MainActor
final class CanliEtkinlikYoneticisi {
    /// Arka planda cevap beklemenin ust siniri: sistemin ~30 sn'sinden once
    /// etkinligi duzgunce kapatmaya yetecek pay birakir.
    static let arkaPlanSiniri: TimeInterval = 25
    /// Arka planda gelen cevabin adada kalma ust siniri (ek sure izin verdikce).
    static let adadaKalma: TimeInterval = 20
    /// Sistemin ek suresi bitmeden birakmak icin pay.
    static let pay: TimeInterval = 4

    /// Suren turun etkinligi (kimlik; `Activity` Sendable degil, kimlikle aranir).
    private var etkinlik: String?
    /// Suren turun ek sure kimligi.
    private var arkaPlanGorevi: UIBackgroundTaskIdentifier = .invalid
    /// Acik ek sureler (sistem sure doldu derse yine de kapatilir).
    private var acikGorevler: Set<UIBackgroundTaskIdentifier> = []
    /// Arka planda cevap bekleme siniri.
    private var sureGorevi: Task<Void, Never>?
    /// Cevabi adada tutup sonra bitiren gorev; one gelince erken uyandirilir.
    private var bitisGorevi: Task<Void, Never>?
    private var gozlemciler: [NSObjectProtocol] = []
    /// Tur suruyor (istek yolda).
    private var turSuruyor = false
    /// Eller serbest kaydin etkinligi (dinlerken; yollaninca `etkinlik` olur).
    private var dinlemeEtkinligi: String?
    /// Eller serbest kayit surerken tutulan ek sure (kayit asil olarak
    /// `UIBackgroundModes audio` ile surer; bu yedek).
    private var dinlemeGorevi: UIBackgroundTaskIdentifier = .invalid

    init() {
        // Onceki surecin (kapatilan uygulama) yarim kalan etkinlikleri. Kimlikler
        // SIMDI alinir: Eylem Dugmesi uygulamayi soguk baslattiysa az sonra
        // istenecek "Dinliyor" etkinligi bu temizlige takilmasin.
        let eskiler = Activity<KonusEtkinligi>.activities.map(\.id)
        Task { for e in eskiler { await Self.sonlandir(e, icerik: nil, politika: .immediate) } }
        let m = NotificationCenter.default
        gozlemciler.append(m.addObserver(forName: UIApplication.didEnterBackgroundNotification,
                                         object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated { self?.arkaPlanaGecti() }
        })
        gozlemciler.append(m.addObserver(forName: UIApplication.willEnterForegroundNotification,
                                         object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated { self?.onePlanaGeldi() }
        })
    }

    private var onPlanda: Bool { UIApplication.shared.applicationState == .active }

    // MARK: - tur

    /// Kayit yollandi: etkinlik "Bir saniye…" ile baslar, ek sure istenir.
    /// Eller serbest kayitta "Dinliyor" etkinligi "Bir saniye…"ye doner.
    func turBasladi(_ baslangic: Date = Date()) {
        if let d = dinlemeEtkinligi {
            dinlemeEtkinligi = nil
            sureGorevi?.cancel()
            sureGorevi = nil
            bitisGorevi?.cancel()
            turSuruyor = true
            // Yeni ek sure, eskisi birakilmadan alinir: arada askiya alinmasin.
            let eski = dinlemeGorevi
            dinlemeGorevi = .invalid
            arkaPlanGorevi = ekSureIste()
            ekSureyiBirak(eski)
            etkinlik = d
            let icerik = ActivityContent(
                state: KonusEtkinligi.dusunuyor(baslangic: baslangic),
                staleDate: baslangic.addingTimeInterval(KonusEtkinligi.dusunmeBayatlamasi))
            Task { await Self.guncelle(d, icerik: icerik) }
            // Uygulama zaten arkada: arka plana gecis bildirimi gelmeyecek.
            if !onPlanda { arkaPlanSiniriniKur() }
            return
        }
        eskiyiBitir()
        turSuruyor = true
        arkaPlanGorevi = ekSureIste()
        guard ActivityAuthorizationInfo().areActivitiesEnabled else { return }
        let icerik = ActivityContent(
            state: KonusEtkinligi.dusunuyor(baslangic: baslangic),
            staleDate: baslangic.addingTimeInterval(KonusEtkinligi.dusunmeBayatlamasi))
        do {
            etkinlik = try Activity.request(attributes: KonusEtkinligi(baslangic: baslangic),
                                            content: icerik, pushType: nil).id
        } catch {
            #if DEBUG
            print("CANLI etkinlik baslamadi: \(error)")
            #endif
        }
    }

    /// Cevap geldi. Ondeyse cevap zaten kartta: etkinlik biter, kilit
    /// ekraninda kisa kalir. Arkadaysa once adada gosterilir.
    func cevapGeldi(_ tur: KonusTuru) {
        let durum = KonusEtkinligi.cevap(tur)
        if onPlanda {
            bitir(durum, kalma: 15)
        } else {
            adadaGosterSonraBitir(durum, kalma: KonusEtkinligi.cevapKalmaSuresi)
        }
    }

    /// Tur sorunla bitti. Ondeyse kart gosterir, etkinlik hemen kalkar.
    func sorunOldu(_ sorun: KonusSorunu) {
        if onPlanda {
            bitir(nil, kalma: 0)
        } else {
            adadaGosterSonraBitir(KonusEtkinligi.sorun(sorun, zaman: Date()),
                                  kalma: KonusEtkinligi.sorunKalmaSuresi)
        }
    }

    /// Dusunurken vazgecildi: etkinlik hemen kalkar.
    func vazgecildi() {
        bitir(nil, kalma: 0)
    }

    // MARK: - eller serbest kayit (Eylem Dugmesi)

    /// Kayittan ONCE: "Dinliyor" etkinligi baslar, yedek ek sure alinir.
    /// Etkinlik baslamadiysa false (kayit yine denenir; Apple'a gore arka
    /// planda etkinliksiz kayit durur).
    @discardableResult
    func dinlemeBasladi(_ baslangic: Date) -> Bool {
        eskiyiBitir()
        let eskiGorev = dinlemeGorevi
        dinlemeGorevi = ekSureIste()
        ekSureyiBirak(eskiGorev)
        if let d = dinlemeEtkinligi {
            dinlemeEtkinligi = nil
            Task { await Self.sonlandir(d, icerik: nil, politika: .immediate) }
        }
        guard ActivityAuthorizationInfo().areActivitiesEnabled else {
            KonusIzi.kayit.error("canli: etkinlikler kapali")
            return false
        }
        do {
            let e = try Activity.request(
                attributes: KonusEtkinligi(baslangic: baslangic),
                content: ActivityContent(state: KonusEtkinligi.dinliyor(baslangic: baslangic), staleDate: nil),
                pushType: nil)
            dinlemeEtkinligi = e.id
            return true
        } catch {
            KonusIzi.kayit.error("canli: dinliyor etkinligi baslamadi: \(String(describing: error), privacy: .public)")
            return false
        }
    }

    /// Eller serbest kayit yollanmadan bitti. `durum` nil: etkinlik hemen
    /// kalkar (vazgecildi). Degilse durum ("Seni duyamadım", "Mikrofon
    /// açılmadı") adada gosterilir, sonra kalkar. Gosterildiyse true.
    @discardableResult
    func dinlemeBitti(_ durum: KonusEtkinligi.Durum?) -> Bool {
        let gorev = dinlemeGorevi
        dinlemeGorevi = .invalid
        guard let d = dinlemeEtkinligi else {
            defer { ekSureyiBirak(gorev) }
            return durum.map(uyariGoster) ?? false
        }
        dinlemeEtkinligi = nil
        guard let durum else {
            Task { [weak self] in
                await Self.sonlandir(d, icerik: nil, politika: .immediate)
                self?.ekSureyiBirak(gorev)
            }
            return true
        }
        etkinlik = d
        arkaPlanGorevi = gorev
        adadaGosterSonraBitir(durum, kalma: KonusEtkinligi.sorunKalmaSuresi)
        return true
    }

    /// Kayit hic baslamadan biten kontrol basisi (mikrofon izni yok): durum
    /// kisa bir etkinlikle gosterilir. Etkinlik baslamadiysa false.
    @discardableResult
    func uyariGoster(_ durum: KonusEtkinligi.Durum) -> Bool {
        eskiyiBitir()
        guard ActivityAuthorizationInfo().areActivitiesEnabled else { return false }
        let gorev = ekSureIste()
        do {
            etkinlik = try Activity.request(attributes: KonusEtkinligi(baslangic: durum.zaman),
                                            content: ActivityContent(state: durum, staleDate: nil),
                                            pushType: nil).id
        } catch {
            KonusIzi.kayit.error("canli: uyari etkinligi baslamadi: \(String(describing: error), privacy: .public)")
            ekSureyiBirak(gorev)
            return false
        }
        arkaPlanGorevi = gorev
        adadaGosterSonraBitir(durum, kalma: KonusEtkinligi.sorunKalmaSuresi)
        return true
    }

    #if DEBUG
    /// Gorsel denetim (`HAALAND_CANLI_ONIZLEME`): etkinlik verilen durumda
    /// baslar ve oyle kalir.
    func onizle(_ durum: KonusEtkinligi.Durum) {
        eskiyiBitir()
        do {
            dinlemeEtkinligi = try Activity.request(attributes: KonusEtkinligi(baslangic: durum.zaman),
                                                    content: ActivityContent(state: durum, staleDate: nil),
                                                    pushType: nil).id
        } catch {
            print("CANLI onizleme baslamadi: \(error)")
        }
    }
    #endif

    // MARK: - arka plan

    private func ekSureIste() -> UIBackgroundTaskIdentifier {
        var kimlik = UIBackgroundTaskIdentifier.invalid
        kimlik = UIApplication.shared.beginBackgroundTask(withName: "konus-turu") { [weak self] in
            // Sistem suresi bitti (kendi sinirimiz once dolmaliydi): hemen birak.
            MainActor.assumeIsolated {
                guard let self else { return }
                if self.turSuruyor, self.arkaPlanGorevi == kimlik { self.sureDoldu() }
                self.ekSureyiBirak(kimlik)
            }
        }
        if kimlik != .invalid { acikGorevler.insert(kimlik) }
        return kimlik
    }

    /// Ek sureyi birakir (iki kez cagrilmasi zararsiz).
    private func ekSureyiBirak(_ kimlik: UIBackgroundTaskIdentifier) {
        guard acikGorevler.remove(kimlik) != nil else { return }
        UIApplication.shared.endBackgroundTask(kimlik)
    }

    private func arkaPlanaGecti() {
        guard turSuruyor else { return }
        arkaPlanSiniriniKur()
    }

    private func arkaPlanSiniriniKur() {
        sureGorevi?.cancel()
        let kalan = UIApplication.shared.backgroundTimeRemaining
        let sinir = max(1, min(Self.arkaPlanSiniri, kalan - Self.pay))
        sureGorevi = Task { [weak self] in
            try? await Task.sleep(for: .seconds(sinir))
            guard !Task.isCancelled else { return }
            self?.sureDoldu()
        }
    }

    private func onePlanaGeldi() {
        sureGorevi?.cancel()
        sureGorevi = nil
        // Eller serbest kayit suruyor: etkinlik kayit boyunca kalir.
        guard !turSuruyor, dinlemeEtkinligi == nil else { return }
        // Uygulama acildi: cevap / "aç" artik uygulamada gorunur. Adada
        // bekleyen ve kilit ekraninda kalan etkinlikler hemen kalkar.
        bitisGorevi?.cancel()
        Task { await Self.sonlandir(nil, icerik: nil, politika: .immediate) }
    }

    /// Arka planda cevap yetismedi. Istek IPTAL EDILMEZ ve yeniden yollanmaz;
    /// yalniz etkinlik "aç" der ve ek sure birakilir.
    private func sureDoldu() {
        guard turSuruyor else { return }
        bitir(KonusEtkinligi.acGerek(zaman: Date()), kalma: KonusEtkinligi.cevapKalmaSuresi)
    }

    // MARK: - ic

    /// Etkinligi gunceller, kalan ek sure kadar adada tutar, sonra bitirir.
    private func adadaGosterSonraBitir(_ durum: KonusEtkinligi.Durum, kalma: TimeInterval) {
        turSuruyor = false
        sureGorevi?.cancel()
        sureGorevi = nil
        let e = etkinlik
        let gorev = arkaPlanGorevi
        etkinlik = nil
        arkaPlanGorevi = .invalid
        guard let e else { return ekSureyiBirak(gorev) }
        let bekleme = max(0, min(Self.adadaKalma, UIApplication.shared.backgroundTimeRemaining - Self.pay))
        let icerik = ActivityContent(state: durum, staleDate: nil)
        bitisGorevi?.cancel()
        bitisGorevi = Task { [weak self] in
            await Self.guncelle(e, icerik: icerik)
            // One gelinirse ya da yeni tur baslarsa erken uyanir ve hemen kalkar.
            try? await Task.sleep(for: .seconds(bekleme))
            let politika: ActivityUIDismissalPolicy = Task.isCancelled
                ? .immediate : .after(Date().addingTimeInterval(kalma))
            await Self.sonlandir(e, icerik: icerik, politika: politika)
            self?.ekSureyiBirak(gorev)
        }
    }

    private func bitir(_ durum: KonusEtkinligi.Durum?, kalma: TimeInterval) {
        turSuruyor = false
        sureGorevi?.cancel()
        sureGorevi = nil
        let e = etkinlik
        let gorev = arkaPlanGorevi
        etkinlik = nil
        arkaPlanGorevi = .invalid
        Task { [weak self] in
            if let e {
                let icerik = durum.map { ActivityContent(state: $0, staleDate: nil) }
                await Self.sonlandir(e, icerik: icerik,
                                     politika: kalma <= 0 ? .immediate : .after(Date().addingTimeInterval(kalma)))
            }
            // Etkinlik guncellendikten SONRA ek sure birakilir: arka planda
            // etkinlik yazilmadan uygulama askiya alinmasin.
            self?.ekSureyiBirak(gorev)
        }
    }

    /// Yeni tur: onceki tur(lar)in etkinligi hemen kalkar (tek etkinlik).
    private func eskiyiBitir() {
        turSuruyor = false
        sureGorevi?.cancel()
        sureGorevi = nil
        bitisGorevi?.cancel()
        let eskiler = Activity<KonusEtkinligi>.activities.map(\.id).filter { $0 != dinlemeEtkinligi }
        etkinlik = nil
        let gorev = arkaPlanGorevi
        arkaPlanGorevi = .invalid
        ekSureyiBirak(gorev)
        Task {
            for e in eskiler { await Self.sonlandir(e, icerik: nil, politika: .immediate) }
        }
    }

    nonisolated private static func guncelle(_ kimlik: String,
                                             icerik: ActivityContent<KonusEtkinligi.ContentState>) async {
        for e in Activity<KonusEtkinligi>.activities where e.id == kimlik {
            await e.update(icerik)
        }
    }

    /// Kimligi verilen (nil: butun) Haaland etkinliklerini kapatir.
    nonisolated private static func sonlandir(_ kimlik: String?,
                                              icerik: ActivityContent<KonusEtkinligi.ContentState>?,
                                              politika: ActivityUIDismissalPolicy) async {
        for e in Activity<KonusEtkinligi>.activities where kimlik == nil || e.id == kimlik {
            await e.end(icerik, dismissalPolicy: politika)
        }
    }
}
#endif
