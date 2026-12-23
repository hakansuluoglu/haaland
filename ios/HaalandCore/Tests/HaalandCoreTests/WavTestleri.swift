import Testing
import Foundation
@testable import HaalandCore

struct WavTestleri {
    private func sessizlik(_ sn: Double) -> [Int16] {
        [Int16](repeating: 0, count: Int(sn * 16_000))
    }

    @Test func baslikSozlesmedekiBicimdedir() throws {
        let wav = Wav.kodla([1, -2, Int16.max, Int16.min])
        let b = [UInt8](wav)

        #expect(b.count == 44 + 8)
        #expect(Array(b[0..<4]) == Array("RIFF".utf8))
        #expect(Array(b[8..<16]) == Array("WAVEfmt ".utf8))
        // RIFF boyu = toplam - 8
        #expect(UInt32(b[4]) | UInt32(b[5]) << 8 == UInt32(b.count - 8))
        // PCM=1, mono=1, 16000 Hz (0x3E80), 32000 bayt/sn, blok 2, 16 bit
        #expect(Array(b[20..<36]) == [1, 0, 1, 0, 0x80, 0x3E, 0, 0, 0x00, 0x7D, 0, 0, 2, 0, 16, 0])
        #expect(Array(b[36..<40]) == Array("data".utf8))
        #expect(Array(b[40..<44]) == [8, 0, 0, 0])
        // Ornekler little-endian
        #expect(Array(b[44...]) == [1, 0, 0xFE, 0xFF, 0xFF, 0x7F, 0x00, 0x80])
    }

    @Test func kodlananDenetimdenGecerVeSuresiDoner() throws {
        #expect(try Wav.denetle(Wav.kodla(sessizlik(1.5))) == 1.5)
        #expect(try Wav.denetle(Wav.kodla(sessizlik(0.1))) == 0.1)
    }

    @Test func otuzSaniyeyiAsanKisimKesilir() throws {
        let wav = Wav.kodla(sessizlik(30.2))
        #expect(wav.count == 44 + 30 * 16_000 * 2)
        #expect(try Wav.denetle(wav) == 30)
    }

    @Test func cokKisaKayitGecmez() {
        #expect(throws: Wav.Hata.cokKisa) { try Wav.denetle(Wav.kodla(sessizlik(0.05))) }
        #expect(throws: Wav.Hata.cokKisa) { try Wav.denetle(Wav.kodla([])) }
    }

    @Test func wavOlmayanGovdeGecmez() {
        #expect(throws: Wav.Hata.bicimYanlis) { try Wav.denetle(Data("merhaba".utf8)) }
        #expect(throws: Wav.Hata.bicimYanlis) { try Wav.denetle(Data()) }
    }

    @Test func yanlisOrnekHiziGecmez() {
        var b = [UInt8](Wav.kodla(sessizlik(1)))
        b[24] = 0x44; b[25] = 0xAC  // 44100
        #expect(throws: Wav.Hata.ozellikYanlis) { try Wav.denetle(Data(b)) }
    }

    @Test func otuzSaniyedenUzunGovdeGecmez() {
        // Elle uzatilmis govde (kodla zaten keser).
        var b = [UInt8](Wav.kodla(sessizlik(30)))
        let fazla = 16_000 * 2
        b += [UInt8](repeating: 0, count: fazla)
        let boy = UInt32(30 * 16_000 * 2 + fazla)
        b[40] = UInt8(boy & 0xFF); b[41] = UInt8((boy >> 8) & 0xFF); b[42] = UInt8((boy >> 16) & 0xFF)
        #expect(throws: Wav.Hata.cokUzun) { try Wav.denetle(Data(b)) }
    }

    /// iOS'un yazdigi WAV'larda fmt ile data arasinda FLLR dolgusu olur.
    @Test func fmtIleDataArasindakiEkParcaAtlanir() throws {
        let duz = [UInt8](Wav.kodla(sessizlik(0.5)))
        let fllr: [UInt8] = Array("FLLR".utf8) + [3, 0, 0, 0] + [0, 0, 0, 0]  // tek boy + hiza
        let b = Array(duz[0..<36]) + fllr + Array(duz[36...])
        #expect(try Wav.denetle(Data(b)) == 0.5)
    }

    @Test func kayanNoktaOnAltiBiteKirpilarakCevrilir() {
        #expect(Wav.int16(0) == 0)
        #expect(Wav.int16(1) == Int16.max)
        #expect(Wav.int16(-1) == -Int16.max)
        #expect(Wav.int16(3.5) == Int16.max)
        #expect(Wav.int16(-9) == -Int16.max)
        #expect(Wav.int16(.nan) == 0)
        #expect(Wav.int16(0.5) == 16384)
    }

    @Test func seviyeSessizliktaSifirYuksekSesteBir() {
        let sessiz = [Float](repeating: 0, count: 256)
        let yuksek = [Float](repeating: 0.9, count: 256)
        let orta = [Float](repeating: 0.01, count: 256)  // -40 dB
        #expect(sessiz.withUnsafeBufferPointer(Wav.seviye) == 0)
        #expect(yuksek.withUnsafeBufferPointer(Wav.seviye) == 1)
        let o = orta.withUnsafeBufferPointer(Wav.seviye)
        #expect(abs(o - 0.25) < 0.01)
        #expect([Float]().withUnsafeBufferPointer(Wav.seviye) == 0)
    }
}
