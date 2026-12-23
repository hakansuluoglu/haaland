import SwiftUI
import HaalandCore

/// Ev sunucusunun adresleri: ev agi (LAN) ve istege bagli Tailscale.
/// iPhone'da Ayarlar sekmesi, Mac'te Ayarlar penceresi. Adres hic
/// yazilmamissa (ilk acilis) ustte ne gerektigi yazar.
struct AyarlarGorunumu: View {
    @Environment(Ayarlar.self) private var ayarlar
    @Environment(KonusDenetcisi.self) private var denetci
    @Environment(\.dismiss) private var kapat

    @State private var evAgiHali: AlanHali = .bilinmiyor
    @State private var uzakHali: AlanHali = .bilinmiyor
    /// iPhone'da Ayarlar sekmesi: kapatilacak bir yaprak yok, "Bitti" cikmaz.
    var sekmede = false

    var body: some View {
        @Bindable var ayarlar = ayarlar
        NavigationStack {
            Form {
                if !ayarlar.kurulumTamam {
                    Section {
                        Text("Haaland’ın ev sunucusunu bulması için adresi lazım. Ev ağındaki adres yeterli; Tailscale adresi sonradan da eklenebilir.")
                            .font(Tema.govde())
                            .foregroundStyle(.secondary)
                    }
                    .listRowBackground(Color.clear)
                }

                Section("Ev sunucusu") {
                    VStack(alignment: .leading, spacing: 4) {
                        HStack {
                            TextField("Ev ağı", text: $ayarlar.evAgiAdresi,
                                      prompt: Text(verbatim: "http://192.168.1.50:8757"))
                                .adresAlani()
                                .onSubmit { Task { await uygulaVeYokla() } }
                            AlanRozeti(hal: evAgiHali)
                        }
                        Text("Ev ağı adresi: evdeyken kullanılır. Sunucunun ev ağındaki adresi ve kapısı, http:// ile.")
                            .font(Tema.etiket())
                            .foregroundStyle(.secondary)
                    }

                    VStack(alignment: .leading, spacing: 4) {
                        HStack {
                            TextField("Tailscale", text: $ayarlar.uzakAdres,
                                      prompt: Text(verbatim: "http://100.64.0.2:8757"))
                                .adresAlani()
                                .onSubmit { Task { await uygulaVeYokla() } }
                            AlanRozeti(hal: uzakHali)
                        }
                        Text("Tailscale adresi, isteğe bağlı: ev ağı cevap vermezse (evde değilken) bu adres denenir.")
                            .font(Tema.etiket())
                            .foregroundStyle(.secondary)
                    }
                }
                .listRowBackground(Tema.kart)

                Section {
                    Button {
                        Task { await kaydetVeBagla() }
                    } label: {
                        Text("Kaydet ve bağlan")
                            .font(Tema.kartBaslik())
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.borderedProminent)
                }
                .listRowBackground(Color.clear)
            }
            .scrollContentBackground(.hidden)
            .background(Tema.zemin)
            .navigationTitle("Ayarlar")
            .toolbar {
                if !sekmede {
                    ToolbarItem(placement: .confirmationAction) {
                        Button("Bitti") { kapat() }
                    }
                }
            }
            .task { await durumlariYenile() }
            // Kaydetmeden cikildiysa da yazilan adresler kullanilsin.
            .onDisappear {
                let yeni = ayarlar.adresler
                if yeni != denetci.adresler { Task { await denetci.adresleriUygula(yeni) } }
            }
        }
    }

    private func kaydetVeBagla() async {
        await uygulaVeYokla()
        if ayarlar.kurulumTamam, !sekmede { kapat() }
    }

    /// Adresleri konus denetcisine (ve onunla paylasan ekranlara) verir,
    /// alanlarin rozetlerini yeniler.
    private func uygulaVeYokla() async {
        async let alanlar: Void = durumlariYenile()
        await denetci.adresleriUygula(ayarlar.adresler)
        await alanlar
    }

    private func durumlariYenile() async {
        let evAgi = ayarlar.evAgiAdresi
        let uzak = ayarlar.uzakAdres
        evAgiHali = Self.ilkHal(evAgi)
        uzakHali = Self.ilkHal(uzak)
        async let e = Self.yokla(evAgi)
        async let u = Self.yokla(uzak)
        (evAgiHali, uzakHali) = await (e, u)
    }

    /// Bos, gecersiz (orn. `http://` yok) ya da denenecek.
    nonisolated private static func ilkHal(_ yazi: String) -> AlanHali {
        if yazi.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty { return .bos }
        return EvAdresi.coz(yazi) == nil ? .gecersiz : .kontrolEdiliyor
    }

    /// Sunucu bu adreste cevap veriyor mu (`GET /erisim`). 403 de cevaptir:
    /// sunucu bulundu, bu cihaza izin vermiyor (bkz. ev/README.md erisim).
    nonisolated private static func yokla(_ yazi: String) async -> AlanHali {
        let ilk = ilkHal(yazi)
        guard ilk == .kontrolEdiliyor, let taban = EvAdresi.coz(yazi) else { return ilk }
        do {
            _ = try await Ev(taban: taban).erisim()
            return .bagli
        } catch EvHatasi.erisimYok {
            return .bagli
        } catch {
            return .kapali
        }
    }
}

/// Alanin canli baglanti durumu — dolu halde her adresin yaninda rozet.
private enum AlanHali {
    case bilinmiyor
    case kontrolEdiliyor
    case bagli
    case kapali
    /// Yazi adres olarak okunamadi (en sik: `http://` unutulmus).
    case gecersiz
    /// Alan bos.
    case bos
}

private struct AlanRozeti: View {
    let hal: AlanHali

    var body: some View {
        Group {
            switch hal {
            case .bilinmiyor, .bos:
                EmptyView()
            case .kontrolEdiliyor:
                ProgressView().controlSize(.small)
            case .bagli:
                Etiket(yazi: "bağlı", renk: Tema.iyi)
            case .kapali:
                Etiket(yazi: "cevap yok", renk: Tema.kotu)
            case .gecersiz:
                Etiket(yazi: "geçersiz", renk: Tema.kotu)
            }
        }
    }

    private struct Etiket: View {
        let yazi: String
        let renk: Color
        var body: some View {
            Text(yazi)
                .font(Tema.etiket())
                .foregroundStyle(renk)
                .padding(.horizontal, 8)
                .padding(.vertical, 3)
                .background(renk.opacity(0.15), in: .capsule)
        }
    }
}

private extension View {
    /// Adres alanlari: otomatik buyuk harf ve duzeltme yok, iPhone'da adres
    /// klavyesi. `textInputAutocapitalization` / `keyboardType` yalniz iOS'ta var.
    @ViewBuilder
    func adresAlani() -> some View {
        #if os(iOS)
        self.textInputAutocapitalization(.never)
            .keyboardType(.URL)
            .autocorrectionDisabled()
        #else
        self.autocorrectionDisabled()
        #endif
    }
}
