import Foundation
import Observation
import HaalandCore

/// Ev sunucusunun (ev/sunucu.py) kullanicinin yazdigi adresleri.
/// UserDefaults'a yazar; ikisi de bos baslar (ilk acilis: Ayarlar sorar).
///
/// `EvAdresSecici` once ev agi adresini kisa bir yoklamayla dener, cevap
/// yoksa uzak (Tailscale) adrese duser. Yalniz biri yazildiysa yalniz o.
@Observable
final class Ayarlar {
    /// Ev agindaki adres, orn. `http://192.168.1.50:8757`.
    var evAgiAdresi: String {
        didSet { UserDefaults.standard.set(evAgiAdresi, forKey: Self.evAgiAnahtari) }
    }
    /// Disaridan (Tailscale) adres, orn. `http://100.64.0.2:8757`. Istege bagli.
    var uzakAdres: String {
        didSet { UserDefaults.standard.set(uzakAdres, forKey: Self.uzakAnahtari) }
    }

    /// Ev agi adresinin anahtari. DEBUG denetimlerinde uygulama
    /// `-evAdresi http://…` baslatma argumaniyla da acilabilir.
    static let evAgiAnahtari = "evAdresi"
    static let uzakAnahtari = "uzakAdres"

    init() {
        let v = UserDefaults.standard
        evAgiAdresi = v.string(forKey: Self.evAgiAnahtari) ?? ""
        uzakAdres = v.string(forKey: Self.uzakAnahtari) ?? ""
    }

    /// Depodaki adresler. Bu sinifin ornegi olmadan okunabilir (paylasilan
    /// konus denetcisi uygulamadan once kurulur; DEBUG ev teshisi).
    static func kayitliAdresler(_ depo: UserDefaults = .standard) -> EvAdresleri {
        EvAdresleri(evAgi: depo.string(forKey: evAgiAnahtari) ?? "",
                    uzak: depo.string(forKey: uzakAnahtari) ?? "")
    }

    /// Yazilan adreslerin gecerli olanlari (bos / bozuk yazi yok sayilir).
    var adresler: EvAdresleri {
        EvAdresleri(evAgi: evAgiAdresi, uzak: uzakAdres)
    }

    /// En az bir gecerli adres var.
    var kurulumTamam: Bool {
        !adresler.bos
    }
}
