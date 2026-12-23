import Foundation

/// `POST /konus`'un istedigi ses bicimi: RIFF/WAVE, PCM 16 bit, mono,
/// 16000 Hz, 0,1–30 sn (bkz. ev/konus.py sozlesmesi). Saf kod: kayit
/// (AVAudioEngine) uygulamada, bicim burada.
public enum Wav {
    public static let ornekHizi = 16_000
    public static let enKisaSn = 0.1
    public static let enUzunSn = 30.0
    /// Sunucu 30 sn'den uzun kaydi 413 ile geri cevirir; ornekleme
    /// donusturucusunun birkac fazla ornegi bile kaydi yakmasin.
    public static let enCokOrnek = Int(enUzunSn) * ornekHizi
    public static let enAzOrnek = Int(enKisaSn * Double(ornekHizi))

    public enum Hata: Error, Equatable, Sendable {
        /// RIFF/WAVE degil ya da parcalari bozuk.
        case bicimYanlis
        /// PCM 16 bit / mono / 16 kHz degil.
        case ozellikYanlis
        case cokKisa
        case cokUzun
    }

    /// 16 bit ornekleri 44 baytlik klasik baslikla WAV'a sarar. 30 sn'yi
    /// asan kisim kesilir.
    public static func kodla(_ ornekler: [Int16]) -> Data {
        let kare = min(ornekler.count, enCokOrnek)
        let veriBoyu = kare * 2
        var d = Data(capacity: 44 + veriBoyu)
        d.append(contentsOf: Array("RIFF".utf8))
        d.ekle32(UInt32(36 + veriBoyu))
        d.append(contentsOf: Array("WAVE".utf8))
        d.append(contentsOf: Array("fmt ".utf8))
        d.ekle32(16)                              // fmt parca boyu
        d.ekle16(1)                               // PCM
        d.ekle16(1)                               // mono
        d.ekle32(UInt32(ornekHizi))
        d.ekle32(UInt32(ornekHizi * 2))           // bayt / sn
        d.ekle16(2)                               // blok hizasi
        d.ekle16(16)                              // bit
        d.append(contentsOf: Array("data".utf8))
        d.ekle32(UInt32(veriBoyu))
        ornekler.prefix(kare).withUnsafeBufferPointer { tampon in
            for o in tampon { d.ekle16(UInt16(bitPattern: o)) }
        }
        return d
    }

    /// Govde sunucunun kabul edecegi bicimde mi? Suresini (sn) doner.
    /// fmt ile data arasindaki ek parcalar (iOS'un FLLR dolgusu) atlanir.
    public static func denetle(_ veri: Data) throws(Hata) -> Double {
        let b = [UInt8](veri)
        guard b.count >= 12,
              b[0..<4].elementsEqual("RIFF".utf8),
              b[8..<12].elementsEqual("WAVE".utf8) else { throw .bicimYanlis }
        var i = 12
        var fmtTamam = false
        while i + 8 <= b.count {
            let ad = b[i..<(i + 4)]
            let boy = Int(oku32(b, i + 4))
            let govde = i + 8
            if ad.elementsEqual("fmt ".utf8) {
                guard boy >= 16, govde + 16 <= b.count else { throw .bicimYanlis }
                let tur = oku16(b, govde)
                let kanal = oku16(b, govde + 2)
                let hiz = oku32(b, govde + 4)
                let bit = oku16(b, govde + 14)
                guard tur == 1, kanal == 1, hiz == UInt32(ornekHizi), bit == 16 else {
                    throw .ozellikYanlis
                }
                fmtTamam = true
            } else if ad.elementsEqual("data".utf8) {
                guard fmtTamam else { throw .bicimYanlis }
                let gercek = min(boy, b.count - govde)
                let sure = Double(gercek / 2) / Double(ornekHizi)
                if sure < enKisaSn { throw .cokKisa }
                if gercek / 2 > enCokOrnek { throw .cokUzun }
                return sure
            }
            // Parcalar cift bayta hizalidir.
            i = govde + boy + (boy & 1)
        }
        throw .bicimYanlis
    }

    /// -1...1 arasi kayan noktali ornegi 16 bite cevirir (tasan kirpilir).
    public static func int16(_ ornek: Float) -> Int16 {
        guard ornek.isFinite else { return 0 }
        let k = max(-1, min(1, ornek))
        return Int16((k * Float(Int16.max)).rounded())
    }

    /// Orneklerin RMS genligini kaba bir 0...1 seviyeye cevirir (yalniz
    /// ses olcer cubuklari icin). -50 dB alt, -10 dB ust sinir.
    public static func seviye(_ ornekler: UnsafeBufferPointer<Float>) -> Double {
        guard !ornekler.isEmpty else { return 0 }
        var toplam: Float = 0
        for o in ornekler where o.isFinite { toplam += o * o }
        let rms = (toplam / Float(ornekler.count)).squareRoot()
        let db = 20 * log10(max(rms, 0.00001))
        return Double(min(max((db + 50) / 40, 0), 1))
    }

    private static func oku16(_ b: [UInt8], _ i: Int) -> UInt16 {
        UInt16(b[i]) | UInt16(b[i + 1]) << 8
    }

    private static func oku32(_ b: [UInt8], _ i: Int) -> UInt32 {
        UInt32(b[i]) | UInt32(b[i + 1]) << 8 | UInt32(b[i + 2]) << 16 | UInt32(b[i + 3]) << 24
    }
}

private extension Data {
    mutating func ekle16(_ deger: UInt16) {
        append(UInt8(deger & 0xFF))
        append(UInt8(deger >> 8))
    }

    mutating func ekle32(_ deger: UInt32) {
        for kaydir in stride(from: 0, to: 32, by: 8) { append(UInt8((deger >> UInt32(kaydir)) & 0xFF)) }
    }
}
