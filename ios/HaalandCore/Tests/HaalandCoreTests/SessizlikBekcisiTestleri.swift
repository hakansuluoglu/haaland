import Testing
import Foundation
@testable import HaalandCore

/// Eller serbest kaydin (Eylem Dugmesi) ne zaman bitecegi: konustuktan sonra
/// susunca, hic konusulmazsa, 30 sn dolunca.
struct SessizlikBekcisiTestleri {
    /// Ses arabellegi boyu (48 kHz'de 2048 kare ~ 43 ms; burada yuvarlak).
    private let adim = 0.05
    private let sessiz = 0.05
    private let konusma = 0.65

    /// `sure` boyunca `seviye` verir; ilk `bitir` kararini ve o anki gecen sureyi doner.
    @discardableResult
    private func besle(_ b: inout SessizlikBekcisi, _ seviye: Double, _ sure: Double)
        -> (karar: SessizlikBekcisi.Karar, an: Double) {
        let adet = Int((sure / adim).rounded())
        for _ in 0..<adet {
            let k = b.ekle(seviye: seviye, sure: adim)
            if case .bitir = k { return (k, b.gecen) }
        }
        return (.devam, b.gecen)
    }

    @Test func konustuktanSonraSusunca12SaniyedeBiter() {
        var b = SessizlikBekcisi()
        let s1 = besle(&b, sessiz, 0.5)
        #expect(s1.karar == .devam)
        let s2 = besle(&b, konusma, 1.5)
        #expect(s2.karar == .devam)
        #expect(b.konustu)
        // 1,1 sn sessizlik yetmez.
        let s3 = besle(&b, sessiz, 1.1)
        #expect(s3.karar == .devam)
        let son = besle(&b, sessiz, 0.5)
        #expect(son.karar == .bitir(.sustu))
        // 0,5 + 1,5 + 1,2 = 3,2 sn
        #expect(abs(son.an - 3.2) < 0.06)
    }

    @Test func cumleArasiKisaDuraklamaKaydiKesmez() {
        var b = SessizlikBekcisi()
        besle(&b, sessiz, 0.4)
        besle(&b, konusma, 1.0)
        let s4 = besle(&b, sessiz, 0.9)
        #expect(s4.karar == .devam)
        let s5 = besle(&b, konusma, 1.0)
        #expect(s5.karar == .devam)
        let s6 = besle(&b, sessiz, 2)
        #expect(s6.karar == .bitir(.sustu))
    }

    @Test func hicKonusulmazsaBesSaniyedeSesYok() {
        var b = SessizlikBekcisi()
        let s7 = besle(&b, sessiz, 4.9)
        #expect(s7.karar == .devam)
        let son = besle(&b, sessiz, 1)
        #expect(son.karar == .bitir(.sesYok))
        #expect(abs(son.an - SessizlikBekcisi.ilkSesBeklemesi) < 0.06)
        #expect(!b.konustu)
    }

    @Test func tekTikirtiKonusmaSayilmaz() {
        var b = SessizlikBekcisi()
        besle(&b, sessiz, 1)
        besle(&b, 0.95, 0.05)   // dugme / dokunma sesi
        besle(&b, sessiz, 0.5)
        besle(&b, 0.95, 0.1)
        #expect(!b.konustu)
        let s8 = besle(&b, sessiz, 5)
        #expect(s8.karar == .bitir(.sesYok))
    }

    @Test func gurultuluOdadaEsikTabanlaYukselir() {
        var b = SessizlikBekcisi()
        let ugultu = 0.45
        // Olcum: ugultu esigi gecemez, konusma sayilmaz.
        let s9 = besle(&b, ugultu, 1)
        #expect(s9.karar == .devam)
        #expect(b.esik > ugultu)
        #expect(!b.konustu)
        besle(&b, 0.85, 1.2)
        #expect(b.konustu)
        // Ugultuya donunce sessizlik sayilir.
        let s10 = besle(&b, ugultu, 2)
        #expect(s10.karar == .bitir(.sustu))
    }

    @Test func sessizOdadaEsikEnAzSinirda() {
        var b = SessizlikBekcisi()
        besle(&b, 0, 1)
        #expect(b.esik == SessizlikBekcisi.enAzEsik)
        // Hafif bir ses (fisilti degil, nefes) konusma sayilmaz.
        besle(&b, 0.2, 1)
        #expect(!b.konustu)
    }

    @Test func otuzSaniyeDolunca() {
        var b = SessizlikBekcisi()
        besle(&b, sessiz, 0.5)
        let son = besle(&b, konusma, 40)
        #expect(son.karar == .bitir(.sure))
        #expect(abs(son.an - Wav.enUzunSn) < 0.06)
    }

    @Test func bittiktenSonraKararDegismez() {
        var b = SessizlikBekcisi()
        besle(&b, sessiz, 6)
        let s11 = b.ekle(seviye: konusma, sure: adim)
        #expect(s11 == .bitir(.sesYok))
        let s12 = b.ekle(seviye: konusma, sure: adim)
        #expect(s12 == .bitir(.sesYok))
    }

    @Test func ilkAnlardakiTikirtiTabaniBozmaz() {
        var b = SessizlikBekcisi()
        // Eylem Dugmesine basis sesi ilk arabellekte.
        besle(&b, 0.9, 0.05)
        besle(&b, sessiz, 0.5)
        #expect(b.esik == SessizlikBekcisi.enAzEsik)
    }

    @Test func gecersizSeviyeSessizlikSayilir() {
        var b = SessizlikBekcisi()
        besle(&b, sessiz, 0.4)
        besle(&b, konusma, 1)
        let s13 = besle(&b, .nan, 1.3)
        #expect(s13.karar == .bitir(.sustu))
    }

    @Test func sesAkisiDurursaAnlasilir() {
        var b = SessizlikBekcisi()
        // Hic arabellek gelmedi: 2 sn'ye kadar bekle, sonra durdu.
        #expect(!b.akisDurdu(duvarSuresi: 1.5))
        #expect(b.akisDurdu(duvarSuresi: 2.5))
        besle(&b, sessiz, 0.4)
        besle(&b, konusma, 1.6)
        // Ses 2 sn, duvar saati 2,3 sn: akiyor.
        #expect(!b.akisDurdu(duvarSuresi: 2.3))
        // Uygulama askiya alindi / mikrofon kesildi: duvar saati ilerledi, ses yok.
        #expect(b.akisDurdu(duvarSuresi: 9))
    }
}
