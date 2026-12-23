#if os(macOS)
import Carbon.HIToolbox

/// Genel kisayol: ⌥Boşluk (her uygulamadayken). Carbon `RegisterEventHotKey`
/// sandbox'ta Erisilebilirlik izni istemeden calisir; basma ve birakma
/// ayri olaylar olarak gelir (basili tut konus).
@MainActor
final class KisayolTusu {
    static let ortak = KisayolTusu()

    private var kayit: EventHotKeyRef?
    private var isleyici: EventHandlerRef?
    fileprivate var olay: ((Bool) -> Void)?
    /// ⌥Boşluk alinabildi mi (baska uygulama aldiysa pencere ipucu gizlenir).
    private(set) var kayitli = false

    /// Kisayolu kaydeder. Baska bir uygulama ⌥Boşluk'u aldiysa false.
    @discardableResult
    func kaydet(_ olay: @escaping (_ basildi: Bool) -> Void) -> Bool {
        self.olay = olay
        guard kayit == nil else { return true }
        var turler = [
            EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed)),
            EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyReleased)),
        ]
        if isleyici == nil {
            let kurulum = InstallEventHandler(GetApplicationEventTarget(), kisayolGeriCagrisi,
                                              turler.count, &turler, nil, &isleyici)
            if kurulum != noErr { print("KISAYOL isleyici kurulamadi: \(kurulum)") }
        }
        let kimlik = EventHotKeyID(signature: OSType(0x4841_4C44), id: 1)   // 'HALD'
        let durum = RegisterEventHotKey(UInt32(kVK_Space), UInt32(optionKey), kimlik,
                                        GetApplicationEventTarget(), 0, &kayit)
        kayitli = durum == noErr && isleyici != nil
        print(kayitli ? "KISAYOL ⌥Boşluk kayitli" : "KISAYOL ⌥Boşluk alinamadi: \(durum)")
        return kayitli
    }
}

/// Carbon C geri cagrisi (yakalama yapamaz): olayi ortak ornege iletir.
/// Uygulama olay hedefinin olaylari ana is parcaciginda gelir.
private func kisayolGeriCagrisi(_: EventHandlerCallRef?, _ olay: EventRef?,
                                _: UnsafeMutableRawPointer?) -> OSStatus {
    guard let olay else { return OSStatus(eventNotHandledErr) }
    let basildi = GetEventKind(olay) == UInt32(kEventHotKeyPressed)
    MainActor.assumeIsolated {
        KisayolTusu.ortak.olay?(basildi)
    }
    return noErr
}
#endif
