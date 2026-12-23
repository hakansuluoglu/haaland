import SwiftUI
import HaalandCore

@main
struct HaalandApp: App {
    @State private var ayarlar: Ayarlar
    /// Konus ekrani, Mac menu cubugu ve ⌥Boşluk ayni denetciyi paylasir.
    @State private var konus: KonusDenetcisi

    init() {
        _ayarlar = State(initialValue: Ayarlar())
        // Eylem Dugmesi niyeti de ayni ornegi kullanir (KonusKontrolu.swift).
        let k = KonusDenetcisi.paylasilan
        _konus = State(initialValue: k)
        #if os(macOS)
        KisayolTusu.ortak.kaydet { basildi in k.kisayol(basildi: basildi) }
        #endif
        #if DEBUG
        // Teshis: Mac'ten `devicectl ... launch --console` ile
        // HAALAND_EV_DENE=1 verilince ev sunucusuna tek istek atar, ham
        // hatayi konsola yazar (Ev istemcisi hatayi "ulasamadim"a ceviriyor).
        if ProcessInfo.processInfo.environment["HAALAND_EV_DENE"] == "1" {
            Task.detached { await Self.evDene() }
        }
        if let hal = ProcessInfo.processInfo.environment["HAALAND_KONUS_ONIZLEME"] {
            k.onizle(hal)
        }
        #if os(iOS)
        // Canli Etkinlik'in Eylem Dugmesi halleri:
        // `HAALAND_CANLI_ONIZLEME=dinliyor|izin|izin-ayarlar|duyamadi|acilmadi`
        // ile acilinca etkinlik o halde baslar ve kalir (mikrofon / ag yok).
        if let hal = ProcessInfo.processInfo.environment["HAALAND_CANLI_ONIZLEME"] {
            Task { @MainActor in
                try? await Task.sleep(for: .seconds(1.5))
                let simdi = Date()
                let durum: KonusEtkinligi.Durum = switch hal {
                case "izin": KonusEtkinligi.izinGerek(reddedildi: false, zaman: simdi)
                case "izin-ayarlar": KonusEtkinligi.izinGerek(reddedildi: true, zaman: simdi)
                case "duyamadi": KonusEtkinligi.duyamadi(zaman: simdi)
                case "acilmadi": KonusEtkinligi.mikrofonAcilmadi(zaman: simdi)
                default: KonusEtkinligi.dinliyor(baslangic: simdi.addingTimeInterval(-4))
                }
                k.canli.onizle(durum)
            }
        }
        #endif
        if ProcessInfo.processInfo.environment["HAALAND_KONUS_SENTETIK"] == "1" {
            Task { @MainActor in
                try? await Task.sleep(for: .seconds(1))
                k.sentetikTur()
            }
        }
        #if os(macOS)
        // Menu cubugu penceresini PNG'ye cizer (pencere acmadan gorsel denetim).
        if let yol = ProcessInfo.processInfo.environment["HAALAND_MAC_PENCERE_PNG"] {
            let a = _ayarlar.wrappedValue
            Task { @MainActor in
                try? await Task.sleep(for: .seconds(2))
                let r = ImageRenderer(content: MacMenuPenceresi().ortam(a, k))
                r.scale = 2
                if let cg = r.cgImage,
                   let png = NSBitmapImageRep(cgImage: cg).representation(using: .png, properties: [:]) {
                    try? png.write(to: URL(fileURLWithPath: yol))
                }
            }
        }
        #endif
        #endif
    }

    #if DEBUG
    private static func evDene() async {
        let adresler = Ayarlar.kayitliAdresler()
        print("EV_DENE adaylar: \(adresler.adaylar)")
        guard let taban = await EvAdresSecici(adresler: adresler).adres() else {
            print("EV_DENE adres yok (Ayarlar bos)")
            return
        }
        print("EV_DENE secilen adres: \(taban)")
        let url = taban.appendingPathComponent("erisim")
        var istek = URLRequest(url: url)
        istek.timeoutInterval = 10
        do {
            let (veri, cevap) = try await URLSession.shared.data(for: istek)
            let kod = (cevap as? HTTPURLResponse)?.statusCode ?? -1
            print("EV_DENE http \(kod): \(String(decoding: veri, as: UTF8.self))")
        } catch let hata as URLError {
            print("EV_DENE URLError \(hata.code.rawValue): \(hata.localizedDescription)")
            print("EV_DENE ayrinti: \(hata.userInfo)")
        } catch {
            print("EV_DENE hata: \(error)")
        }
    }
    #endif

    var body: some Scene {
        #if os(macOS)
        macSahneleri
        #else
        anaPencere
        #endif
    }

    private var anaPencere: some Scene {
        WindowGroup(id: "ana") {
            #if os(iOS)
            TelefonAnaGorunum()
                .ortam(ayarlar, konus)
            #endif
        }
    }

    #if os(macOS)
    @SceneBuilder
    private var macSahneleri: some Scene {
        // Ana pencere: solda gomulu ev paneli,
        // sagda hep acik ses sutunu. Yeni kimlik: eski telefon boyu
        // pencerenin kayitli cercevesi (420x860) geri yuklenmesin.
        Window("Haaland", id: "ev") {
            MacAnaPencere()
                .ortam(ayarlar, konus)
        }
        .defaultSize(width: 1200, height: 800)
        .windowResizability(.contentMinSize)
        .defaultLaunchBehavior(.presented)
        .windowToolbarStyle(.unified(showsTitle: false))

        MenuBarExtra {
            MacMenuPenceresi()
                .ortam(ayarlar, konus)
        } label: {
            MenuCubuguSimgesi()
                .environment(konus)
                .modifier(AnaPencereGuvencesi())
        }
        .menuBarExtraStyle(.window)

        Settings {
            AyarlarGorunumu()
                .ortam(ayarlar, konus)
                .frame(minWidth: 420, minHeight: 520)
        }
    }
    #endif
}

private extension View {
    func ortam(_ ayarlar: Ayarlar, _ konus: KonusDenetcisi) -> some View {
        environment(ayarlar)
            .environment(konus)
            // Tema.swift tek bir (koyu) palet tanimliyor — acik tema
            // yok. Sistem acik moddayken bile karanlik sabit kalir,
            // aksi halde Tema renkleri acik zeminle okunmaz hale gelir.
            // Tasarim notu: "Karanlık tema ikincil değil, asıl kullanım hali."
            .preferredColorScheme(.dark)
    }
}
