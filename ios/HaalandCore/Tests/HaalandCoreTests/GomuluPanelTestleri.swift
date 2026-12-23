import Testing
import Foundation
@testable import HaalandCore

/// Uygulamaya gomulen ev panelinin adresi ve "bu baglanti panelin mi"
/// karari (Mac ana penceresi ve iPhone Ev sekmesi; ev/README.md
/// "Uygulama içinde").
struct GomuluPanelTestleri {
    @Test func gomuluAdresKoktePanelParametresiyle() {
        let u = { EvAdresi.gomuluPanel(URL(string: $0)!).absoluteString }
        #expect(u("http://192.168.1.50:8757") == "http://192.168.1.50:8757/?gomulu=1")
        #expect(u("http://192.168.1.50:8757/") == "http://192.168.1.50:8757/?gomulu=1")
        #expect(u("http://127.0.0.1:8780/ev") == "http://127.0.0.1:8780/ev/?gomulu=1")
        #expect(u("http://h:1/?x=2#y") == "http://h:1/?gomulu=1")
    }

    @Test func ayniKaynakSemaHostVeKapiyaBakar() {
        let taban = URL(string: "http://192.168.1.50:8757")!
        let a = { URL(string: $0)! }
        #expect(EvAdresi.ayniKaynak(a("http://192.168.1.50:8757/?gomulu=1"), taban))
        #expect(EvAdresi.ayniKaynak(a("http://192.168.1.50:8757/kamera/x"), taban))
        #expect(!EvAdresi.ayniKaynak(a("http://192.168.1.50:8758/"), taban))
        #expect(!EvAdresi.ayniKaynak(a("https://192.168.1.50:8757/"), taban))
        #expect(!EvAdresi.ayniKaynak(a("http://100.64.0.2:8757/"), taban))
        #expect(EvAdresi.ayniKaynak(a("http://ev.local/"), URL(string: "http://EV.local:80")!))
    }
}
