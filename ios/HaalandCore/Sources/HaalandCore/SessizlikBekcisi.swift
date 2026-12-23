import Foundation

/// Eller serbest kaydin (Eylem Dugmesi / "Konuş" kontrolu) ne zaman
/// bitecegine karar verir: cihazda, basit enerji olcumuyle.
///
///   - Konusma duyulduktan sonra `susmaSuresi` (1,2 sn) sessizlik: biter, yollanir.
///   - `ilkSesBeklemesi` (5 sn) icinde hic konusma yoksa: biter, YOLLANMAZ.
///   - `enUzun` (30 sn, `/konus` siniri) dolunca: biter, yollanir.
///
/// Girdi her ses arabelleginin seviyesi (`Wav.seviye`, 0...1) ve suresi
/// (kare sayisi / ornek hizi): duvar saati kullanilmaz, ana is parcacigi
/// gecikse de karar sesin kendi zamanina gore verilir.
///
/// Esik odanin ugultusuna uyar: ilk `olcumSuresi` (0,3 sn) icindeki en dusuk
/// seviye taban sayilir (basis sesi tabani bozmasin diye en dusugu), esik
/// tabanin `tabanPayi` ustu, en az `enAzEsik`. Konusma sayilmak icin esigin
/// ustunde toplam `konusmaSuresi` (0,2 sn) gerekir: tek tikirti sayilmaz.
public struct SessizlikBekcisi: Equatable, Sendable {
    public enum Sebep: Equatable, Sendable {
        /// Konustu, sonra sustu: yollanir.
        case sustu
        /// Hic konusma duyulmadi: yollanmaz.
        case sesYok
        /// `/konus`'un 30 sn siniri doldu: yollanir.
        case sure
    }

    public enum Karar: Equatable, Sendable {
        case devam
        case bitir(Sebep)
    }

    public static let susmaSuresi: TimeInterval = 1.2
    public static let ilkSesBeklemesi: TimeInterval = 5
    public static let enUzun: TimeInterval = Wav.enUzunSn
    public static let olcumSuresi: TimeInterval = 0.3
    public static let konusmaSuresi: TimeInterval = 0.2
    /// Sessiz odada esik (Wav.seviye olceginde; ~-38 dB).
    public static let enAzEsik = 0.3
    /// Esigin tabanin ne kadar ustunde oldugu (~8 dB).
    public static let tabanPayi = 0.2
    /// Cok gurultulu odada bile konusma esigi bunu gecmez.
    public static let enCokEsik = 0.85
    /// Sessizlik esigin bu kadar altinda baslar (titresim kaydi uzatmasin).
    public static let histerezis = 0.05

    /// Kaydin baslangicindan beri gecen ses suresi.
    public private(set) var gecen: TimeInterval = 0
    /// Konusma duyuldu mu.
    public private(set) var konustu = false
    /// Odanin ugultusu (olcum bitene dek nil).
    public private(set) var taban: Double?
    private var olcumEnDusuk = Double.infinity
    private var sesliSure: TimeInterval = 0
    private var sessizSure: TimeInterval = 0
    private var sonuc: Sebep?

    public init() {}

    /// Konusma esigi.
    public var esik: Double {
        min(Self.enCokEsik, max(Self.enAzEsik, (taban ?? 0) + Self.tabanPayi))
    }

    /// Ses akisi duvar saatinin bu kadar gerisinde kalirsa durmus sayilir.
    public static let akisPayi: TimeInterval = 2

    /// Mikrofon sesi gelmiyor mu: kayit baslayali `duvarSuresi` gecti ama
    /// gelen ses (`gecen`) `akisPayi`ndan fazla geride (hic arabellek
    /// gelmedi, arama / Siri kesti, uygulama askiya alindi). Boyle bir kayit
    /// eksik ya da bayattir: YOLLANMAZ.
    public func akisDurdu(duvarSuresi: TimeInterval) -> Bool {
        duvarSuresi - gecen > Self.akisPayi
    }

    /// Bir ses arabellegi geldi. Bir kez `bitir` dedikten sonra hep ayni karari doner.
    public mutating func ekle(seviye hamSeviye: Double, sure: TimeInterval) -> Karar {
        if let sonuc { return .bitir(sonuc) }
        let seviye = hamSeviye.isFinite ? min(max(hamSeviye, 0), 1) : 0
        let adim = max(0, sure)
        gecen += adim

        if taban == nil {
            olcumEnDusuk = min(olcumEnDusuk, seviye)
            if gecen >= Self.olcumSuresi - 1e-9 { taban = olcumEnDusuk }
        } else {
            dinle(seviye, adim)
        }

        if gecen >= Self.enUzun - 1e-9 {
            return bitir(konustu ? .sure : .sesYok)
        }
        if konustu, sessizSure >= Self.susmaSuresi - 1e-9 { return bitir(.sustu) }
        if !konustu, gecen >= Self.ilkSesBeklemesi - 1e-9 { return bitir(.sesYok) }
        return .devam
    }

    private mutating func dinle(_ seviye: Double, _ adim: TimeInterval) {
        let esik = self.esik
        if seviye >= esik {
            sesliSure += adim
            if sesliSure >= Self.konusmaSuresi - 1e-9 { konustu = true }
            sessizSure = 0
        } else {
            // Duraklama konusma birikimini yavas azaltir (heceler arasi bosluk).
            sesliSure = max(0, sesliSure - adim / 2)
            if seviye < esik - Self.histerezis {
                sessizSure += adim
                tabaniGuncelle(seviye, adim)
            } else {
                sessizSure = 0
            }
        }
    }

    /// Taban daha sessize hemen iner, ugultu artarsa yavas (~2 sn) cikar.
    /// Konusma sirasinda guncellenmez.
    private mutating func tabaniGuncelle(_ seviye: Double, _ adim: TimeInterval) {
        guard let t = taban else { return }
        taban = seviye < t ? seviye : t + (seviye - t) * min(1, adim / 2)
    }

    private mutating func bitir(_ sebep: Sebep) -> Karar {
        sonuc = sebep
        return .bitir(sebep)
    }
}
