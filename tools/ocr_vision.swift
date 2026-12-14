import AppKit
import Foundation
import Vision

// Read the score bar on one or more frames.
// Prints a JSON array. Each item is the words found in the bottom fifth of
// the frame, with x and y from 0 to 1 inside that band. y grows upward.
// With --full the frames are already cropped to the bar and the whole image is read.
// Usage: ocr_vision [--full] frame.jpg [frame.jpg ...]

struct Word: Codable {
    let text: String
    let x: Double
    let y: Double
    let conf: Double
}

struct Frame: Codable {
    let file: String
    let width: Int
    let height: Int
    let lines: [Word]
}

var paths = Array(CommandLine.arguments.dropFirst())
let full = paths.first == "--full"
if full { paths.removeFirst() }
let roi = full ? CGRect(x: 0, y: 0, width: 1, height: 1) : CGRect(x: 0, y: 0, width: 1, height: 0.20)
var frames: [Frame] = []

for path in paths {
    guard let image = NSImage(contentsOfFile: path),
          let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
        fputs("cannot read \(path)\n", stderr)
        continue
    }
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false
    request.regionOfInterest = roi
    do {
        try VNImageRequestHandler(cgImage: cg, options: [:]).perform([request])
    } catch {
        fputs("read failed \(path): \(error)\n", stderr)
        continue
    }
    let words = (request.results ?? []).map { obs -> Word in
        let candidate = obs.topCandidates(1).first
        return Word(
            text: candidate?.string ?? "",
            x: obs.boundingBox.minX,
            y: obs.boundingBox.midY,
            conf: Double(candidate?.confidence ?? 0)
        )
    }
    frames.append(Frame(file: path, width: cg.width, height: cg.height, lines: words))
}

let data = try JSONEncoder().encode(frames)
FileHandle.standardOutput.write(data)
FileHandle.standardOutput.write(Data("\n".utf8))
