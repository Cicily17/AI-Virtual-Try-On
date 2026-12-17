// 认一件商品的主图各是什么：用 Mac 自带的人体识别分出模特图和平铺图，再备好 AI 试穿的参考图。
//   swift roles.swift <品类> <裁好的图存到哪个目录> <图1> <图2> …
// 每张能看到脸的模特图都裁掉头、只留衣服，存成 t<原图编号>.jpg；平铺图原样能用，不裁。
// 输出一行 JSON：每张图 model 真假、cut 裁出来的文件名（没裁出来是空）、sig 缩小后的颜色（比两张图像不像用）。
import Foundation
import Vision
import ImageIO
import UniformTypeIdentifiers

let args = Array(CommandLine.arguments.dropFirst())
guard args.count >= 3 else { print("{\"error\":\"用法：swift roles.swift <品类> <目录> <图…>\"}"); exit(1) }
let kind = args[0], folder = URL(fileURLWithPath: args[1])
var roles: [[String: Any]] = []
// 缩成 12×12 的小图，只留颜色，用来认「这两张其实是同一张」。
func sign(_ image: CGImage) -> [Int] {
  let n = 12
  var px = [UInt8](repeating: 255, count: n * n * 4)
  guard let c = CGContext(data: &px, width: n, height: n, bitsPerComponent: 8, bytesPerRow: n * 4,
    space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return [] }
  c.interpolationQuality = .high
  c.draw(image, in: CGRect(x: 0, y: 0, width: n, height: n))
  return px.enumerated().filter { $0.offset % 4 != 3 }.map { Int($0.element) }
}
for path in args.dropFirst(2) {
  let url = URL(fileURLWithPath: path), name = url.lastPathComponent
  guard let source = CGImageSourceCreateWithURL(url as CFURL, nil), let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { continue }
  let faces = VNDetectFaceRectanglesRequest(), people = VNDetectHumanRectanglesRequest(), pose = VNDetectHumanBodyPoseRequest()
  people.upperBodyOnly = false
  try? VNImageRequestHandler(cgImage: image).perform([faces, people, pose])
  let face = faces.results?.max { $0.boundingBox.height < $1.boundingBox.height }?.boundingBox
  let body = people.results?.max { $0.boundingBox.height < $1.boundingBox.height }?.boundingBox
  // 平铺的毛衣常被认成人形：没看到脸时，要认得出耳朵或鼻子（背面、侧面的模特）才算有人。
  let joints = pose.results?.first
  let head = [VNHumanBodyPoseObservation.JointName.nose, .leftEar, .rightEar].contains { ((try? joints?.recognizedPoint($0))?.confidence ?? 0) > 0.3 }
  let model = face != nil || (body != nil && head)
  roles.append(["file": name, "model": model, "cut": "", "sig": sign(image)])
  let out = folder.appendingPathComponent("t" + name.filter { $0.isNumber } + ".jpg")
  guard let face = face, let body = body else { continue }
  // 识别给的坐标原点在左下角，换成从上往下算。
  let chin = 1 - face.minY, left = max(0, body.minX - 0.03), right = min(1, body.maxX + 0.03)
  var neck = chin + face.height * 0.45
  if let point = try? pose.results?.first?.recognizedPoint(.neck), point.confidence > 0.2 { neck = max(chin, 1 - point.location.y) }
  // 从下巴底下裁：大衣的翻领立起来常常高过脖子根，裁低了领型就缺一块。
  let top = chin
  // 外套要留全长；毛衫、围巾到胯下就够，别把裤子裙子带进去太多。
  let bottom = kind == "羊绒外套" ? 1 - body.minY : min(1 - body.minY, neck + face.height * 6)
  let w = CGFloat(image.width), h = CGFloat(image.height)
  let box = CGRect(x: left * w, y: top * h, width: (right - left) * w, height: (bottom - top) * h).integral
  // 影棚纯色底：四边留一点同底色的边，衣服不贴着图的边缘。外景底色不匀，加边反而像画框，不加。
  // 左右两条边从上到下都是一个颜色，才算纯色底。
  let sig = sign(image)
  let edge = (0..<9).flatMap { row in [row * 12, row * 12 + 11].map { Array(sig[($0 * 3)..<($0 * 3 + 3)]) } }
  let plain = (0..<3).allSatisfy { i in edge.map { $0[i] }.max()! - edge.map { $0[i] }.min()! < 40 }
  let pad = plain ? Int(box.width * 0.06) : 0
  guard box.height > 200, let part = image.cropping(to: box), let corner = image.cropping(to: CGRect(x: box.minX, y: box.minY, width: 1, height: 1)),
    let canvas = CGContext(data: nil, width: part.width + pad * 2, height: part.height + pad * 2, bitsPerComponent: 8, bytesPerRow: 0,
      space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue),
    let file = CGImageDestinationCreateWithURL(out as CFURL, UTType.jpeg.identifier as CFString, 1, nil) else { continue }
  canvas.interpolationQuality = .none
  canvas.draw(corner, in: CGRect(x: 0, y: 0, width: canvas.width, height: canvas.height))
  canvas.draw(part, in: CGRect(x: pad, y: pad, width: part.width, height: part.height))
  guard let framed = canvas.makeImage() else { continue }
  CGImageDestinationAddImage(file, framed, [kCGImageDestinationLossyCompressionQuality: 0.93] as CFDictionary)
  if CGImageDestinationFinalize(file) { roles[roles.count - 1]["cut"] = out.lastPathComponent }
}
print(String(data: try! JSONSerialization.data(withJSONObject: roles, options: [.sortedKeys]), encoding: .utf8)!)
