import Foundation

/// Butun `Kimlikli` degerlerin paylastigi sayac. Sayac olmadan SwiftUI ayni
/// icerigi "degismedi" sayip eski Task'i sureklestirir, sure dolmadan
/// gosterge erken kaybolur ya da hic sifirlanmaz. Uretim hep MainActor'da
/// (modeller, SwiftUI View'lari) oldugundan izolasyon buraya kilitlenir.
@MainActor
private enum KimlikSayaci {
    static var deger = 0
    static func sonraki() -> Int {
        deger += 1
        return deger
    }
}

/// Kimlikli sarmalayici — `.task(id:)` ile kullanilacak her gecici gostergeyi
/// (orn. kahve sayfasinin hata seridi) sarar: ayni metin arka arkaya gelse
/// bile zamanlayici her seferinde yeniden baslar.
@MainActor
struct Kimlikli<Deger>: Identifiable {
    let id: Int
    let deger: Deger

    init(_ deger: Deger) {
        id = KimlikSayaci.sonraki()
        self.deger = deger
    }
}
