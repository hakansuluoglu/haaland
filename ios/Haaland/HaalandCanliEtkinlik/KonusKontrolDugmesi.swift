import SwiftUI
import WidgetKit
import AppIntents

/// "Haaland’la konuş" kontrolu: Ayarlar › Eylem Dugmesi › Denetimler'den
/// (ya da Denetim Merkezi / kilit ekrani) secilir. Basinca uygulama
/// acilmadan dinler (ada "Dinliyor"), susunca eve yollar; dinlerken bir
/// daha basmak hemen yollar. Niyet uygulamanin surecinde calisir
/// (`KonusKontrolNiyeti`, KonusKontrolu.swift — iki hedefte de derlenir).
struct KonusKontrolDugmesi: ControlWidget {
    static let tur = "haaland.KonusKontrolu"

    var body: some ControlWidgetConfiguration {
        StaticControlConfiguration(kind: Self.tur) {
            ControlWidgetButton(action: KonusKontrolNiyeti()) {
                Label("Haaland’la konuş", systemImage: "mic")
            }
            .tint(Renk.leylak)
        }
        .displayName("Haaland’la konuş")
        .description("Basınca dinler, susunca söylediğini eve yollar.")
    }
}
