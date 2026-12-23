#if os(macOS)
import SwiftUI
import HaalandCore

/// Mac menu cubugu penceresi (420x560).
/// Konus ekraniyla ayni denetciyi kullanir; ⌥Boşluk her uygulamadan calisir.
struct MacMenuPenceresi: View {
    @Environment(KonusDenetcisi.self) private var denetci
    @Environment(\.openSettings) private var ayarlariAc
    @Environment(\.openURL) private var adresAc

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 10) {
                KonusBasligi(kucuk: true, yolEkle: true)
                SettingsLink {
                    Image(systemName: "slider.horizontal.3")
                        .font(.system(size: 16, weight: .medium))
                        .foregroundStyle(Grafit.soluk)
                        .frame(width: 44, height: 44)
                        .background(Grafit.yuzey, in: Circle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Ayarlar")
            }
            .frame(minHeight: 44)

            KonusIcerigi(kucuk: true)
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottom)
                .padding(.top, 16)

            GenisKonusDugmesi()
                .padding(.top, 16)

            // ⌥Boşluk baska bir uygulamadaysa (Raycast, Alfred...) ipucu yalan olmasin.
            if KisayolTusu.ortak.kayitli {
            HStack(spacing: 6) {
                Text("Hangi uygulamada olursan ol")
                Tus("⌥")
                Tus("Boşluk")
                Text("basılı tut")
            }
            .font(Grafit.yari(13))
            .foregroundStyle(Grafit.soluk)
            .frame(minHeight: 24)
            .padding(.top, 10)
            }

            HStack(spacing: 8) {
                Button {
                    Task {
                        // Adres yoksa tarayicida acacak bir sey yok: Ayarlar.
                        if let adres = await denetci.panelAdresi() {
                            adresAc(adres)
                        } else {
                            ayarlariAc()
                            NSApp.activate()
                        }
                    }
                } label: {
                    HStack(spacing: 6) {
                        Text("Ev paneli").font(Grafit.yari(14))
                        Image(systemName: "arrow.up.right").font(.system(size: 12, weight: .semibold))
                    }
                    .foregroundStyle(Grafit.soluk)
                    .padding(.leading, 16)
                    .padding(.trailing, 12)
                    .cizgiHap()
                }
                .buttonStyle(.plain)
                Spacer()
            }
            .padding(.top, 12)
            .overlay(alignment: .top) { Rectangle().fill(Grafit.cizgi).frame(height: 1) }
            .padding(.top, 14)
        }
        .padding(16)
        .frame(width: 420, height: 560)
        .background(Grafit.zemin)
        .foregroundStyle(Grafit.yazi)
        .task { await denetci.baglantiyiYokla() }
    }
}

/// Klavye tusu rozeti (⌥, Boşluk).
struct Tus: View {
    let yazi: String
    init(_ yazi: String) { self.yazi = yazi }

    var body: some View {
        Text(yazi)
            .font(Grafit.yari(13))
            .foregroundStyle(Grafit.yazi)
            .padding(.horizontal, 7)
            .frame(minWidth: 24, minHeight: 24)
            .background(Grafit.kabarik, in: RoundedRectangle(cornerRadius: 6, style: .continuous))
    }
}

/// Mac penceresinin genis hap dugmesi: iPhone SekmeKonusDugmesi ile ayni davranis
/// (basili tut / tikla / dusunurken vazgec). Ana penceredeki ses sutunu da
/// kullanir (`halka`: dinlerken taslaktaki leylak halka).
struct GenisKonusDugmesi: View {
    @Environment(KonusDenetcisi.self) private var denetci
    var halka = false
    @GestureState private var basili = false
    @State private var baslatildi = false

    var body: some View {
        Group {
            switch denetci.hal {
            case .dusunuyor:
                Button { denetci.vazgecildi() } label: {
                    icerik(simge: "xmark", yazi: "Vazgeç", zemin: Grafit.kabarik, yaziRengi: Grafit.yazi)
                }
                .buttonStyle(.plain)
            case .sorun(let s) where s.baglantiYok:
                icerik(simge: "mic.slash",
                       yazi: s.tur == .adresYok ? "Önce Ayarlar’dan adresi yaz" : "Bağlantı gelince konuşabilirsin",
                       zemin: .clear, yaziRengi: Grafit.soluk)
                    .overlay(Capsule().strokeBorder(Grafit.soluk, style: StrokeStyle(lineWidth: 1.5, dash: [5, 4])))
            default:
                let dinliyor = denetci.akis.dinliyor
                icerik(simge: kilitli ? "stop.fill" : "mic",
                       yazi: yazi,
                       zemin: dinliyor ? Grafit.leylak : Grafit.kagit,
                       yaziRengi: dinliyor ? Grafit.leylakMurekkep : Grafit.murekkep)
                    .overlay {
                        if halka && dinliyor {
                            Capsule().strokeBorder(Grafit.leylak, lineWidth: 2.5).padding(-6.5)
                        }
                    }
                    .padding(.horizontal, halka && dinliyor ? 6 : 0)
                    .contentShape(Capsule())
                    .gesture(
                        DragGesture(minimumDistance: 0)
                            .updating($basili) { _, d, _ in d = true }
                            .onChanged { _ in
                                if !baslatildi {
                                    baslatildi = true
                                    denetci.basildi()
                                }
                            }
                            .onEnded { _ in
                                baslatildi = false
                                denetci.birakildi()
                            }
                    )
                    .onChange(of: basili) { _, yeni in if !yeni { baslatildi = false } }
                    .accessibilityAddTraits(.isButton)
            }
        }
    }

    private var kilitli: Bool {
        if case .dinliyor(kilitli: true) = denetci.hal { return true }
        return false
    }

    private var yazi: String {
        switch denetci.hal {
        case .dinliyor(let k): k ? "Tıkla, gönder" : "Bırak, gönder"
        default: denetci.akis.devamBekleniyor ? "Basılı tut, devam et" : "Konuşmak için basılı tut"
        }
    }

    private func icerik(simge: String, yazi: String, zemin: Color, yaziRengi: Color) -> some View {
        HStack(spacing: 10) {
            Image(systemName: simge).font(.system(size: 18, weight: .regular))
            Text(yazi).font(Grafit.yari(15))
        }
        .foregroundStyle(yaziRengi)
        .frame(maxWidth: .infinity, minHeight: 56)
        .background(zemin, in: Capsule())
    }
}

/// Menu cubugundaki simge: pencere kapaliyken kisayolla konusulunca da
/// ne oldugu gorulsun.
struct MenuCubuguSimgesi: View {
    @Environment(KonusDenetcisi.self) private var denetci

    var body: some View {
        Image(systemName: simge)
            .accessibilityLabel("Haaland")
    }

    private var simge: String {
        switch denetci.hal {
        case .hazir: "mic"
        case .dinliyor: "mic.fill"
        case .dusunuyor: "ellipsis.circle"
        case .cevap: denetci.calici.caliyor ? "speaker.wave.2.fill" : "mic"
        case .sorun: "exclamationmark.circle"
        }
    }
}
#endif
