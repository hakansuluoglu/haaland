import SwiftUI
import WebKit
import HaalandCore

/// Ev panelinin (ev/panel.html) uygulama icindeki hali: `/?gomulu=1` ile
/// yuklenen web gorunumu + uygulamanin kendi "yukleniyor" ve "eve
/// ulasilamiyor" ekranlari.
/// Mantik sunucuda kalir; burasi ince bir pencere. Mac ana penceresi ve
/// iPhone'un Ev sekmesi ayni parcayi kullanir.
@MainActor
@Observable
final class PanelModeli: NSObject {
    enum Hal: Equatable { case yukleniyor, hazir, ulasilamiyor }

    private(set) var hal: Hal = .yukleniyor {
        didSet {
            #if DEBUG
            if hal != oldValue { print("PANEL \(hal) \(taban?.absoluteString ?? "-")") }
            #endif
        }
    }
    /// Yuklenen (ya da yuklenmeye calisilan) sunucu koku.
    private(set) var taban: URL?

    @ObservationIgnored let web: WKWebView
    /// Ulasilamiyorken birkac saniyede bir (ve "Tekrar dene"de) cagrilir:
    /// eve yeniden bakar, bulursa `ac` der.
    @ObservationIgnored var yenidenDene: (() -> Void)?
    @ObservationIgnored private var hazirGorevi: Task<Void, Never>?
    @ObservationIgnored private var denemeGorevi: Task<Void, Never>?

    static let denemeAraligi: Duration = .seconds(5)

    /// Panelin alt boslugu (`--gomulu-alt`, px). iPhone'da sekme cubugunun
    /// ustune tasan konus dugmesi ve alttaki golge son satiri ortmesin diye;
    /// Mac'te 0 (dokunulmaz).
    @ObservationIgnored var altBosluk: CGFloat = 0 {
        didSet { if altBosluk != oldValue { altBoslukUygula() } }
    }

    /// Panelin dokunus mesajlari (iPhone'da titresim).
    @ObservationIgnored private let dokunus: DokunusDinleyici

    override init() {
        let ayar = WKWebViewConfiguration()
        ayar.websiteDataStore = .default()      // panelin localStorage'i kalici
        let dinleyici = DokunusDinleyici()
        ayar.userContentController.add(dinleyici, name: DokunusDinleyici.ad)
        dokunus = dinleyici
        #if os(iOS)
        ayar.allowsInlineMediaPlayback = true
        #endif
        web = WKWebView(frame: .zero, configuration: ayar)
        super.init()
        dokunus.model = self
        web.navigationDelegate = self
        web.uiDelegate = self
        web.allowsBackForwardNavigationGestures = false
        #if os(macOS)
        // Yuklenirken beyaz parlama olmasin; panel zaten koyu.
        web.setValue(false, forKey: "drawsBackground")
        web.appearance = NSAppearance(named: .darkAqua)
        web.underPageBackgroundColor = NSColor(Grafit.zemin)
        #else
        web.isOpaque = false
        web.backgroundColor = .clear
        web.scrollView.backgroundColor = UIColor(Grafit.zemin)
        web.underPageBackgroundColor = UIColor(Grafit.zemin)
        #endif
    }

    /// Paneli bu sunucudan ac. Ayni sunucu zaten acik (ya da aciliyor) ise
    /// dokunmaz; adres degistiyse (ev agi <-> uzak adres) yeniden yukler.
    func ac(_ taban: URL) {
        if taban == self.taban, hal != .ulasilamiyor { return }
        yukle(taban)
    }

    /// Ayni adresi bastan yukler.
    func yukle(_ taban: URL) {
        self.taban = taban
        hazirGorevi?.cancel()
        denemeGorevi?.cancel()
        hal = .yukleniyor
        web.load(URLRequest(url: EvAdresi.gomuluPanel(taban)))
    }

    /// Eve ulasilamadi (yoklama da cevapsiz): ulasilamiyor ekrani + yeniden deneme.
    func ulasilamadi() {
        hazirGorevi?.cancel()
        web.stopLoading()
        hal = .ulasilamiyor
        sonraDene()
    }

    /// "Tekrar dene" dugmesi: beklemeden dene.
    func simdiDene() {
        denemeGorevi?.cancel()
        yenidenDene?()
    }

    /// Sesli komutun dokundugu cihazlari (`/konus` `degisen`) panelde
    /// birkac saniye isaretler (`window.panelVurgula`, yalniz gomulu panelde
    /// tanimli; liste alir). Panel henuz hazir degilse (yukleniyor) istek
    /// bekler, hazir olunca uygulanir.
    func vurgula(_ kimlikler: [String]) {
        guard !kimlikler.isEmpty else { return }
        guard hal == .hazir else {
            bekleyenVurgu = kimlikler
            return
        }
        bekleyenVurgu = nil
        guard let veri = try? JSONEncoder().encode(kimlikler),
              let metin = String(data: veri, encoding: .utf8) else { return }
        web.evaluateJavaScript("window.panelVurgula ? window.panelVurgula(\(metin)) : false",
                               completionHandler: nil)
    }

    /// Panel hazir olmadan gelen isaret (bir kez uygulanir).
    @ObservationIgnored private var bekleyenVurgu: [String]?

    // MARK: - ic

    private func altBoslukUygula() {
        guard altBosluk > 0 else { return }
        web.evaluateJavaScript(
            "document.documentElement.style.setProperty('--gomulu-alt','\(Int(altBosluk))px')",
            completionHandler: nil)
    }

    private func sonraDene() {
        denemeGorevi?.cancel()
        denemeGorevi = Task { [weak self] in
            try? await Task.sleep(for: Self.denemeAraligi)
            guard !Task.isCancelled, let self, self.hal == .ulasilamiyor else { return }
            self.yenidenDene?()
        }
    }

    /// Sayfa yuklendi; panel ilk cizimini yapana dek (odalar geldi, ya da
    /// panelin kendi kapali / izin ekrani) iskelet kalir — en cok 4 sn.
    private func hazirOlunca() {
        hazirGorevi?.cancel()
        hazirGorevi = Task { [weak self] in
            let betik = """
            (function () {
              var o = document.getElementById("odalar"), k = document.getElementById("kapali");
              return !o || o.childElementCount > 0 || !!(k && !k.hidden);
            })()
            """
            for _ in 0..<27 {
                guard let self, !Task.isCancelled else { return }
                if let hazir = try? await self.web.evaluateJavaScript(betik) as? Bool, hazir { break }
                try? await Task.sleep(for: .milliseconds(150))
            }
            guard let self, !Task.isCancelled, self.hal == .yukleniyor else { return }
            withAnimation(.easeOut(duration: 0.2)) { self.hal = .hazir }
            if let bekleyen = self.bekleyenVurgu { self.vurgula(bekleyen) }
        }
    }

    private func yuklenemedi(_ hata: Error) {
        let h = hata as NSError
        if h.domain == NSURLErrorDomain, h.code == NSURLErrorCancelled { return }
        if h.domain == "WebKitErrorDomain", h.code == 102 { return }   // cerceve kesildi (indirme vb.)
        #if DEBUG
        print("PANEL yuklenemedi \(h.domain) \(h.code) \(h.localizedDescription)")
        #endif
        hazirGorevi?.cancel()
        hal = .ulasilamiyor
        sonraDene()
    }

    /// Panelin disina giden baglantilar varsayilan tarayicida acilir.
    private func disaridaAc(_ adres: URL) {
        #if os(macOS)
        NSWorkspace.shared.open(adres)
        #else
        UIApplication.shared.open(adres)
        #endif
    }
}

extension PanelModeli: WKNavigationDelegate, WKUIDelegate {
    func webView(_ webView: WKWebView, decidePolicyFor eylem: WKNavigationAction,
                 decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
        guard let adres = eylem.request.url, let taban else { return decisionHandler(.cancel) }
        if adres.scheme == "about" || adres.scheme == "blob" || EvAdresi.ayniKaynak(adres, taban) {
            return decisionHandler(.allow)
        }
        if eylem.navigationType == .linkActivated, ["http", "https"].contains(adres.scheme?.lowercased() ?? "") {
            disaridaAc(adres)
        }
        decisionHandler(.cancel)
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        altBoslukUygula()
        hazirOlunca()
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        yuklenemedi(error)
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!,
                 withError error: Error) {
        yuklenemedi(error)
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        if let taban { yukle(taban) }
    }

    /// `target=_blank` / `window.open`: panelin icinde yeni pencere yok.
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for eylem: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let adres = eylem.request.url, ["http", "https"].contains(adres.scheme?.lowercased() ?? "") {
            disaridaAc(adres)
        }
        return nil
    }
}

// MARK: - dokunus hissi

/// Panelin `window.webkit.messageHandlers.dokunus.postMessage("hafif")`
/// mesajlari: iPhone'da titresim, Mac'te hicbir sey. Yalniz panelin kendi
/// ana cercevesinden ve yuklenen sunucunun kokunden gelen, bilinen degerler
/// kabul edilir; gerisi sessizce atilir. Model zayif tutulur (icerik
/// denetcisi dinleyiciyi guclu tutar).
@MainActor
final class DokunusDinleyici: NSObject, WKScriptMessageHandler {
    static let ad = "dokunus"
    weak var model: PanelModeli?

    func userContentController(_ denetci: WKUserContentController,
                               didReceive mesaj: WKScriptMessage) {
        guard mesaj.name == Self.ad, mesaj.frameInfo.isMainFrame,
              let taban = model?.taban, let tur = mesaj.body as? String else { return }
        let koken = mesaj.frameInfo.securityOrigin
        var adres = URLComponents()
        adres.scheme = koken.protocol
        adres.host = koken.host
        adres.port = koken.port == 0 ? nil : koken.port
        guard let kaynak = adres.url, EvAdresi.ayniKaynak(kaynak, taban) else { return }
        #if os(iOS)
        switch tur {
        case "hafif": UIImpactFeedbackGenerator(style: .light).impactOccurred()
        case "tut": UIImpactFeedbackGenerator(style: .medium).impactOccurred()
        case "ates": UIImpactFeedbackGenerator(style: .rigid).impactOccurred()
        case "basari": UINotificationFeedbackGenerator().notificationOccurred(.success)
        case "hata": UINotificationFeedbackGenerator().notificationOccurred(.error)
        default: break
        }
        #endif
    }
}

// MARK: - gorunum

#if os(macOS)
private struct WebKabi: NSViewRepresentable {
    let web: WKWebView
    func makeNSView(context: Context) -> WKWebView { web }
    func updateNSView(_ nsView: WKWebView, context: Context) {}
}
#else
private struct WebKabi: UIViewRepresentable {
    let web: WKWebView
    func makeUIView(context: Context) -> WKWebView { web }
    func updateUIView(_ uiView: WKWebView, context: Context) {}
}
#endif

/// Gomulu panel + uygulamanin yukleniyor / ulasilamiyor ekranlari. Adres
/// konus denetcisinin seciminden gelir (Ayarlar'daki ev agi adresi, olmazsa
/// Tailscale adresi); secim degisince panel yeniden yuklenir.
struct EvPaneli: View {
    @Environment(KonusDenetcisi.self) private var denetci
    @Environment(\.scenePhase) private var sahne
    let model: PanelModeli
    /// Adres yokken ya da yanlisken "Ayarları aç" dugmesi.
    let ayarlariAc: () -> Void

    var body: some View {
        ZStack {
            Grafit.zemin
            WebKabi(web: model.web)
                .opacity(model.hal == .hazir ? 1 : 0)
            switch model.hal {
            case .yukleniyor:
                PanelIskeleti()
                    .transition(.opacity)
            case .ulasilamiyor:
                EveUlasilamiyor(model: model, adresler: denetci.adresler, ayarlariAc: ayarlariAc)
            case .hazir:
                EmptyView()
            }
        }
        .task {
            model.yenidenDene = { [weak model, denetci] in
                Task { @MainActor in
                    guard let model else { return }
                    if let adres = await denetci.evAdresiniBul() {
                        model.yukle(adres)
                    } else {
                        model.ulasilamadi()
                    }
                }
            }
            if let adres = await denetci.evAdresiniBul() {
                model.ac(adres)
            } else {
                model.ulasilamadi()
            }
        }
        .onChange(of: denetci.evAdresi) { _, yeni in
            if let yeni { model.ac(yeni) }
        }
        // Adresler silindiyse eski sunucunun sayfasi ekranda kalmasin.
        .onChange(of: denetci.adresler) { _, yeni in
            if yeni.bos { model.ulasilamadi() }
        }
        // One gelince yeniden bak: evden cikinca olu ev agi adresinde kalmasin.
        .onChange(of: sahne) { _, yeni in
            guard yeni == .active else { return }
            Task {
                if let adres = await denetci.evAdresiniBul() { model.ac(adres) } else { model.ulasilamadi() }
            }
        }
    }
}

/// Ek 1 · panel yukleniyor: panelin kendi duzeninin soluk iskeleti, nefes
/// alir. Genislik 860 pt'den buyukse orta duzen (oda serit, kutucuklar +
/// sagda kroki karti), degilse telefon duzeni.
struct PanelIskeleti: View {
    @State private var soluk = false
    private static let ton = Color(hex: 0x24211E)

    var body: some View {
        GeometryReader { alan in
            ZStack(alignment: .topLeading) {
                Grafit.zemin
                Group {
                    if alan.size.width >= 860 { orta(alan.size) } else { telefon(alan.size) }
                }
                .opacity(soluk ? 0.55 : 1)
                .animation(.easeInOut(duration: 1.2).repeatForever(autoreverses: true), value: soluk)
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Ev paneli açılıyor")
        .onAppear { soluk = true }
    }

    private func kutu(_ g: CGFloat, _ y: CGFloat, r: CGFloat) -> some View {
        RoundedRectangle(cornerRadius: r, style: .continuous).fill(Self.ton).frame(width: g, height: y)
    }

    /// PanelOrta: 24 pt kenar, sol sutun + 340 pt kroki.
    private func orta(_ boy: CGSize) -> some View {
        let sol = boy.width - 48 - 24 - 340
        return VStack(alignment: .leading, spacing: 20) {
            HStack(spacing: 8) {
                kutu(104, 44, r: 22); kutu(88, 44, r: 22); kutu(116, 44, r: 22); kutu(124, 44, r: 22)
                Spacer(minLength: 0)
                kutu(44, 44, r: 22); kutu(56, 44, r: 22)
            }
            HStack(alignment: .top, spacing: 24) {
                VStack(alignment: .leading, spacing: 24) {
                    HStack(alignment: .center) {
                        kutu(132, 34, r: 10)
                        Spacer(minLength: 8)
                        Text("Ev paneli açılıyor…")
                            .font(Grafit.yari(13))
                            .foregroundStyle(Grafit.soluk)
                    }
                    HStack(spacing: 8) { kutu(140, 52, r: 26); kutu(124, 52, r: 26); kutu(132, 52, r: 26) }
                    VStack(alignment: .leading, spacing: 12) {
                        kutu(70, 18, r: 6)
                        kutu(sol, 104, r: 22)
                        HStack(spacing: 12) { kutu((sol - 12) / 2, 96, r: 22); kutu((sol - 12) / 2, 96, r: 22) }
                        HStack(spacing: 12) { kutu((sol - 12) / 2, 96, r: 22); kutu((sol - 12) / 2, 96, r: 22) }
                    }
                }
                .frame(width: max(0, sol), alignment: .leading)
                kutu(340, 278, r: 30)
            }
        }
        .padding(.horizontal, 24)
        .padding(.top, 20)
    }

    /// Ek 1 (390 pt telefon): oda serit, baslik, kroki, rutinler, kutucuklar.
    private func telefon(_ boy: CGSize) -> some View {
        let g = boy.width - 32
        return VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 8) {
                kutu(92, 44, r: 22); kutu(80, 44, r: 22); kutu(60, 44, r: 22)
                Spacer(minLength: 0)
                kutu(44, 44, r: 22); kutu(44, 44, r: 22)
            }
            HStack {
                kutu(132, 34, r: 10)
                Spacer()
                Text("Ev paneli açılıyor…").font(Grafit.yari(13)).foregroundStyle(Grafit.soluk)
            }
            .padding(.top, 18)
            kutu(g, 232, r: 6).padding(.top, 16)
            HStack(spacing: 8) { kutu(140, 52, r: 26); kutu(124, 52, r: 26) }.padding(.top, 24)
            kutu(70, 18, r: 6).padding(.top, 24)
            kutu(g, 104, r: 22).padding(.top, 12)
            HStack(spacing: 12) { kutu((g - 12) / 2, 96, r: 22); kutu((g - 12) / 2, 96, r: 22) }.padding(.top, 12)
        }
        .padding(.horizontal, 16)
        .padding(.top, 16)
    }
}

/// Ek 2 · eve ulasilamiyor: ne oldugu, ne yapilacagi; kendiliginden de dener.
/// Hic adres yazilmamissa (ilk acilis) yalniz Ayarlar'a yonlendirir.
struct EveUlasilamiyor: View {
    let model: PanelModeli
    let adresler: EvAdresleri
    let ayarlariAc: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Image(systemName: adresler.bos ? "server.rack" : "house.slash")
                .font(.system(size: 28, weight: .regular))
                .foregroundStyle(adresler.bos ? Grafit.soluk : Grafit.mercan)
                .frame(width: 72, height: 72)
                .background(adresler.bos ? Grafit.kabarik : Grafit.mercanZemin, in: Circle())
                .padding(.bottom, 6)
                .accessibilityHidden(true)
            Text(adresler.bos ? "Sunucu adresi yok" : "Eve ulaşılamıyor")
                .font(Grafit.kalin(28))
                .tracking(-0.4)
            Text(aciklama)
                .font(Grafit.normal(17))
                .foregroundStyle(Grafit.soluk)
                .frame(maxWidth: 340, alignment: .leading)
                .fixedSize(horizontal: false, vertical: true)
            HStack(spacing: 8) {
                if adresler.bos {
                    ayarlarDugmesi
                } else {
                    if adresler.uzak != nil, let tailscale = Self.tailscaleAdresi {
                        dugme {
                            HStack(spacing: 8) {
                                Text("Tailscale’i aç")
                                Image(systemName: "arrow.up.right").font(.system(size: 14, weight: .semibold))
                            }
                        } eylem: { Self.ac(tailscale) }
                    } else {
                        ayarlarDugmesi
                    }
                    dugme {
                        HStack(spacing: 8) {
                            Image(systemName: "arrow.clockwise").font(.system(size: 15, weight: .semibold))
                            Text("Tekrar dene")
                        }
                    } eylem: { model.simdiDene() }
                }
            }
            .padding(.top, 10)
            if !adresler.bos {
                Text("Birkaç saniyede bir kendiliğinden deneniyor.")
                    .font(Grafit.yari(13))
                    .foregroundStyle(Grafit.soluk)
            }
        }
        .frame(maxWidth: 420, alignment: .leading)
        .padding(24)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .foregroundStyle(Grafit.yazi)
    }

    private var aciklama: String {
        if adresler.bos {
            return "Ev sunucusunun adresini Ayarlar’a yaz; panel buraya gelir."
        }
        if adresler.uzak != nil {
            return "Evde değilsen Tailscale kapalı olabilir. Aç, sonra tekrar dene."
        }
        return "Sunucu kapalı olabilir ya da ev ağında değilsin. Adresi Ayarlar’dan kontrol et."
    }

    private var ayarlarDugmesi: some View {
        dugme {
            HStack(spacing: 8) {
                Image(systemName: "slider.horizontal.3").font(.system(size: 15, weight: .semibold))
                Text("Ayarları aç")
            }
        } eylem: { ayarlariAc() }
    }

    private func dugme(@ViewBuilder _ icerik: () -> some View, eylem: @escaping () -> Void) -> some View {
        Button(action: eylem) {
            icerik()
                .font(Grafit.yari(15))
                .foregroundStyle(Grafit.yazi)
                .frame(maxWidth: .infinity, minHeight: 52)
                .padding(.horizontal, 12)
                .background(Grafit.kabarik, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
                .contentShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        }
        .buttonStyle(.plain)
    }

    /// Tailscale kuruluysa acilacak adres; degilse dugme hic cikmaz.
    static var tailscaleAdresi: URL? {
        #if os(macOS)
        for kimlik in ["io.tailscale.ipn.macsys", "io.tailscale.ipn.macos"] {
            if let u = NSWorkspace.shared.urlForApplication(withBundleIdentifier: kimlik) { return u }
        }
        return nil
        #else
        let u = URL(string: "tailscale://")!
        return UIApplication.shared.canOpenURL(u) ? u : nil
        #endif
    }

    private static func ac(_ adres: URL) {
        #if os(macOS)
        NSWorkspace.shared.openApplication(at: adres, configuration: NSWorkspace.OpenConfiguration())
        #else
        UIApplication.shared.open(adres)
        #endif
    }
}
