#if os(iOS)
import SwiftUI
import HaalandCore

/// Geçmiş sekmesi: Konuş ekraninin parcalari (KonusGorunumu.swift) ama
/// konus dugmesi artik sekme cubugunda, canli geri bildirim adadaki kartta.
/// Ustte baglanti hapi ve kahve makinesi hapi (sag ust), sonra
/// logo + durum, altta konusma gecmisi (en yenisi altta, buyuk).
struct GecmisGorunumu: View {
    @Environment(KonusDenetcisi.self) private var denetci
    let kahve: KahveModeli?

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 8) {
                BaglantiHapi()
                Spacer(minLength: 8)
                if let kahve {
                    #if DEBUG
                    KahveHapi(model: kahve, sayfaBaslangicta: KahveOnizleme.cerceve != nil && KahveOnizleme.sayfaAcik)
                    #else
                    KahveHapi(model: kahve)
                    #endif
                }
            }
            .frame(minHeight: 44)
            .padding(.horizontal, 16)
            .padding(.top, 8)

            KonusBasligi()
                .padding(.horizontal, 16)
                .padding(.top, 16)

            GecmisListesi()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .padding(.top, 12)
        }
        .background(Grafit.zemin)
    }
}

/// Konusma gecmisi: eskiler kucuk, en yenisi buyuk; sorun varsa en altta
/// sorun karti. Yeni tur gelince en alta kayar.
private struct GecmisListesi: View {
    @Environment(KonusDenetcisi.self) private var denetci

    var body: some View {
        let turlar = denetci.akis.gecmis
        ScrollViewReader { kaydir in
            ScrollView {
                VStack(alignment: .leading, spacing: 24) {
                    if turlar.isEmpty {
                        Text("Bir şey sor ya da söyle. Ortadaki düğmeye basılı tut; örneğin “salon ışığını aç”.")
                            .font(Grafit.normal(15))
                            .foregroundStyle(Grafit.soluk)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .padding(.top, 12)
                    }
                    ForEach(Array(turlar.enumerated()), id: \.element.id) { sira, tur in
                        TurSatiri(tur: tur, son: sira == turlar.count - 1)
                    }
                    if case .sorun(let sorun) = denetci.hal {
                        SorunAlani(sorun: sorun, kucuk: true)
                    }
                    Color.clear.frame(height: SekmeCubugu.tasma + 8).id("son")
                }
                .padding(.horizontal, 16)
                .padding(.top, 8)
            }
            .scrollIndicators(.hidden)
            .defaultScrollAnchor(.bottom)
            .onChange(of: turlar.last?.id) { _, _ in
                withAnimation(.easeOut(duration: 0.25)) { kaydir.scrollTo("son", anchor: .bottom) }
            }
        }
    }
}

/// Tek tur: saat, duyulan, cevap; en yenisinin altinda "Tekrar dinle".
private struct TurSatiri: View {
    @Environment(KonusDenetcisi.self) private var denetci
    let tur: KonusTuru
    let son: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: son ? 6 : 4) {
            HStack(spacing: 6) {
                Text(tur.zaman, format: .dateTime.hour(.twoDigits(amPM: .omitted)).minute(.twoDigits))
                if !KonusEtkinligi.iyiMi(tur) {
                    Circle().fill(Grafit.mercan).frame(width: 6, height: 6)
                }
            }
            .font(Grafit.yari(13))
            .foregroundStyle(Grafit.soluk)
            if !tur.duyulan.isEmpty {
                Text("“\(tur.duyulan)”")
                    .font(Grafit.normal(son ? 17 : 15))
                    .foregroundStyle(Grafit.soluk)
            }
            Text(tur.cevap)
                .font(son ? Grafit.kalin(22) : Grafit.yari(17))
                .tracking(son ? -0.2 : 0)
                .lineSpacing(son ? 2 : 0)
                .textSelection(.enabled)
            if son, sonCevapBu, denetci.calici.sesVar {
                CalmaSatiri()
                    .padding(.top, 8)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }

    /// Calicidaki ses bu turun mu (yeni kayit basladiysa ses unutulur).
    private var sonCevapBu: Bool {
        if case .cevap(let t) = denetci.hal { return t.id == tur.id }
        return false
    }
}
#endif
