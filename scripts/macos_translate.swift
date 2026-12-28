// The macOS translator from the command line: only with languages already
// downloaded, on the Mac itself and without asking for anything on screen.
//
//   macos-translate status fr es   ->  installed | supported | unsupported
//   macos-translate fr es          <-  ["Bonjour."]   ->  ["Hola."]
//
// scripts/build_macos_translate.sh compiles it.
import Foundation
import Translation

func fail(_ why: String) -> Never {
    FileHandle.standardError.write(Data((why + "\n").utf8))
    exit(1)
}

@main struct MacTranslate {
    static func main() async {
        let args = Array(CommandLine.arguments.dropFirst())
        if args.count == 3, args[0] == "status" {
            let s = await LanguageAvailability().status(
                from: Locale.Language(identifier: args[1]),
                to: Locale.Language(identifier: args[2]))
            switch s {
            case .installed: print("installed")
            case .supported: print("supported")
            default: print("unsupported")
            }
            return
        }
        guard args.count == 2 else { fail("uso: macos-translate [status] <de> <a>") }
        let session = TranslationSession(
            installedSource: Locale.Language(identifier: args[0]),
            target: Locale.Language(identifier: args[1]))
        do {
            let texts = try JSONDecoder().decode(
                [String].self, from: FileHandle.standardInput.readDataToEndOfFile())
            var out: [String] = []
            for t in texts { out.append(try await session.translate(t).targetText) }
            FileHandle.standardOutput.write(try JSONEncoder().encode(out))
        } catch { fail("\(error)") }
    }
}
