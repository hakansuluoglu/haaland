import Foundation
import Observation
import AVFoundation

/// Haaland'in cevabini (sunucudan gelen MP3) calar. Ekrandaki calma
/// satiri `caliyor`, `konum` ve `sure`yi okur.
@Observable
@MainActor
final class SesCalici {
    private(set) var caliyor = false
    private(set) var konum: TimeInterval = 0
    private(set) var sure: TimeInterval = 0
    /// Son cevabin sesi var mi (yeniden dinlenebilir).
    private(set) var sesVar = false

    /// Calma bitince (ya da durdurulunca): iOS ses oturumunu birakmak icin.
    var bitti: (() -> Void)?

    private var oynatici: AVAudioPlayer?
    private var izleme: Task<Void, Never>?

    /// Yeni cevabin sesini yukler ve calar. Cozulemezse false (yazi kalir).
    @discardableResult
    func cal(_ veri: Data) -> Bool {
        durdur()
        guard let o = try? AVAudioPlayer(data: veri, fileTypeHint: AVFileType.mp3.rawValue) else {
            oynatici = nil
            sesVar = false
            return false
        }
        oynatici = o
        sesVar = true
        sure = o.duration
        return bastan()
    }

    /// Sesi calmadan yukler (cevap arka planda geldi): "Tekrar dinle" hazir.
    func yukle(_ veri: Data) {
        durdur()
        guard let o = try? AVAudioPlayer(data: veri, fileTypeHint: AVFileType.mp3.rawValue) else {
            oynatici = nil
            sesVar = false
            return
        }
        oynatici = o
        sesVar = true
        sure = o.duration
        konum = 0
    }

    /// Son cevabi bastan calar.
    @discardableResult
    func bastan() -> Bool {
        guard let o = oynatici else { return false }
        o.currentTime = 0
        o.prepareToPlay()
        guard o.play() else { return false }
        caliyor = true
        konum = 0
        izleme?.cancel()
        izleme = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .milliseconds(100))
                guard let self, let o = self.oynatici else { return }
                self.konum = o.currentTime
                if !o.isPlaying {
                    self.konum = self.sure
                    self.durdu()
                    return
                }
            }
        }
        return true
    }

    func durdur() {
        guard caliyor else { return }
        oynatici?.stop()
        durdu()
    }

    /// Yeni kayit basliyor: eski cevabin sesi unutulur.
    func unut() {
        durdur()
        oynatici = nil
        sesVar = false
        konum = 0
        sure = 0
    }

    private func durdu() {
        izleme?.cancel()
        izleme = nil
        caliyor = false
        bitti?()
    }
}
