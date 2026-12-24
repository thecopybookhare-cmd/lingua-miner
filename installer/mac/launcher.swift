// El programa de LinguaMiner.app: el gemelo de LinguaMiner-Setup.exe en el Mac.
//
// La .app lleva dentro uv y el código de la app. La primera vez enseña una
// ventana y baja Python y las librerías, con las versiones exactas de uv.lock:
// así pesa poco, y no hay que repartir copias de lo que publican otros
// (piper-tts y pyglossary son GPL). Después abre la app sin enseñar nada.
//
// Las actualizaciones no cambian la .app: app/update.py deja el código nuevo en
// la carpeta `update` y aquí se instala. Se prepara aparte, en `code.new`, y solo
// ocupa el sitio de `code` cuando está entero y arranca.
//
// Todo va en ~/Library/Application Support/LinguaMinerProgram. Las palabras y las
// tarjetas están en otra carpeta (LinguaMiner), que esto no toca nunca.
//
//   LinguaMiner --install                 instala sin ventana; 20 si no pudo
//   LinguaMiner --open                    abre la versión que haya, sin actualizar
//   LinguaMiner --snapshot x.png [error]  la ventana, a un archivo
//
// Lo compila installer/mac/build.sh.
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
/// El primer idioma del usuario que tengamos.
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
// Siempre la misma ruta: Chrome recuerda dónde está la extensión, code/extension
let code = program.appendingPathComponent("code")
let next = program.appendingPathComponent("code.new")
let old = program.appendingPathComponent("code.old")
let waiting = program.appendingPathComponent("update")
let cache = program.appendingPathComponent("uv-cache")
let logFile = program.appendingPathComponent("install.log")
let python = ".venv/bin/python"
/// Lleva la versión, y solo está en una carpeta completa. app/update.py la mira.
let mark = ".mac-app"

/// Python, las librerías y su caché, dentro de la carpeta del programa: ni PATH,
/// ni otro Python. La app lo hereda, y con ello su propio uso de uv.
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

/// Lo que hay que instalar, si lo hay: la versión más nueva entre la que trae la
/// .app y la que bajó app/update.py. Nunca una más vieja que la instalada.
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

/// Ejecuta algo y avisa de cada línea. Devuelve el código de salida y la última.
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

/// Pone la versión preparada en su sitio. Si se cortó a medias (un apagón), lo
/// termina la próxima vez: la marca dice que `code.new` está completa.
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

    // Se parte de las librerías que ya hay, así solo se baja lo que cambia. La
    // copia no ocupa: en APFS comparte los datos con la original.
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
    // Leído a memoria y por una tubería: `tar` pasa la marca de cuarentena del
    // archivo a todo lo que saca de él, y macOS bloquearía esos programas.
    try step(URL(fileURLWithPath: "/usr/bin/tar"), ["xzf", "-"], input: Data(contentsOf: new.archive))
    if !fm.isExecutableFile(atPath: next.appendingPathComponent(python).path) {
        // --relocatable: esta carpeta cambia de nombre al terminar
        try step(uv, ["venv", "--clear", "--relocatable", "--no-progress", ".venv"])
    }
    try step(uv, ["sync", "--frozen", "--inexact", "--no-dev", "--no-install-project", "--no-progress"])

    status(t("checking"))
    // Importar la app crea y migra su base de datos: aquí, con una de usar y tirar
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

// ---------- abrir la app ----------

/// Este mismo proceso pasa a ser Python: el Dock lo sigue viendo como LinguaMiner.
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

/// Un issue ya redactado, como el de la app: no se envía nada hasta que quien lo
/// lee pulsa enviar. Sin su carpeta personal, que lleva su nombre.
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

// ---------- la ventana ----------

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
        window.setContentSize(stack.fittingSize)    // sin tamaño, centraba su borde izquierdo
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
    // Cerrar la ventana para la descarga; la próxima vez sigue donde se quedó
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
