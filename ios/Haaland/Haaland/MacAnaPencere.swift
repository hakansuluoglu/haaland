#if os(macOS)
import SwiftUI
import HaalandCore

/// Mac ana penceresi (bosta / dinliyor / cevap). Solda gomulu ev paneli,
/// sagda 320 pt hep acik ses sutunu; Ayarlar baslik cubugunda. Menu cubugu
/// penceresi ve ⌥Boşluk ayni `KonusDenetcisi`ni paylasir.
struct MacAnaPencere: View {
    @Environment(KonusDenetcisi.self) private var denetci
    @Environment(Ayarlar.self) private var ayarlar
    @Environment(\.openSettings) private var ayarlariAc
    @State private var panel = PanelModeli()

    static let sutunGenisligi: CGFloat = 320
    static let enAz = CGSize(width: 960, height: 640)

    var body: some View {
        HStack(spacing: 0) {
            EvPaneli(model: panel) { ayarlariAc() }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            SesSutunu()
                .frame(width: Self.sutunGenisligi)
                .frame(maxHeight: .infinity)
        }
        .frame(minWidth: Self.enAz.width, minHeight: Self.enAz.height)
        .background(Grafit.zemin)
        .foregroundStyle(Grafit.yazi)
        .toolbar { baslikCubugu }
        .toolbarBackground(Grafit.serit, for: .windowToolbar)
        .toolbarBackgroundVisibility(.visible, for: .windowToolbar)
        .navigationTitle("Haaland")
        // Sesli komutun degistirdigi cihazlar panelde birkac saniye yanar
        // (M1Cevap); panel solda hep gorunur.
        .onChange(of: denetci.vurguIstegi) { _, yeni in
            if let yeni { panel.vurgula(yeni.kimlikler) }
        }
        .onAppear {
            // Ilk acilis: sunucu adresi yoksa Ayarlar penceresi de acilir.
            if !ayarlar.kurulumTamam { ayarlariAc() }
            #if DEBUG
            MacAnaPencere.teshis(panel)
            #endif
        }
    }

    @ToolbarContentBuilder
    private var baslikCubugu: some ToolbarContent {
        ToolbarItem(placement: .navigation) {
            PencereKimligi()
        }
        .sharedBackgroundVisibility(.hidden)

        ToolbarSpacer(.flexible)

        ToolbarItem {
            SettingsLink {
                Image(systemName: "slider.horizontal.3")
                    .font(.system(size: 16, weight: .medium))
                    .foregroundStyle(Grafit.soluk)
                    .frame(width: 40, height: 40)
                    .background(Grafit.yuzey, in: Circle())
                    .contentShape(Circle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Ayarlar")
        }
        .sharedBackgroundVisibility(.hidden)
    }
}

/// Acilista ana pencere hic acilmadiysa acar. Eski surumun kayitli
/// pencere durumu (telefon boyu "ana" pencere) geri yuklenirken yeni
/// pencere atlanabiliyor; menu cubugu simgesi her acilista cizildigi icin
/// bu denetim onun ustunde durur.
struct AnaPencereGuvencesi: ViewModifier {
    @Environment(\.openWindow) private var pencereAc

    func body(content: Content) -> some View {
        content.task {
            try? await Task.sleep(for: .seconds(1.5))
            let acik = NSApp.windows.contains { $0.isVisible && $0.identifier?.rawValue.hasPrefix("ev") == true }
            if !acik { pencereAc(id: "ev") }
        }
    }
}

/// Baslik cubugunda logo + "Haaland" + durum noktasi.
private struct PencereKimligi: View {
    @Environment(KonusDenetcisi.self) private var denetci

    var body: some View {
        let d = DurumGostergesi(denetci: denetci)
        HStack(spacing: 12) {
            HaalandLogo(boy: 30)
            Text("Haaland").font(Grafit.kalin(15))
                .foregroundStyle(Grafit.yazi)
            HStack(spacing: 6) {
                if d.oyuk {
                    Circle().strokeBorder(d.renk, lineWidth: 1.5).frame(width: 7, height: 7)
                } else {
                    Circle().fill(d.renk).frame(width: 7, height: 7)
                }
                Text(d.yazi)
                    .font(Grafit.yari(13))
                    .foregroundStyle(d.oyuk ? d.yaziRengi : Grafit.soluk)
                    .lineLimit(1)
            }
            .accessibilityElement(children: .combine)
        }
        .padding(.leading, 4)
        .fixedSize()
    }
}

/// Sagdaki hep acik ses sutunu: gecmis akar, altta konus hapi ve ipucu.
struct SesSutunu: View {
    @Environment(KonusDenetcisi.self) private var denetci

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Konuşma")
                .font(Grafit.kalin(13))
                .foregroundStyle(Grafit.soluk)

            SutunGecmisi(turlar: gecmis, sonVurgulu: denetci.hal == .hazir)
                .opacity(denetci.akis.dinliyor ? 0.32 : 1)
                .frame(maxWidth: .infinity, maxHeight: .infinity)

            simdiki

            GenisKonusDugmesi(halka: true)

            ipucu
                .frame(maxWidth: .infinity, minHeight: 24)
        }
        .padding(20)
        .background(Grafit.serit)
        .overlay(alignment: .leading) {
            Rectangle().fill(Grafit.ayrac).frame(width: 1)
        }
        .background {
            // Esc yalniz dinlerken / dusunurken: panelin kendi Esc'i
            // (yaprak kapatma) bos zamanda ona kalsin.
            if denetci.akis.dinliyor || denetci.hal == .dusunuyor {
                Button("Vazgeç") { denetci.vazgecildi() }
                    .keyboardShortcut(.cancelAction)
                    .opacity(0)
                    .accessibilityHidden(true)
            }
        }
    }

    /// Gecmis: cevap ekrandayken o tur "Şimdi" blogunda, listede tekrar yok.
    private var gecmis: [KonusTuru] {
        let hepsi = denetci.akis.gecmis
        if case .cevap(let tur) = denetci.hal, hepsi.last?.id == tur.id { return Array(hepsi.dropLast()) }
        return hepsi
    }

    @ViewBuilder
    private var simdiki: some View {
        switch denetci.hal {
        case .hazir:
            EmptyView()
        case .dinliyor:
            VStack(alignment: .leading, spacing: 12) {
                Text("Dinliyorum")
                    .font(Grafit.kalin(22))
                    .tracking(-0.33)
                HStack(spacing: 14) {
                    SesOlceri(seviyeler: denetci.seviyeler)
                        .frame(height: 46)
                    TimelineView(.periodic(from: .now, by: 0.25)) { zaman in
                        let gecen = denetci.kayitBaslangici.map { max(0, zaman.date.timeIntervalSince($0)) } ?? 0
                        Text(DinliyorAlani.sure(gecen))
                            .font(Grafit.yari(17))
                            .monospacedDigit()
                    }
                }
                .padding(.horizontal, 16)
                .frame(height: 60)
                .background(Grafit.yuzey, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
            }
        case .dusunuyor:
            VStack(alignment: .leading, spacing: 6) {
                Text("Bir saniye…")
                    .font(Grafit.kalin(22))
                    .tracking(-0.33)
                Text("Söylediğin sunucuda, cevap hazırlanıyor.")
                    .font(Grafit.normal(14))
                    .foregroundStyle(Grafit.soluk)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        case .cevap(let tur):
            VStack(alignment: .leading, spacing: 16) {
                VStack(alignment: .leading, spacing: 6) {
                    Text("Şimdi").font(Grafit.yari(13)).foregroundStyle(Grafit.soluk)
                    if !tur.duyulan.isEmpty {
                        Text("“\(tur.duyulan)”").font(Grafit.normal(14)).foregroundStyle(Grafit.soluk)
                    }
                    if !tur.cevap.isEmpty {
                        Text(tur.cevap)
                            .font(Grafit.kalin(22))
                            .tracking(-0.33)
                            .lineSpacing(2)
                            .textSelection(.enabled)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.top, 14)
                .overlay(alignment: .top) { Rectangle().fill(Grafit.ayrac).frame(height: 1) }
                if denetci.calici.sesVar {
                    CalmaSatiri()
                }
            }
        case .sorun(let sorun) where sorun.baglantiYok:
            // Eve ulasilamiyor: buyuk anlatim ve "Tekrar dene" panelin
            // yerinde (Ek 2); sutunda yalniz kesik cizgili dugme kalir.
            EmptyView()
        case .sorun(let sorun):
            SorunAlani(sorun: sorun, kucuk: true)
        }
    }

    @ViewBuilder
    private var ipucu: some View {
        if denetci.akis.dinliyor || denetci.hal == .dusunuyor {
            Text("Vazgeçmek için Esc")
                .font(Grafit.yari(13))
                .foregroundStyle(Grafit.soluk)
        } else if KisayolTusu.ortak.kayitli {
            // ⌥Boşluk baska uygulamadaysa ipucu yalan olmasin.
            HStack(spacing: 6) {
                Tus("⌥")
                Tus("Boşluk")
                Text("her yerden basılı tut")
            }
            .font(Grafit.yari(13))
            .foregroundStyle(Grafit.soluk)
        }
    }
}

/// Sutundaki gecmis: alta yasli akar, en yenisi altta. Bostayken en son
/// cevap biraz buyuk; dinlerken / cevapta hepsi ayni boyda.
private struct SutunGecmisi: View {
    let turlar: [KonusTuru]
    let sonVurgulu: Bool

    var body: some View {
        if turlar.isEmpty {
            VStack {
                Spacer(minLength: 0)
                Text("Bir şey sor ya da söyle. Örneğin “salon ışığını aç”.")
                    .font(Grafit.normal(15))
                    .foregroundStyle(Grafit.soluk)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
        } else {
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    ForEach(turlar) { tur in
                        let buyuk = sonVurgulu && tur.id == turlar.last?.id
                        VStack(alignment: .leading, spacing: 4) {
                            Text(tur.zaman, format: .dateTime.hour(.twoDigits(amPM: .omitted)).minute(.twoDigits))
                                .font(Grafit.yari(13))
                                .foregroundStyle(Grafit.soluk)
                            if !tur.duyulan.isEmpty {
                                Text("“\(tur.duyulan)”")
                                    .font(Grafit.normal(14))
                                    .foregroundStyle(Grafit.soluk)
                            }
                            Text(tur.cevap)
                                .font(Grafit.yari(buyuk ? 17 : 15))
                                .lineSpacing(buyuk ? 2 : 1)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .accessibilityElement(children: .combine)
                    }
                }
            }
            .scrollIndicators(.never)
            .defaultScrollAnchor(.bottom, for: .alignment)
            .defaultScrollAnchor(.bottom, for: .initialOffset)
            .defaultScrollAnchor(.bottom, for: .sizeChanges)
        }
    }
}

#if DEBUG
extension MacAnaPencere {
    /// Gorsel denetim: `HAALAND_PENCERE_NO=1` pencere numarasini yazar
    /// (`screencapture -l`), `HAALAND_PANEL_VURGU=<kimlik>[,<kimlik>...]`
    /// panel hazir olunca o cihazlari isaretler.
    @MainActor
    static func teshis(_ panel: PanelModeli) {
        let ortam = ProcessInfo.processInfo.environment
        if ortam["HAALAND_PENCERE_NO"] == "1" {
            Task { @MainActor in
                try? await Task.sleep(for: .seconds(1))
                for p in NSApp.windows where p.isVisible {
                    print("PENCERE \(p.windowNumber) \(Int(p.frame.width))x\(Int(p.frame.height)) \(p.title) \(p.identifier?.rawValue ?? "-")")
                }
            }
        }
        if ortam["HAALAND_PENCERE_NO"] == "1" {
            Task { @MainActor in
                while panel.hal != .hazir { try? await Task.sleep(for: .milliseconds(200)) }
                do {
                    let s = try await panel.web.evaluateJavaScript(
                        "document.documentElement.className + ' odalar=' + document.getElementById('odalar').childElementCount + ' w=' + innerWidth + ' gorunur=' + document.visibilityState")
                    let ortulu = !(panel.web.window?.occlusionState.contains(.visible) ?? false)
                    print("PANEL js: \(s ?? "nil") boy=\(panel.web.frame.size) ortulu=\(ortulu)")
                } catch {
                    print("PANEL js hata: \(error)")
                }
            }
        }
        // `HAALAND_ONE_GETIR=1`: ekran goruntusu icin pencereyi one al.
        if ortam["HAALAND_ONE_GETIR"] == "1" {
            Task { @MainActor in
                try? await Task.sleep(for: .seconds(1))
                NSApp.activate()
                NSApp.windows.first { $0.identifier?.rawValue == "ev" }?.orderFrontRegardless()
            }
        }
        // Pencere baska pencerelerin arkasindayken WebKit cizmez; panelin
        // gorunusu WebKit'in kendi anlik goruntusuyle PNG'ye yazilir.
        if let yol = ortam["HAALAND_PANEL_PNG"] {
            Task { @MainActor in
                while panel.hal != .hazir { try? await Task.sleep(for: .milliseconds(200)) }
                try? await Task.sleep(for: .seconds(Double(ortam["HAALAND_PANEL_PNG_SN"] ?? "2") ?? 2))
                guard let resim = try? await panel.web.takeSnapshot(configuration: nil),
                      let tiff = resim.tiffRepresentation,
                      let png = NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:])
                else { print("PANEL_PNG olmadi"); return }
                try? png.write(to: URL(fileURLWithPath: yol))
                print("PANEL_PNG \(yol)")
            }
        }
        if let kimlik = ortam["HAALAND_PANEL_VURGU"] {
            Task { @MainActor in
                while panel.hal != .hazir { try? await Task.sleep(for: .milliseconds(200)) }
                try? await Task.sleep(for: .seconds(1))
                panel.vurgula(kimlik.split(separator: ",").map(String.init))
                print("VURGU \(kimlik)")
            }
        }
    }
}
#endif
#endif
