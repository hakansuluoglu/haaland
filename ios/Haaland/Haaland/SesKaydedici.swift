import Foundation
import AVFoundation
import HaalandCore

/// Mikrofonu 16 kHz / mono / 16 bit orneklere ceviren kaydedici
/// (`POST /konus` bicimi; WAV basligi HaalandCore `Wav`'da).
///
/// Girisin donanim bicimi (44,1 / 48 kHz float, Mac'te bazen cok kanal)
/// `AVAudioConverter` ile cevrilir. Tap geri cagrisi ses is parcaciginda
/// calisir: MainActor'a BAGLI DEGIL (MainActor'a bagli geri cagri SIGTRAP
/// ile cokuyordu). Ortak durum kilitli.
///
/// Her kayit yeni bir `AVAudioEngine` kullanir: ses yolu degisince
/// (Bluetooth kulaklik takildi) eski motorun bicimi bayatlar ve
/// `installTap` yakalanamayan bir istisnayla cokertir.
final class SesKaydedici: @unchecked Sendable {
    enum Hata: Error { case girisYok, donusturucuYok }

    private var motor: AVAudioEngine?
    private let kilit = NSLock()
    private var ornekler: [Int16] = []
    private var donusturucu: AVAudioConverter?
    private let hedef = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: Double(Wav.ornekHizi),
                                      channels: 1, interleaved: true)!

    var calisiyor: Bool { motor != nil }

    /// Kayitta her arabellekte 0...1 ses seviyesi ve arabellegin suresi (sn;
    /// sessizlik bekcisi sesin kendi zamanini sayar), ses is parcacigindan.
    var seviyeGeldi: (@Sendable (Double, TimeInterval) -> Void)?

    /// Kayit baslar. iOS'ta ses oturumu cagiran tarafindan acilmis olmali.
    func baslat() throws {
        if calisiyor { iptal() }
        let yeni = AVAudioEngine()
        let girdi = yeni.inputNode
        let bicim = girdi.outputFormat(forBus: 0)
        guard bicim.sampleRate > 0, bicim.channelCount > 0 else { throw Hata.girisYok }
        try hazirla(kaynak: bicim)

        let seviyeGeldi = self.seviyeGeldi
        let hiz = bicim.sampleRate
        girdi.installTap(onBus: 0, bufferSize: 2048, format: bicim) { [weak self] arabellek, _ in
            guard let self else { return }
            self.ekle(arabellek)
            if let kanal = arabellek.floatChannelData {
                let seviye = Wav.seviye(UnsafeBufferPointer(start: kanal[0], count: Int(arabellek.frameLength)))
                seviyeGeldi?(seviye, Double(arabellek.frameLength) / hiz)
            }
        }
        yeni.prepare()
        do {
            try yeni.start()
        } catch {
            girdi.removeTap(onBus: 0)
            throw error
        }
        motor = yeni
    }

    /// Kaydi bitirir, toplanan ornekleri doner (en cok 30 sn).
    func durdur() -> [Int16] {
        kapat()
        bosalt()
        return topla()
    }

    /// Kaydi bitirir, ornekleri atar.
    func iptal() {
        kapat()
        _ = topla()
    }

    /// Verilen kaynak bicimi icin donusturucu kurar, eski ornekleri atar.
    func hazirla(kaynak: AVAudioFormat) throws {
        guard let d = AVAudioConverter(from: kaynak, to: hedef) else { throw Hata.donusturucuYok }
        d.downmix = true
        donusturucu = d
        kilit.withLock { ornekler.removeAll(keepingCapacity: true) }
    }

    /// Toplanan ornekleri doner ve bosaltir.
    func topla() -> [Int16] {
        kilit.withLock {
            let hepsi = ornekler
            ornekler = []
            return hepsi
        }
    }

    /// Arabellegi 16 kHz mono Int16'ya cevirip ekler (ses is parcaciginda).
    func ekle(_ arabellek: AVAudioPCMBuffer) {
        guard let donusturucu, arabellek.frameLength > 0 else { return }
        let oran = hedef.sampleRate / arabellek.format.sampleRate
        let kapasite = AVAudioFrameCount(Double(arabellek.frameLength) * oran) + 64
        guard let cikti = AVAudioPCMBuffer(pcmFormat: hedef, frameCapacity: kapasite) else { return }
        let verildi = Kutu(false)
        // Donusturucu girdi blogunu ayni cagri icinde, bu is parcaciginda calistirir.
        nonisolated(unsafe) let girdi = arabellek
        var hata: NSError?
        let sonuc = donusturucu.convert(to: cikti, error: &hata) { _, durum in
            if verildi.deger {
                // Akis surecek: donusturucu filtre durumunu korusun.
                durum.pointee = .noDataNow
                return nil
            }
            verildi.deger = true
            durum.pointee = .haveData
            return girdi
        }
        guard sonuc != .error else { return }
        biriktir(cikti)
    }

    /// Donusturucunun filtresinde kalan son ~16 ms'yi de alir.
    private func bosalt() {
        guard let d = donusturucu,
              let cikti = AVAudioPCMBuffer(pcmFormat: hedef, frameCapacity: 2048) else { return }
        var hata: NSError?
        let sonuc = d.convert(to: cikti, error: &hata) { _, durum in
            durum.pointee = .endOfStream
            return nil
        }
        donusturucu = nil
        if sonuc != .error { biriktir(cikti) }
    }

    private func biriktir(_ cikti: AVAudioPCMBuffer) {
        guard let kanal = cikti.int16ChannelData, cikti.frameLength > 0 else { return }
        let yeni = UnsafeBufferPointer(start: kanal[0], count: Int(cikti.frameLength))
        kilit.withLock {
            let yer = Wav.enCokOrnek - ornekler.count
            if yer > 0 { ornekler.append(contentsOf: yeni.prefix(yer)) }
        }
    }

    private func kapat() {
        guard let m = motor else { return }
        m.inputNode.removeTap(onBus: 0)
        m.stop()
        motor = nil
    }

    private final class Kutu: @unchecked Sendable {
        var deger: Bool
        init(_ deger: Bool) { self.deger = deger }
    }
}
