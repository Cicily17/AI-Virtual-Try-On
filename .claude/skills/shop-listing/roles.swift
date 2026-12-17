// 认一件商品的主图各是什么：用 Mac 自带的人体识别分出模特图和平铺图，再备好 AI 试穿的参考图。
//   swift roles.swift <品类> <试穿图存到哪.jpg> <图1> <图2> …
// 有平铺图就原样用第一张平铺图；全是模特图时，从第一张能看到脸的图里裁掉头，只留衣服。
// 输出一行 JSON：roles（每张图 model 真假）、try（cut 裁的 / 平铺图的文件名 / 空）。
import Foundation
import Vision
import ImageIO
import UniformTypeIdentifiers

let args = Array(CommandLine.arguments.dropFirst())
guard args.count >= 3 else { print("{\"error\":\"用法：swift roles.swift <品类> <试穿图.jpg> <图…>\"}"); exit(1) }
let kind = args[0], out = URL(fileURLWithPath: args[1])
var roles: [[String: Any]] = [], flat = "", cut = false
for path in args.dropFirst(2) {
  let url = URL(fileURLWithPath: path), name = url.lastPathComponent
  guard let source = CGImageSourceCreateWithURL(url as CFURL, nil), let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { continue }
  let faces = VNDetectFaceRectanglesRequest(), people = VNDetectHumanRectanglesRequest(), pose = VNDetectHumanBodyPoseRequest()
  people.upperBodyOnly = false
  try? VNImageRequestHandler(cgImage: image).perform([faces, people, pose])
  let face = faces.results?.max { $0.boundingBox.height < $1.boundingBox.height }?.boundingBox
  let body = people.results?.max { $0.boundingBox.height < $1.boundingBox.height }?.boundingBox
  let model = face != nil || body != nil
  roles.append(["file": name, "model": model, "w": image.width, "h": image.height])
  if !model && flat.isEmpty { flat = name }
  guard !cut, let face = face, let body = body else { continue }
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
  // 四边留一点和原图同底色的边，衣服不贴着图的边缘。
  let pad = Int(box.width * 0.06)
  guard box.height > 200, let part = image.cropping(to: box), let corner = image.cropping(to: CGRect(x: box.minX, y: box.minY, width: 1, height: 1)),
    let canvas = CGContext(data: nil, width: part.width + pad * 2, height: part.height + pad * 2, bitsPerComponent: 8, bytesPerRow: 0,
      space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue),
    let file = CGImageDestinationCreateWithURL(out as CFURL, UTType.jpeg.identifier as CFString, 1, nil) else { continue }
  canvas.interpolationQuality = .none
  canvas.draw(corner, in: CGRect(x: 0, y: 0, width: canvas.width, height: canvas.height))
  canvas.draw(part, in: CGRect(x: pad, y: pad, width: part.width, height: part.height))
  guard let framed = canvas.makeImage() else { continue }
  CGImageDestinationAddImage(file, framed, [kCGImageDestinationLossyCompressionQuality: 0.93] as CFDictionary)
  cut = CGImageDestinationFinalize(file)
}
let result: [String: Any] = ["roles": roles, "try": !flat.isEmpty ? flat : cut ? "cut" : ""]
print(String(data: try! JSONSerialization.data(withJSONObject: result, options: [.sortedKeys]), encoding: .utf8)!)
