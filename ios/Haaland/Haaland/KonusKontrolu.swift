#if os(iOS)
import AppIntents
import Foundation

// Eylem Dugmesi / Denetim Merkezi / kilit ekrani "Konuş" kontrolunun
// niyetleri. Bu dosya HEM uygulamaya HEM "HaalandCanliEtkinlik" uzantisina
// derlenir (project.pbxproj: "Exceptions for Haaland folder in
// HaalandCanliEtkinlik target"): sistem bir kontrolu ve Canli Etkinlik
// dugmesini yalniz iki hedefte de bulunan niyetle eslestirir.
//
// Niyet uygulamanin surecinde calisir (LiveActivityIntent: "the system
// launches your app process without opening the app"): mikrofon ve ag
// yalniz orada var. Uzantida `HAALAND_UZANTI` tanimli; oraya dusen bir
// cagri kayit yapiyormus gibi yapmaz, hata doner.
//
// Siri / Kestirmeler cumlesi YOK (AppShortcutsProvider eklenmez); niyetler
// Kestirmeler uygulamasinda da listelenmez. Tek giris kontrol.

/// Eylem Dugmesi: dinlemiyorsa eller serbest kayit baslar (ada "Dinliyor"),
/// dinliyorsa kaydi bitirip yollar, cevap bekleniyorsa bir sey yapmaz.
/// Telefon kilitliyken de calisir (`authenticationPolicy: .alwaysAllowed`).
struct KonusKontrolNiyeti: AudioRecordingIntent, LiveActivityIntent {
    static let title: LocalizedStringResource = "Haaland’la konuş"
    static let description = IntentDescription("Basınca dinler; susunca söylediğini eve yollar.")
    static let authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed
    static let supportedModes: IntentModes = .background
    static let isDiscoverable = false

    init() {}

    @MainActor
    func perform() async throws -> some IntentResult {
        try await KonusKontrolKoprusu.calistir(.bas)
        return .result()
    }
}

/// Canli Etkinlik'teki "Gönder": eller serbest kaydi beklemeden yollar.
struct KonusuGonderNiyeti: LiveActivityIntent {
    static let title: LocalizedStringResource = "Gönder"
    static let authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed
    static let supportedModes: IntentModes = .background
    static let isDiscoverable = false

    init() {}

    @MainActor
    func perform() async throws -> some IntentResult {
        try await KonusKontrolKoprusu.calistir(.gonder)
        return .result()
    }
}

/// Niyetin sistemin gosterebilecegi hatalari (ada gosterilemediyse).
enum KonusKontrolHatasi: Error, CustomLocalizedStringResourceConvertible {
    case uygulamaDisinda
    case mikrofonIzni(reddedildi: Bool)
    case mikrofonAcilmadi
    /// Canli Etkinlik baslamadi (kapali ya da telefon izin vermedi).
    case adaYok
    /// Ev sunucusunun adresi hic yazilmamis.
    case adresYok

    var localizedStringResource: LocalizedStringResource {
        switch self {
        case .uygulamaDisinda: "Haaland açılamadı. Uygulamayı açıp oradan konuş."
        case .mikrofonIzni(let reddedildi):
            reddedildi ? "Mikrofon izni yok. Ayarlar’dan Haaland’a mikrofon izni ver."
                       : "Mikrofon izni yok. Uygulamayı bir kez açıp mikrofon izni ver."
        case .mikrofonAcilmadi: "Mikrofon açılmadı. Haaland’ı açıp oradan konuş."
        case .adaYok: "Haaland adada görünemedi. Ayarlar › Haaland › Canlı Etkinlikler açık mı? Ya da uygulamayı açıp oradan konuş."
        case .adresYok: "Ev sunucusunun adresi yok. Haaland’ı açıp Ayarlar’dan yaz."
        }
    }
}

enum KonusKontrolKoprusu {
    enum Eylem { case bas, gonder }

    @MainActor
    static func calistir(_ eylem: Eylem) async throws {
        #if HAALAND_UZANTI
        throw KonusKontrolHatasi.uygulamaDisinda
        #else
        switch eylem {
        case .bas: try await KonusDenetcisi.paylasilan.kontrolBasildi()
        case .gonder: KonusDenetcisi.paylasilan.kontrolGonder()
        }
        #endif
    }
}
#endif
