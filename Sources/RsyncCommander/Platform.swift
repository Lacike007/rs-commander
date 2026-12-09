import Foundation

/// Rozdiely medzi systémami, ktoré jadro potrebuje: kde sú nástroje (rsync, ssh, sh, tar),
/// ako vyzerajú lokálne cesty a čo na Windowse nahrádza unixové funkcie.
/// Čisté funkcie (cesty, masky) sú tu bez podmienok, aby ich testy overili na každom systéme.
enum Platform {
    #if os(Windows)
    static let isWindows = true
    #else
    static let isWindows = false
    #endif

    /// Číslo tohto procesu (getpid na Windowse nie je).
    static var pid: Int32 { ProcessInfo.processInfo.processIdentifier }

    // MARK: - Cesty Windowsu

    /// „C:\…“, „C:/…“ alebo „\\server\share“ / „//server/share“ – lokálna cesta Windowsu.
    static func looksLikeWindowsLocal(_ path: String) -> Bool {
        let chars = Array(path.unicodeScalars.prefix(3))
        if chars.count >= 2, chars[0].isASCII, CharacterSet.letters.contains(chars[0]), chars[1] == ":" {
            return chars.count == 2 || chars[2] == "\\" || chars[2] == "/"
        }
        return path.hasPrefix("\\\\") || (isWindows && path.hasPrefix("//"))
    }

    /// Na Windowse sa lokálne cesty nesmú pokladať za server (dvojbodka za písmenom disku).
    static func isLocalDrivePath(_ path: String) -> Bool {
        isWindows && looksLikeWindowsLocal(path)
    }

    /// Absolútna lokálna cesta: `/…` na Unixe, na Windowse aj `C:\…` a `\\server\share`.
    static func isAbsoluteLocal(_ path: String) -> Bool {
        path.hasPrefix("/") || isLocalDrivePath(path)
    }

    /// Cesta s lomkami `/` (na Windowse z `C:\a\b` spraví `C:/a/b`), aby sa dala deliť po častiach.
    static func slashed(_ path: String) -> String {
        isWindows ? path.replacingOccurrences(of: "\\", with: "/") : path
    }

    /// Lokálna cesta Windowsu v tvare, ktorému rozumejú rsync a ssh z MSYS2:
    /// `C:\Users\a b` → `/c/Users/a b`, `\\server\share\x` → `//server/share/x`. Iné cesty ostanú.
    static func msysPath(_ path: String) -> String {
        guard looksLikeWindowsLocal(path) else { return path }
        let slashed = path.replacingOccurrences(of: "\\", with: "/")
        if slashed.hasPrefix("//") { return slashed }
        let drive = slashed.prefix(1).lowercased()
        let rest = slashed.dropFirst(2)
        return "/" + drive + (rest.isEmpty ? "/" : String(rest))
    }

    /// Cesta pre rsync: na Windowse prevedená do tvaru MSYS2, inde bez zmeny.
    static func toolPath(_ path: String) -> String {
        isWindows ? msysPath(path) : path
    }

    // MARK: - Nástroje

    /// Priečinok s pribalenými nástrojmi MSYS2 (rsync, ssh, sh, find) na Windowse:
    /// premenná RSC_TOOLS_DIR, inak `tools\usr\bin` vedľa programu.
    static var bundledToolsDir: String? {
        #if os(Windows)
        if let custom = ProcessInfo.processInfo.environment["RSC_TOOLS_DIR"], !custom.isEmpty { return custom }
        let exe = URL(fileURLWithPath: CommandLine.arguments[0]).deletingLastPathComponent()
        return exe.appendingPathComponent("tools").appendingPathComponent("usr").appendingPathComponent("bin").path
        #else
        return nil
        #endif
    }

    /// Cesta k nástroju: na Windowse `<name>.exe` z pribalených nástrojov, inde `unix`.
    static func tool(_ name: String, unix: String) -> String {
        #if os(Windows)
        if name == "tar" {
            // Archívy číta pribalený bsdtar z MSYS2: názvy berie aj vypisuje v UTF-8. tar.exe z Windowsu
            // (tiež bsdtar) pracuje v kódovej stránke systému a na názve mimo nej zlyhá celý výpis –
            // ostáva len ako záloha, keby pribalený chýbal.
            if let dir = bundledToolsDir, FileManager.default.fileExists(atPath: dir + "\\bsdtar.exe") {
                return dir + "\\bsdtar.exe"
            }
            let system = (ProcessInfo.processInfo.environment["SystemRoot"] ?? "C:\\Windows") + "\\System32\\tar.exe"
            if FileManager.default.fileExists(atPath: system) { return system }
        }
        if let dir = bundledToolsDir { return dir + "\\" + name + ".exe" }
        return name + ".exe"
        #else
        return unix
        #endif
    }

    static var sh: String { tool("sh", unix: "/bin/sh") }
    static var ssh: String { tool("ssh", unix: "/usr/bin/ssh") }
    static var tar: String { tool("tar", unix: "/usr/bin/tar") }

    /// Je `tar` GNU tar (bežne na Linuxe)? Ten má iné prepínače a predvolené správanie než bsdtar.
    static let isGNUTar: Bool = {
        #if os(Linux)
        let p = Process()
        p.executableURL = URL(fileURLWithPath: tar)
        p.arguments = ["--version"]
        let out = Pipe()
        p.standardOutput = out
        p.standardError = FileHandle.nullDevice
        guard (try? p.run()) != nil else { return false }
        let data = out.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        return String(decoding: data, as: UTF8.self).contains("GNU tar")
        #else
        return false
        #endif
    }()

    /// Je `tool` jeden z pribalených programov MSYS2? Tie chcú cesty v tvare `/c/…`.
    static func isBundled(_ tool: String) -> Bool {
        guard let dir = bundledToolsDir else { return false }
        return slashed(tool).lowercased().hasPrefix(slashed(dir).lowercased() + "/")
    }

    /// Prepínače navyše, keď `tar` rozbaľuje. Pribalený bsdtar beží nad MSYS2, kde spätná lomka v názve
    /// delí cestu rovnako ako `/` – položka `..\..\x` by tak unikla z cieľa, hoci kontrola „..“ v tare
    /// ju nevidí. Spätné lomky v názvoch (aj v cieľoch odkazov) sa preto pri rozbalení menia na `_`;
    /// súbor s takým názvom na Windowse aj tak existovať nemôže.
    static func tarExtractGuard(for tar: String) -> [String] {
        isBundled(tar) ? ["-s", #",\\,_,g"#] : []
    }

    /// Lokálna cesta v tvare, akému rozumie `tool`: pre pribalené programy MSYS2 `/c/…`, inak bez zmeny.
    static func path(_ path: String, for tool: String) -> String {
        isBundled(tool) ? msysPath(path) : path
    }

    // MARK: - Masky

    /// Porovnanie s maskou ako fnmatch bez prepínačov: `*`, `?` a `[abc]` / `[a-z]` / `[!a]`.
    static func glob(_ pattern: String, _ name: String) -> Bool {
        let p = Array(pattern), n = Array(name)
        func match(_ i: Int, _ j: Int) -> Bool {
            var i = i, j = j
            while i < p.count {
                switch p[i] {
                case "*":
                    while i < p.count, p[i] == "*" { i += 1 }
                    if i == p.count { return true }
                    var k = j
                    while k <= n.count {
                        if match(i, k) { return true }
                        k += 1
                    }
                    return false
                case "?":
                    guard j < n.count else { return false }
                case "[":
                    guard j < n.count, let close = p[(i + 1)...].dropFirst().firstIndex(of: "]") else {
                        guard j < n.count, p[i] == n[j] else { return false }
                        break
                    }
                    var set = Array(p[(i + 1)..<close])
                    let negate = set.first == "!" || set.first == "^"
                    if negate { set.removeFirst() }
                    var found = false
                    var k = 0
                    while k < set.count {
                        if k + 2 < set.count, set[k + 1] == "-" {
                            if set[k] <= n[j] && n[j] <= set[k + 2] { found = true }
                            k += 3
                        } else {
                            if set[k] == n[j] { found = true }
                            k += 1
                        }
                    }
                    guard found != negate else { return false }
                    i = close
                default:
                    guard j < n.count, p[i] == n[j] else { return false }
                }
                i += 1
                j += 1
            }
            return j == n.count
        }
        return match(0, 0)
    }
}
