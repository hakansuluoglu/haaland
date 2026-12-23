#if os(iOS)
import SwiftUI
import HaalandCore

/// iPhone ana ekrani: sekme cubugu + Dinamik Ada. Ev · Geçmiş · [Konuş] ·
/// Ayarlar.
/// Konus ortadaki basili tut dugmesi; geri bildirim (dinliyor,
/// dusunuyor, cevap) Dinamik Ada'dan buyuyen siyah kartta, adasiz
/// iPhone'larda ustten inen kartta.
struct TelefonAnaGorunum: View {
    @Environment(KonusDenetcisi.self) private var denetci
    @Environment(Ayarlar.self) private var ayarlar
    @Environment(\.scenePhase) private var sahne
    @State private var sekme: TelefonSekmesi = .ev
    /// Ev paneli tek ornek: sekme degisince web gorunumu yeniden yuklenmez.
    @State private var panel = PanelModeli()
    @State private var kart = AdaKarti()
    /// Kahve makinesi (Geçmiş basliginda); ev sunucusuna Konus ile ayni yoldan.
    @State private var kahve: KahveModeli?
    @State private var adaVar = false
    /// `haaland://konus` ile acilinca konus dugmesi bir an parlar.
    @State private var hazirIsareti = 0
    /// Ev sekmesi gorunmezken gelen panel isareti: sekme (ya da uygulama)
    /// one gelince, en cok `VurguIstegi.gecerlilik` icinde uygulanir.
    @State private var bekleyenVurgu: VurguIstegi?

    static let yay = Animation.spring(response: 0.42, dampingFraction: 0.84)

    var body: some View {
        GeometryReader { alan in
            let ust = alan.safeAreaInsets.top
            let ada = AdaCercevesi.tahmin(ekranGenisligi: alan.size.width, ustBosluk: ust)
            ZStack(alignment: .top) {
                Grafit.zemin.ignoresSafeArea()
                VStack(spacing: 0) {
                    sekmeler
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                    SekmeCubugu(sekme: $sekme, genislik: alan.size.width,
                                altBosluk: alan.safeAreaInsets.bottom, hazirIsareti: hazirIsareti)
                }
                .ignoresSafeArea(.container, edges: .bottom)

                AdaKartiKatmani(kart: kart.hal, ada: ada, ustBosluk: ust,
                                ekranGenisligi: alan.size.width) {
                    kartiKapat()
                }
                .ignoresSafeArea()
            }
            .onAppear { adaVar = ada != nil }
            .onChange(of: ada != nil) { _, yeni in adaVar = yeni }
        }
        .foregroundStyle(Grafit.yazi)
        // Kart acikken saat ve pil gizlenir, ada kalir (yalniz adali cihazda;
        // adasizda kart durum cubugunun altina iner).
        .statusBarHidden(adaVar && kart.durumCubuguGizli)
        .onChange(of: denetci.hal) { _, yeni in
            withAnimation(Self.yay) { kart.akisDegisti(yeni) }
        }
        .task(id: kart.hal) { await kartZamanlayicisi() }
        .task { await denetci.baglantiyiYokla() }
        .task {
            guard kahve == nil else { return }
            #if DEBUG
            if let sahte = await KahveOnizleme.model() {
                kahve = sahte
                return
            }
            #endif
            kahve = KahveModeli.sunucudan(secici: denetci.secici)
        }
        .onChange(of: sahne) { _, yeni in
            switch yeni {
            case .background: denetci.arkaPlanaGecti()
            case .active:
                Task { await denetci.baglantiyiYokla() }
                vurguyuUygula()
            default: break
            }
        }
        // Sesli komutun degistirdigi cihazlar Ev panelinde yanar (T3iCevap).
        // Panel o an gorunmuyorsa (baska sekme, uygulama arkada) isaret
        // bekler: yanip sonen halka kimse gormeden gecmesin.
        .onChange(of: denetci.vurguIstegi) { _, yeni in
            bekleyenVurgu = yeni
            vurguyuUygula()
        }
        .onChange(of: sekme) { _, _ in vurguyuUygula() }
        .onOpenURL { adres in
            guard UygulamaBaglantisi(adres) == .konus else { return }
            // Dinlemeye hazir: kart toplanir, dugme parlar. Kayit BASLAMAZ
            // (basili tut-konus); hicbir sey yollanmaz.
            withAnimation(Self.yay) {
                kart.kapat()
                kart.kapat()
            }
            hazirIsareti += 1
            denetci.mikrofonIzniniSor()
        }
        .onAppear {
            // Ilk acilis: sunucu adresi yoksa once Ayarlar.
            if !ayarlar.kurulumTamam { sekme = .ayarlar }
            #if DEBUG
            onizlemeAyarla()
            #endif
        }
    }

    @ViewBuilder
    private var sekmeler: some View {
        ZStack {
            // Ev paneli hep yerinde durur (gizlenir): web gorunumu korunur.
            EvSekmesi(model: panel) { sekme = .ayarlar }
                .opacity(sekme == .ev ? 1 : 0)
                .allowsHitTesting(sekme == .ev)
                .accessibilityHidden(sekme != .ev)
            switch sekme {
            case .ev:
                EmptyView()
            case .gecmis:
                GecmisGorunumu(kahve: kahve)
            case .ayarlar:
                AyarlarGorunumu(sekmede: true)
            }
        }
    }

    private func vurguyuUygula() {
        guard sekme == .ev, sahne == .active, let istek = bekleyenVurgu else { return }
        bekleyenVurgu = nil
        guard istek.gecerli() else { return }
        panel.vurgula(istek.kimlikler)
    }

    private func kartiKapat() {
        if case .cevap = kart.hal { denetci.calici.durdur() }
        withAnimation(Self.yay) { kart.kapat() }
    }

    /// Kartin kendiliginden ilerlemesi: cevap sesi bitince (ses yoksa okuma
    /// suresi dolunca) ozete, ozet 2 sn sonra adaya; sorun birkac sn sonra kapanir.
    private func kartZamanlayicisi() async {
        switch kart.hal {
        case .cevap(let tur):
            // Ses calmaya baslasin diye kisa bir an.
            try? await Task.sleep(for: .milliseconds(300))
            if denetci.calici.caliyor {
                while denetci.calici.caliyor, !Task.isCancelled {
                    try? await Task.sleep(for: .milliseconds(150))
                }
                try? await Task.sleep(for: .seconds(AdaKarti.sesSonrasiBekleme))
            } else {
                try? await Task.sleep(for: .seconds(AdaKarti.okumaSuresi(tur.cevap)))
            }
            guard !Task.isCancelled else { return }
            withAnimation(Self.yay) { kart.sesBitti() }
        case .ozet(let tur):
            try? await Task.sleep(for: .seconds(AdaKarti.ozetSuresi))
            guard !Task.isCancelled else { return }
            withAnimation(Self.yay) { kart.ozetBitti(tur.id) }
        case .sorun(let sorun):
            try? await Task.sleep(for: .seconds(AdaKarti.sorunSuresi))
            guard !Task.isCancelled else { return }
            withAnimation(Self.yay) { kart.sorunBitti(sorun) }
        default:
            break
        }
    }

    #if DEBUG
    /// Gorsel denetim: `HAALAND_SEKME=ev|gecmis|ayarlar` ile o sekmede acilir.
    private func onizlemeAyarla() {
        switch ProcessInfo.processInfo.environment["HAALAND_SEKME"] {
        case "ev": sekme = .ev
        case "gecmis": sekme = .gecmis
        case "ayarlar": sekme = .ayarlar
        default: break
        }
        if ProcessInfo.processInfo.environment["HAALAND_KONUS_ONIZLEME"] != nil {
            kart.akisDegisti(denetci.hal)
            if ProcessInfo.processInfo.environment["HAALAND_ADA_OZET"] == "1" { kart.sesBitti() }
        }
    }
    #endif
}

enum TelefonSekmesi: Hashable {
    case ev, gecmis, ayarlar
}

/// Ev sekmesi: gomulu panel (ust guvenli alanin altindan baslar, alt kenari
/// sekme cubugunda biter) + cubugun ustunde 40 pt'lik golge.
private struct EvSekmesi: View {
    let model: PanelModeli
    /// Sunucu adresi yokken "Ayarları aç".
    let ayarlariAc: () -> Void

    var body: some View {
        EvPaneli(model: model, ayarlariAc: ayarlariAc)
            .overlay(alignment: .bottom) {
                LinearGradient(colors: [Grafit.zemin.opacity(0), Grafit.zemin],
                               startPoint: .top, endPoint: .bottom)
                    .frame(height: 40)
                    .allowsHitTesting(false)
            }
            .onAppear { model.altBosluk = SekmeCubugu.tasma + 24 }
    }
}

// MARK: - sekme cubugu

/// Alttaki sekme cubugu: Ev · Geçmiş · [Konuş] · Ayarlar (T3Bosta).
struct SekmeCubugu: View {
    @Binding var sekme: TelefonSekmesi
    let genislik: CGFloat
    let altBosluk: CGFloat
    let hazirIsareti: Int

    static let satir: CGFloat = 54
    /// Konus dugmesinin cubugun ustune tastigi pay.
    static let tasma: CGFloat = 18

    /// Taslak: iki yanda ikiser pay, ortadaki konus 1,2 pay. Sagda tek
    /// sekme (Ayarlar) iki payin ortasinda durur; konus dugmesi ortada kalir.
    private var birim: CGFloat { max(0, genislik - 16) / 5.2 }

    var body: some View {
        HStack(spacing: 0) {
            dugme(.ev, "Ev", simge: .ev)
            dugme(.gecmis, "Geçmiş", simge: .gecmis)
            Color.clear
                .frame(width: birim * 1.2)
                .overlay(alignment: .top) {
                    SekmeKonusDugmesi(hazirIsareti: hazirIsareti)
                        .offset(y: -22)
                }
            dugme(.ayarlar, "Ayarlar", simge: .ayarlar, pay: 2)
        }
        .frame(height: Self.satir)
        .padding(.horizontal, 8)
        .padding(.top, 4)
        .padding(.bottom, max(altBosluk, 8))
        .background(alignment: .top) {
            Grafit.zemin
                .overlay(alignment: .top) { Rectangle().fill(Grafit.cizgi).frame(height: 1) }
        }
    }

    private func dugme(_ hedef: TelefonSekmesi, _ ad: String, simge: CizgiSimge.Tur,
                       pay: CGFloat = 1) -> some View {
        let secili = sekme == hedef
        return Button {
            sekme = hedef
        } label: {
            VStack(spacing: 3) {
                CizgiSimge(tur: simge).stroke(style: CizgiSimge.cizgi(24))
                    .frame(width: 24, height: 24)
                Text(ad).font(Grafit.yari(12))
            }
            .foregroundStyle(secili ? Grafit.yazi : Grafit.soluk)
            .frame(width: birim * pay)
            .frame(minHeight: 52)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(secili ? .isSelected : [])
    }
}

/// Ortadaki 68 pt'lik konus dugmesi: basili tut (birakinca gider), dokun
/// (kayit acik kalir, bir daha dokununca gider), yukari kaydir (vazgec),
/// dusunurken dokun (vazgec). 30 sn siniri denetcide.
struct SekmeKonusDugmesi: View {
    @Environment(KonusDenetcisi.self) private var denetci
    let hazirIsareti: Int
    /// Parmak dugmede. GestureState: dugme yok olursa kendiliginden sifirlanir.
    @GestureState private var basili = false
    @State private var baslatildi = false
    @State private var yukarida = false
    @State private var parlak = false

    static let boy: CGFloat = 68
    private static let vazgecMesafesi: CGFloat = -80

    var body: some View {
        dugme
            .frame(width: Self.boy, height: Self.boy)
            // Cubugun zeminiyle 6 pt'lik halka: dugme cubuktan tasar.
            .background(Circle().fill(Grafit.zemin).padding(-6))
            .overlay {
                Circle().strokeBorder(Grafit.yesil.opacity(parlak ? 0.9 : 0), lineWidth: 3).padding(-9)
            }
            .onChange(of: basili) { _, yeni in
                if !yeni { baslatildi = false; yukarida = false }
            }
            .onChange(of: hazirIsareti) { _, _ in
                withAnimation(.easeOut(duration: 0.25)) { parlak = true }
                Task {
                    try? await Task.sleep(for: .seconds(1.2))
                    withAnimation(.easeIn(duration: 0.5)) { parlak = false }
                }
            }
    }

    @ViewBuilder
    private var dugme: some View {
        switch denetci.hal {
        case .dusunuyor:
            Button { denetci.vazgecildi() } label: {
                CizgiSimge(tur: .kapat).stroke(style: CizgiSimge.cizgi(26))
                    .frame(width: 26, height: 26)
                    .foregroundStyle(Grafit.yazi)
                    .frame(width: Self.boy, height: Self.boy)
                    .background(Grafit.kabarik, in: Circle())
                    .contentShape(Circle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Vazgeç")
        case .sorun(let s) where s.baglantiYok:
            CizgiSimge(tur: .mikrofon).stroke(style: CizgiSimge.cizgi(26))
                .frame(width: 26, height: 26)
                .foregroundStyle(Grafit.soluk)
                .overlay { Rectangle().fill(Grafit.soluk).frame(width: 1.75, height: 30).rotationEffect(.degrees(-45)) }
                .frame(width: Self.boy, height: Self.boy)
                .overlay(Circle().strokeBorder(Grafit.soluk, style: StrokeStyle(lineWidth: 1.5, dash: [5, 4])))
                .accessibilityLabel("Bağlantı yok, konuşulamıyor")
        default:
            let dinliyor = denetci.akis.dinliyor
            Group {
                if kilitliKayit {
                    RoundedRectangle(cornerRadius: 5, style: .continuous).frame(width: 22, height: 22)
                } else {
                    CizgiSimge(tur: .mikrofon).stroke(style: CizgiSimge.cizgi(28))
                        .frame(width: 28, height: 28)
                }
            }
            .foregroundStyle(dinliyor ? Grafit.leylakMurekkep : Grafit.murekkep)
            .frame(width: Self.boy, height: Self.boy)
            .background(dinliyor ? Grafit.leylak : Grafit.kagit, in: Circle())
            .overlay {
                if dinliyor {
                    // Taslak: 6 pt zemin boslugu + 2,5 pt leylak halka.
                    Circle().strokeBorder(Grafit.leylak, lineWidth: 2.5).padding(-8.5)
                }
            }
            .overlay(alignment: .topTrailing) {
                if !dinliyor, let renk = durumNoktasi {
                    Circle().fill(renk).frame(width: 12, height: 12)
                        .background(Circle().fill(Grafit.zemin).padding(-3))
                        .offset(x: -2, y: 2)
                }
            }
            .scaleEffect(basili && !dinliyor ? 0.95 : 1)
            .opacity(yukarida ? 0.55 : 1)
            .contentShape(Circle())
            .gesture(basiliTut)
            .accessibilityLabel(etiket)
            .accessibilityAddTraits(.isButton)
            .accessibilityAction { erisilebilirDokunus() }
        }
    }

    /// Sag ustteki nokta: eve ulasiliyor (yesil); henuz bilinmiyorsa yok.
    private var durumNoktasi: Color? {
        switch denetci.baglanti {
        case .evAgi, .tailscale, .diger: Grafit.yesil
        case .bilinmiyor, .yok: nil
        }
    }

    private var kilitliKayit: Bool {
        if case .dinliyor(kilitli: true) = denetci.hal { return true }
        return false
    }

    private var basiliTut: some Gesture {
        DragGesture(minimumDistance: 0)
            .updating($basili) { _, durum, _ in durum = true }
            .onChanged { deger in
                if !baslatildi {
                    baslatildi = true
                    denetci.basildi()
                }
                yukarida = denetci.hal == .dinliyor(kilitli: false)
                    && deger.translation.height < Self.vazgecMesafesi
            }
            .onEnded { deger in
                let vazgec = deger.translation.height < Self.vazgecMesafesi
                baslatildi = false
                yukarida = false
                denetci.birakildi(vazgec: vazgec)
            }
    }

    /// VoiceOver: tek dokunus kaydi acar, ikincisi yollar.
    private func erisilebilirDokunus() {
        if denetci.akis.dinliyor {
            denetci.gonder()
        } else {
            denetci.basildi()
            denetci.birakildi()   // kisa basis: kilitli kayit
        }
    }

    private var etiket: String {
        switch denetci.hal {
        case .dinliyor(let kilitli):
            if kilitli { return "Dokun, gönder" }
            return yukarida ? "Bırak, vazgeç" : "Dinliyor, bırakınca gönderilir"
        default:
            return denetci.akis.devamBekleniyor ? "Basılı tut, devam et" : "Basılı tut, konuş"
        }
    }
}

// MARK: - cizgi simgeler (taslaktaki 24x24 SVG'ler)

/// Taslaktaki ince cizgili simgeler, 24x24 kutuda: ev, saat, ayarlar,
/// mikrofon, kapat. Dolgu yok; `stroke(style: CizgiSimge.cizgi(boy))`.
struct CizgiSimge: Shape {
    enum Tur { case ev, gecmis, ayarlar, mikrofon, kapat }
    let tur: Tur

    static func cizgi(_ boy: CGFloat, kalinlik: CGFloat = 1.75) -> StrokeStyle {
        StrokeStyle(lineWidth: kalinlik * boy / 24, lineCap: .round, lineJoin: .round)
    }

    func path(in r: CGRect) -> Path {
        let o = r.width / 24
        func n(_ x: CGFloat, _ y: CGFloat) -> CGPoint { CGPoint(x: r.minX + x * o, y: r.minY + y * o) }
        func daire(_ x: CGFloat, _ y: CGFloat, _ yc: CGFloat) -> CGRect {
            CGRect(x: r.minX + (x - yc) * o, y: r.minY + (y - yc) * o, width: 2 * yc * o, height: 2 * yc * o)
        }
        var p = Path()
        switch tur {
        case .ev:
            p.move(to: n(4, 11)); p.addLine(to: n(12, 5)); p.addLine(to: n(20, 11)); p.addLine(to: n(20, 19))
            p.addQuadCurve(to: n(19, 20), control: n(20, 20))
            p.addLine(to: n(15, 20)); p.addLine(to: n(15, 15)); p.addLine(to: n(9, 15)); p.addLine(to: n(9, 20))
            p.addLine(to: n(5, 20))
            p.addQuadCurve(to: n(4, 19), control: n(4, 20))
            p.closeSubpath()
        case .gecmis:
            p.addEllipse(in: daire(12, 12, 8.5))
            p.move(to: n(12, 7.5)); p.addLine(to: n(12, 12)); p.addLine(to: n(15, 14))
        case .ayarlar:
            p.move(to: n(4, 7)); p.addLine(to: n(13, 7))
            p.move(to: n(17, 7)); p.addLine(to: n(20, 7))
            p.move(to: n(4, 17)); p.addLine(to: n(8, 17))
            p.move(to: n(12, 17)); p.addLine(to: n(20, 17))
            p.addEllipse(in: daire(15, 7, 2))
            p.addEllipse(in: daire(10, 17, 2))
        case .mikrofon:
            p.addRoundedRect(in: CGRect(x: r.minX + 9 * o, y: r.minY + 3 * o, width: 6 * o, height: 11 * o),
                             cornerSize: CGSize(width: 3 * o, height: 3 * o))
            p.move(to: n(5.5, 11))
            p.addArc(center: n(12, 11), radius: 6.5 * o, startAngle: .degrees(180), endAngle: .degrees(0), clockwise: true)
            p.move(to: n(12, 17.5)); p.addLine(to: n(12, 21))
        case .kapat:
            p.move(to: n(7, 7)); p.addLine(to: n(17, 17))
            p.move(to: n(17, 7)); p.addLine(to: n(7, 17))
        }
        return p
    }
}
#endif
