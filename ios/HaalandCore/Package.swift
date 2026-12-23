// swift-tools-version: 6.1
import PackageDescription

let package = Package(
    name: "HaalandCore",
    // Paket (saf mantik + istemci) daha eski surumlerde de derlenir;
    // `swift test` icin Xcode projesi gerekmez. Uygulamanin kendisi
    // (Haaland.xcodeproj) iOS 26 / macOS 26 ister.
    platforms: [.macOS(.v15), .iOS(.v18)],
    products: [
        .library(name: "HaalandCore", targets: ["HaalandCore"])
    ],
    targets: [
        .target(name: "HaalandCore"),
        .testTarget(name: "HaalandCoreTests", dependencies: ["HaalandCore"])
    ]
)
