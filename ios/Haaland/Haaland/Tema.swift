import SwiftUI

/// Ayarlar ekraninin paleti ve yazilari (geri kalan ekranlar `Grafit`).
enum Tema {
    // Durum renkleri
    static let iyi     = Color(hex: 0x34C98A)   // adres cevap veriyor
    static let kotu    = Color(hex: 0xFF9C5A)   // cevap yok, gecersiz adres

    // Zeminler
    static let zemin   = Color(hex: 0x0D0910)
    static let kart    = Color(hex: 0x241A24)

    // Tipografi (DM Sans)
    static func kartBaslik() -> Font { .custom("DMSans-SemiBold", size: 18, relativeTo: .headline) }
    static func govde() -> Font     { .custom("DMSans-Regular", size: 15, relativeTo: .body) }
    static func etiket() -> Font    { .custom("DMSans-SemiBold", size: 12.5, relativeTo: .caption) }
}

extension Color {
    init(hex: UInt32) {
        self.init(.sRGB,
                  red: Double((hex >> 16) & 0xFF) / 255,
                  green: Double((hex >> 8) & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255)
    }
}
