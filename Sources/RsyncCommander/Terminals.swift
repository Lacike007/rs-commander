#if canImport(AppKit)
import AppKit

/// Terminál, v ktorom sa otvára AI agent a „Otvoriť Terminál v tomto priečinku“ (Nastavenia → AI).
/// Rovnaký kľúč nastavenia (`terminalApp`) ako v okne pre Linux a Windows.
enum TerminalApp: String, CaseIterable {
    case terminal, iterm, ghostty, wezterm, kitty, alacritty

    var title: String {
        switch self {
        case .terminal: return L("Terminál (macOS)")
        case .iterm: return "iTerm"
        case .ghostty: return "Ghostty"
        case .wezterm: return "WezTerm"
        case .kitty: return "kitty"
        case .alacritty: return "Alacritty"
        }
    }

    private var bundleID: String {
        switch self {
        case .terminal: return "com.apple.Terminal"
        case .iterm: return "com.googlecode.iterm2"
        case .ghostty: return "com.mitchellh.ghostty"
        case .wezterm: return "com.github.wez.wezterm"
        case .kitty: return "net.kovidgoyal.kitty"
        case .alacritty: return "org.alacritty"
        }
    }

    var appURL: URL? {
        if self == .terminal { return URL(fileURLWithPath: "/System/Applications/Utilities/Terminal.app") }
        return NSWorkspace.shared.urlForApplication(withBundleIdentifier: bundleID)
    }

    static var installed: [TerminalApp] { allCases.filter { $0.appURL != nil } }

    /// Zvolený terminál; keď už nie je nainštalovaný, Terminál macOS.
    static var chosen: TerminalApp {
        get {
            let stored = TerminalApp(rawValue: UserDefaults.standard.string(forKey: "terminalApp") ?? "") ?? .terminal
            return stored.appURL != nil ? stored : .terminal
        }
        set { UserDefaults.standard.set(newValue.rawValue, forKey: "terminalApp") }
    }

    /// Argumenty pre `open -na <appka> --args …`: nové okno v priečinku `folder`, voliteľne so skriptom.
    func arguments(folder: String, script: String?) -> [String] {
        let run = script.map { ["/bin/zsh", $0] } ?? []
        switch self {
        case .terminal, .iterm: return []
        case .ghostty: return ["--working-directory=\(folder)"] + (run.isEmpty ? [] : ["-e"] + run)
        case .wezterm: return ["start", "--cwd", folder] + (run.isEmpty ? [] : ["--"] + run)
        case .kitty: return ["--directory", folder] + run
        case .alacritty: return ["--working-directory", folder] + (run.isEmpty ? [] : ["-e"] + run)
        }
    }

    /// Otvorí nové okno terminálu v priečinku; so skriptom (spustiteľný súbor .command) ho v ňom spustí.
    func open(folder: String, script: URL?) throws {
        guard let app = appURL else { throw CocoaError(.fileNoSuchFile) }
        switch self {
        case .terminal, .iterm:
            // Oba otvoria priečinok v novom okne a skript .command spustia.
            let target = script ?? URL(fileURLWithPath: folder, isDirectory: true)
            NSWorkspace.shared.open([target], withApplicationAt: app, configuration: NSWorkspace.OpenConfiguration())
        default:
            let process = Process()
            process.executableURL = URL(fileURLWithPath: "/usr/bin/open")
            process.arguments = ["-na", app.path, "--args"] + arguments(folder: folder, script: script?.path)
            try process.run()
        }
    }
}
#endif
