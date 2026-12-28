// The program of LinguaMiner.app: the Mac twin of LinguaMiner-Setup.exe.
//
// The .app carries uv and the app's code. The first time it shows a window and
// downloads Python and the libraries, with the exact versions in uv.lock: that way
// it is small, and nobody hands out copies of what others publish (piper-tts and
// pyglossary are GPL). After that it opens the app without showing anything.
//
// Updates don't change the .app: app/update.py leaves the new code in the `update`
// folder and it is installed from here. It is prepared apart, in `code.new`, and only
// takes the place of `code` once it is complete and starts.
//
// Everything goes in ~/Library/Application Support/LinguaMinerProgram. The words and
// the cards are in another folder (LinguaMiner), which this never touches.
//
//   LinguaMiner --install                 installs without a window; 20 if it couldn't
//   LinguaMiner --open                    opens the version there is, without updating
//   LinguaMiner --snapshot x.png [error]  the window, to a file
//
// installer/mac/build.sh compiles it.
import AppKit

let repo = "https://github.com/thecopybookhare-cmd/lingua-miner"
let texts = [
    "en": [
        "setup": "Getting LinguaMiner ready",
        "update": "Updating LinguaMiner",
        "downloading": "Downloading what LinguaMiner needs. This takes a few minutes.",
        "checking": "Checking that everything works. Almost done.",
        "meanwhile": "You can keep using your computer meanwhile.",
        "failed": "The download didn't finish. Check your internet connection and try again: it continues where it left off.",
        "broken": "Everything was downloaded, but LinguaMiner doesn't start. Tell us and we'll look into it.",
        "retry": "Try again",
        "report": "Report a problem",
        "old": "Open the version I have",
        "quit": "Quit LinguaMiner",
    ],
    "es": [
        "setup": "Preparando LinguaMiner",
        "update": "Actualizando LinguaMiner",
        "downloading": "Descargando lo que LinguaMiner necesita. Tarda unos minutos.",
        "checking": "Comprobando que todo funciona. Ya casi está.",
        "meanwhile": "Mientras tanto puedes seguir usando el equipo.",
        "failed": "La descarga no terminó. Comprueba la conexión a internet e inténtalo de nuevo: sigue donde se quedó.",
        "broken": "Se descargó todo, pero LinguaMiner no arranca. Cuéntanoslo y lo miramos.",
        "retry": "Intentarlo de nuevo",
        "report": "Reportar un problema",
        "old": "Abrir la versión que tengo",
        "quit": "Salir de LinguaMiner",
    ],
    "ca": [
        "setup": "Preparant LinguaMiner",
        "update": "Actualitzant LinguaMiner",
        "downloading": "Baixant el que LinguaMiner necessita. Triga uns minuts.",
        "checking": "Comprovant que tot funciona. Ja gairebé està.",
        "meanwhile": "Mentrestant pots continuar fent servir l'equip.",
        "failed": "La baixada no s'ha acabat. Comprova la connexió a internet i torna-ho a provar: continua on s'ha quedat.",
        "broken": "S'ha baixat tot, però LinguaMiner no arrenca. Explica'ns-ho i ho mirem.",
        "retry": "Torna-ho a provar",
        "report": "Reporta un problema",
        "old": "Obre la versió que tinc",
        "quit": "Surt de LinguaMiner",
    ],
]
/// The first of the user's languages that we have.
let language = (UserDefaults.standard.stringArray(forKey: "AppleLanguages") ?? [])
    .compactMap { $0.split(separator: "-").first.map(String.init) }
    .first { texts[$0] != nil } ?? "en"
func t(_ key: String) -> String { texts[language]![key]! }

// ---------- carpetas ----------

let fm = FileManager.default
let bundle = Bundle.main
let uv = bundle.bundleURL.appendingPathComponent("Contents/MacOS/uv")
let home = ProcessInfo.processInfo.environment["HOME"] ?? NSHomeDirectory()
let program = URL(fileURLWithPath: home)
    .appendingPathComponent("Library/Application Support/LinguaMinerProgram")
// Always the same path: Chrome remembers where the extension is, code/extension
let code = program.appendingPathComponent("code")
let next = program.appendingPathComponent("code.new")
let old = program.appendingPathComponent("code.old")
let waiting = program.appendingPathComponent("update")
let cache = program.appendingPathComponent("uv-cache")
let logFile = program.appendingPathComponent("install.log")
let python = ".venv/bin/python"
/// Holds the version, and is only in a complete folder. app/update.py looks at it.
let mark = ".mac-app"

/// Python, the libraries and their cache, inside the program's folder: no PATH and
/// no other Python. The app inherits it, and with it its own use of uv.
let environment: [String: String] = {
    var env = ProcessInfo.processInfo.environment
    for name in ["PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "UV_PYTHON"] {
        env[name] = nil
    }
    env["UV_PYTHON_INSTALL_DIR"] = program.appendingPathComponent("python").path
    env["UV_PYTHON_PREFERENCE"] = "only-managed"
    env["UV_PYTHON_INSTALL_BIN"] = "0"
    env["UV_CACHE_DIR"] = cache.path
    env["UV_HTTP_TIMEOUT"] = "120"
    env["LINGUAMINER_APP"] = bundle.bundlePath
    return env
}()

// ---------- versiones ----------

struct Source { let version: String; let archive: URL }

func isNewer(_ a: String, than b: String) -> Bool {
    a.compare(b, options: .numeric) == .orderedDescending
}

func installedVersion() -> String? {
    guard fm.isExecutableFile(atPath: code.appendingPathComponent(python).path) else { return nil }
    return try? String(contentsOf: code.appendingPathComponent(mark), encoding: .utf8)
}

/// What has to be installed, if anything: the newest version between the one in the
/// .app and the one app/update.py downloaded. Never older than the installed one.
func pending() -> Source? {
    let own = Source(
        version: bundle.infoDictionary?["CFBundleShortVersionString"] as? String ?? "0",
        archive: bundle.bundleURL.appendingPathComponent("Contents/Resources/src.tar.gz"))
    let files = (try? fm.contentsOfDirectory(at: waiting, includingPropertiesForKeys: nil)) ?? []
    let downloaded = files.filter { $0.lastPathComponent.hasSuffix(".tar.gz") }
        .map { Source(version: String($0.lastPathComponent.dropLast(7)), archive: $0) }
    let best = downloaded.reduce(own) { isNewer($1.version, than: $0.version) ? $1 : $0 }
    guard let now = installedVersion() else { return best }
    return isNewer(best.version, than: now) ? best : nil
}

// ---------- instalar ----------

struct Failure: Error { let text: String; let detail: String }

func log(_ line: String) {
    guard let h = try? FileHandle(forWritingTo: logFile) else { return }
    h.seekToEndOfFile()
    h.write(Data((line + "\n").utf8))
    try? h.close()
}

var child: Process?

/// Runs something and reports each line. Returns the exit code and the last line.
func run(_ exe: URL, _ args: [String], input: Data? = nil, extra: [String: String] = [:],
         line: (String) -> Void) -> (Int32, String) {
    let p = Process(), out = Pipe(), inp = Pipe()
    p.executableURL = exe
    p.arguments = args
    p.currentDirectoryURL = next
    p.environment = environment.merging(extra) { $1 }
    p.standardOutput = out
    p.standardError = out
    p.standardInput = input == nil ? FileHandle.nullDevice : inp
    do { try p.run() } catch { return (127, error.localizedDescription) }
    child = p
    if let input {
        DispatchQueue.global().async {
            try? inp.fileHandleForWriting.write(contentsOf: input)
            try? inp.fileHandleForWriting.close()
        }
    }
    var last = "", rest = Data()
    func show(_ bytes: Data) {
        let s = String(decoding: bytes, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
        if !s.isEmpty { last = s; log(s); line(s) }
    }
    while case let d = out.fileHandleForReading.availableData, !d.isEmpty {
        rest.append(d)
        while let end = rest.firstIndex(of: 10) {
            show(rest[rest.startIndex..<end])
            rest.removeSubrange(rest.startIndex...end)
        }
    }
    show(rest)
    p.waitUntilExit()
    child = nil
    return (p.terminationStatus, last)
}

/// Puts the prepared version in its place. If it was cut halfway (a power cut), the
/// next run finishes it: the mark says that `code.new` is complete.
func swap() throws {
    guard fm.fileExists(atPath: next.appendingPathComponent(mark).path) else { return }
    try? fm.removeItem(at: old)
    if fm.fileExists(atPath: code.path) { try fm.moveItem(at: code, to: old) }
    try fm.moveItem(at: next, to: code)
    try? fm.removeItem(at: old)
}

func install(_ new: Source, status: (String) -> Void, line: (String) -> Void) throws {
    func step(_ exe: URL, _ args: [String], input: Data? = nil, extra: [String: String] = [:],
              failure: String = "failed") throws {
        let (exit, last) = run(exe, args, input: input, extra: extra, line: line)
        log("(\(exit)) \(exe.lastPathComponent) \(args.first ?? "")")
        if exit != 0 { throw Failure(text: t(failure), detail: last) }
    }
    status(t("downloading"))
    try fm.createDirectory(at: next, withIntermediateDirectories: true)
    try "LinguaMiner \(new.version), macOS \(ProcessInfo.processInfo.operatingSystemVersionString)\n"
        .write(to: logFile, atomically: true, encoding: .utf8)

    // It starts from the libraries already there, so only what changes is downloaded.
    // The copy takes no space: on APFS it shares the data with the original.
    let venv = next.appendingPathComponent(".venv")
    let current = code.appendingPathComponent(".venv")
    if !fm.fileExists(atPath: venv.path), fm.fileExists(atPath: current.path) {
        let half = next.appendingPathComponent("copia")
        try? fm.removeItem(at: half)
        try fm.copyItem(at: current, to: half)
        try fm.moveItem(at: half, to: venv)
    }
    for f in try fm.contentsOfDirectory(at: next, includingPropertiesForKeys: nil)
        where f.lastPathComponent != ".venv" { try fm.removeItem(at: f) }
    // Read into memory and sent through a pipe: `tar` passes the file's quarantine
    // mark on to everything it takes out, and macOS would block those programs.
    try step(URL(fileURLWithPath: "/usr/bin/tar"), ["xzf", "-"], input: Data(contentsOf: new.archive))
    if !fm.isExecutableFile(atPath: next.appendingPathComponent(python).path) {
        // --relocatable: this folder is renamed at the end
        try step(uv, ["venv", "--clear", "--relocatable", "--no-progress", ".venv"])
    }
    try step(uv, ["sync", "--frozen", "--inexact", "--no-dev", "--no-install-project", "--no-progress"])

    status(t("checking"))
    // Importing the app creates and migrates its database: here, a throwaway one
    let lent = fm.temporaryDirectory.appendingPathComponent("linguaminer-\(UUID().uuidString)")
    defer { try? fm.removeItem(at: lent) }
    try step(next.appendingPathComponent(python), ["-c", "from app.main import app"],
             extra: ["LINGUAMINER_DIR": lent.path], failure: "broken")

    try new.version.write(to: next.appendingPathComponent(mark), atomically: true, encoding: .utf8)
    try swap()
    try? fm.removeItem(at: waiting)
    try? fm.removeItem(at: cache)
    log("ok")
}

/// nil si fue bien.
func tryInstall(_ new: Source, status: (String) -> Void, line: (String) -> Void) -> Failure? {
    do { try install(new, status: status, line: line); return nil }
    catch let f as Failure { return f }
    catch { log("\(error)"); return Failure(text: t("failed"), detail: error.localizedDescription) }
}

// ---------- opening the app ----------

/// This same process becomes Python: the Dock keeps seeing it as LinguaMiner.
func openApp() -> Never {
    chdir(code.path)
    for name in ProcessInfo.processInfo.environment.keys where environment[name] == nil { unsetenv(name) }
    for (name, value) in environment { setenv(name, value, 1) }
    let exe = code.appendingPathComponent(python).path
    var argv: [UnsafeMutablePointer<CChar>?] = [exe, "-m", "app.desktop"].map { (s: String) in strdup(s) }
    argv.append(nil)
    execv(exe, &argv)
    fputs("\(exe): \(String(cString: strerror(errno)))\n", stderr)
    exit(70)
}

func reopen(_ args: [String] = []) -> Never {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: "/usr/bin/open")
    p.arguments = ["-n", bundle.bundlePath] + (args.isEmpty ? [] : ["--args"] + args)
    try? p.run()
    p.waitUntilExit()
    exit(0)
}

/// An issue already written, like the app's: nothing is sent until whoever reads it
/// presses submit. Without their home folder, which carries their name.
func reportURL() -> URL {
    let lines = ((try? String(contentsOf: logFile, encoding: .utf8)) ?? "")
        .replacingOccurrences(of: home, with: "~").split(separator: "\n")
    let tail = String((lines.prefix(1) + lines.dropFirst().suffix(25)).joined(separator: "\n").prefix(4000))
    var url = URLComponents(string: repo + "/issues/new")!
    url.queryItems = [URLQueryItem(name: "title", value: "Mac: the install didn't finish"),
                      URLQueryItem(name: "labels", value: "bug"),
                      URLQueryItem(name: "body", value: "```\n\(tail)\n```\n")]
    return url.url!
}

// ---------- the window ----------

final class Setup: NSObject, NSApplicationDelegate {
    let source: Source
    let window = NSWindow(contentRect: .zero, styleMask: [.titled, .closable, .miniaturizable],
                          backing: .buffered, defer: false)
    let status = NSTextField(wrappingLabelWithString: "")
    let detail = NSTextField(wrappingLabelWithString: "")
    let bar = NSProgressIndicator()
    let buttons = NSStackView()

    init(_ source: Source) { self.source = source }

    func build() {
        let icon = NSImageView(image: NSImage(contentsOf: bundle.bundleURL
            .appendingPathComponent("Contents/Resources/AppIcon.icns")) ?? NSImage())
        icon.setAccessibilityElement(false)
        let title = NSTextField(labelWithString: t(installedVersion() == nil ? "setup" : "update"))
        title.font = .systemFont(ofSize: 17, weight: .semibold)
        detail.font = .systemFont(ofSize: 11)
        detail.textColor = .secondaryLabelColor
        detail.maximumNumberOfLines = 4
        bar.isIndeterminate = true
        for (key, action) in [("report", #selector(report)), ("old", #selector(openOld)), ("retry", #selector(go))] {
            if key == "old" && installedVersion() == nil { continue }
            buttons.addArrangedSubview(NSButton(title: t(key), target: self, action: action))
        }
        (buttons.arrangedSubviews.last as? NSButton)?.keyEquivalent = "\r"
        let stack = NSStackView(views: [icon, title, status, bar, detail, buttons])
        stack.orientation = .vertical
        stack.spacing = 12
        stack.edgeInsets = NSEdgeInsets(top: 24, left: 0, bottom: 24, right: 0)
        NSLayoutConstraint.activate(
            [icon.widthAnchor.constraint(equalToConstant: 72), icon.heightAnchor.constraint(equalToConstant: 72),
             detail.heightAnchor.constraint(greaterThanOrEqualToConstant: 28),
             stack.widthAnchor.constraint(equalToConstant: 520)]
            + [status, bar, detail].map { $0.widthAnchor.constraint(equalToConstant: 440) })
        for label in [status, detail] { label.alignment = .center }
        window.title = "LinguaMiner"
        window.contentView = stack
        working()
        window.setContentSize(stack.fittingSize)    // without a size, it centred its left edge
        window.center()
    }

    func working() {
        status.stringValue = t("downloading")
        detail.stringValue = t("meanwhile")
        bar.isHidden = false
        bar.startAnimation(nil)
        buttons.isHidden = true
    }

    func failed(_ f: Failure) {
        status.stringValue = f.text
        detail.stringValue = f.detail
        detail.isSelectable = true
        bar.isHidden = true
        buttons.isHidden = false
    }

    @objc func go() {
        working()
        DispatchQueue.global(qos: .userInitiated).async { [self] in
            let awake = ProcessInfo.processInfo.beginActivity(options: .userInitiated, reason: "install")
            let f = tryInstall(source, status: { s in DispatchQueue.main.async { self.status.stringValue = s } },
                               line: { s in DispatchQueue.main.async { self.detail.stringValue = s } })
            ProcessInfo.processInfo.endActivity(awake)
            DispatchQueue.main.async {
                guard let f else { reopen() }
                self.failed(f)
                NSApp.requestUserAttention(.informationalRequest)
            }
        }
    }

    @objc func report() { NSWorkspace.shared.open(reportURL()) }
    @objc func openOld() { reopen(["--open"]) }

    func applicationDidFinishLaunching(_ n: Notification) {
        let menu = NSMenu(), item = NSMenuItem(), quit = NSMenu()
        quit.addItem(withTitle: t("quit"), action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        item.submenu = quit
        menu.addItem(item)
        NSApp.mainMenu = menu
        build()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        go()
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ a: NSApplication) -> Bool { true }
    // Closing the window stops the download; next time it goes on from there
    func applicationWillTerminate(_ n: Notification) { child?.terminate() }
}

// ---------- arranque ----------

let args = CommandLine.arguments.dropFirst()
if args.first == "--snapshot", args.count > 1 {
    _ = NSApplication.shared
    let s = Setup(pending() ?? Source(version: "0", archive: bundle.bundleURL))
    s.build()
    s.detail.stringValue = "Downloading spacy (6.1MiB)"
    if args.contains("error") { s.failed(Failure(text: t("failed"), detail: "error: Failed to fetch https://pypi.org/simple/spacy/")) }
    let view = s.window.contentView!
    view.layoutSubtreeIfNeeded()
    let image = view.bitmapImageRepForCachingDisplay(in: view.bounds)!
    view.cacheDisplay(in: view.bounds, to: image)
    try! image.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: args[args.startIndex + 1]))
    let w = s.window.frame, screen = NSScreen.main?.visibleFrame ?? w
    print(w.minX, w.width, screen.minX, screen.width)
    exit(0)
}

try? swap()
if args.first == "--open", installedVersion() != nil {
    try? fm.removeItem(at: waiting)
    openApp()
}
guard let source = pending() else { args.first == "--install" ? exit(0) : openApp() }
if args.first == "--install" {
    let f = tryInstall(source, status: { print("== \($0)") }, line: { print("   \($0)") })
    if let f { print("\(f.text)\n\(f.detail)") }
    exit(f == nil ? 0 : 20)
}
let app = NSApplication.shared
let setup = Setup(source)
app.delegate = setup
app.setActivationPolicy(.regular)
app.run()
