// 用 macOS AVSpeech 把文字念成 WAV（可用 `say` 叫不到的神經網路語音）
// 注意：這個聲音只有用 `swift avspeak.swift …` 直譯執行時看得到，編譯成執行檔反而找不到。
//
// 單次：  swift avspeak.swift <聲音ID> <輸出.wav> [語速倍率]       文字從 stdin 讀
// 常駐：  swift avspeak.swift --serve <聲音ID> [語速倍率]
//         每行輸入一個 JSON：{"text": "...", "out": "/path/x.wav"}，完成印 "ok"，失敗印 "err 原因"
import AVFoundation
import Foundation

func findVoice(_ id: String) -> AVSpeechSynthesisVoice? {
    AVSpeechSynthesisVoice(identifier: id)
        ?? AVSpeechSynthesisVoice.speechVoices().first(where: { $0.identifier == id || $0.name == id })
}

let synth = AVSpeechSynthesizer()

/// 念一段文字寫成 WAV。回呼會送到主執行緒，所以要邊轉 RunLoop 邊等，不能用 semaphore 卡住。
func speak(_ text: String, voice: AVSpeechSynthesisVoice, rate: Float, to path: String) -> String? {
    let u = AVSpeechUtterance(string: text)
    u.voice = voice
    u.rate = min(AVSpeechUtteranceMaximumSpeechRate, AVSpeechUtteranceDefaultSpeechRate * rate)
    var file: AVAudioFile?
    var finished = false
    var failure: String?
    synth.write(u) { buf in
        guard let pcm = buf as? AVAudioPCMBuffer else { return }
        if pcm.frameLength == 0 { finished = true; return }
        do {
            if file == nil {
                file = try AVAudioFile(forWriting: URL(fileURLWithPath: path), settings: pcm.format.settings,
                                       commonFormat: pcm.format.commonFormat, interleaved: pcm.format.isInterleaved)
            }
            try file?.write(from: pcm)
        } catch { failure = "寫檔失敗：\(error)"; finished = true }
    }
    let deadline = Date().addingTimeInterval(60)
    while !finished && Date() < deadline { RunLoop.main.run(until: Date().addingTimeInterval(0.01)) }
    file = nil  // 關檔
    if !finished { return "逾時" }
    return failure
}

let args = CommandLine.arguments
func fail(_ msg: String, _ code: Int32) -> Never {
    FileHandle.standardError.write((msg + "\n").data(using: .utf8)!); exit(code)
}

if args.count >= 3 && args[1] == "--serve" {
    guard let voice = findVoice(args[2]) else { print("err 找不到聲音"); fflush(stdout); exit(3) }
    let rate = args.count >= 4 ? Float(args[3]) ?? 1.0 : 1.0
    print("ready"); fflush(stdout)
    while let line = readLine() {
        guard let data = line.data(using: .utf8),
              let req = try? JSONSerialization.jsonObject(with: data) as? [String: String],
              let text = req["text"], let out = req["out"] else { print("err 格式錯誤"); fflush(stdout); continue }
        if let err = speak(text, voice: voice, rate: rate, to: out) { print("err \(err)") } else { print("ok") }
        fflush(stdout)
    }
    exit(0)
}

guard args.count >= 3 else { fail("用法：avspeak 聲音ID 輸出.wav [語速倍率]", 2) }
guard let voice = findVoice(args[1]) else { fail("找不到聲音：\(args[1])", 3) }
let text = String(data: FileHandle.standardInput.readDataToEndOfFile(), encoding: .utf8) ?? ""
if let err = speak(text, voice: voice, rate: args.count >= 4 ? Float(args[3]) ?? 1.0 : 1.0, to: args[2]) { fail(err, 4) }
