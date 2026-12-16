// test_dls.swift —— 验证 macOS 自带的 GM 音色库能否被 AVAudioUnitSampler 加载并离线渲染。
import AVFoundation
import Foundation

let dls = URL(fileURLWithPath: "/System/Library/Components/CoreAudio.component/Contents/Resources/gs_instruments.dls")
guard FileManager.default.fileExists(atPath: dls.path) else {
    print("DLS 不存在"); exit(1)
}

let sr = 44100.0
let fmt = AVAudioFormat(standardFormatWithSampleRate: sr, channels: 2)!
let engine = AVAudioEngine()
let sampler = AVAudioUnitSampler()
engine.attach(sampler)
engine.connect(sampler, to: engine.mainMixerNode, format: fmt)

do {
    try sampler.loadSoundBankInstrument(at: dls, program: 0, bankMSB: 0x79, bankLSB: 0)
    print("加载成功：program 0（Acoustic Grand Piano）")
} catch {
    print("加载失败：\(error)")
    // 试一下别的 bank
    do {
        try sampler.loadSoundBankInstrument(at: dls, program: 0, bankMSB: 0, bankLSB: 0)
        print("用 bankMSB=0 加载成功")
    } catch {
        print("bankMSB=0 也失败：\(error)"); exit(1)
    }
}

try engine.enableManualRenderingMode(.offline, format: fmt, maximumFrameCount: 4096)
try engine.start()

sampler.startNote(69, withVelocity: 100, onChannel: 0)
var peak: Float = 0
let buf = AVAudioPCMBuffer(pcmFormat: engine.manualRenderingFormat,
                           frameCapacity: engine.manualRenderingMaximumFrameCount)!
var frames = 0
while frames < Int(sr * 1.5) {
    let n = min(buf.frameCapacity, AVAudioFrameCount(Int(sr * 1.5) - frames))
    let st = try engine.renderOffline(n, to: buf)
    if st == .success {
        if let d = buf.floatChannelData {
            for ch in 0..<Int(buf.format.channelCount) {
                for i in 0..<Int(buf.frameLength) {
                    peak = max(peak, abs(d[ch][i]))
                }
            }
        }
        frames += Int(buf.frameLength)
    } else { break }
}
engine.stop()
print(String(format: "渲染 %.0f 帧，峰值 %.4f", Double(frames), peak))
print(peak > 0.001 ? "✓ 有真实乐器声音" : "✗ 全是静音")
