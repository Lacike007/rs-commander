import Foundation

/// „Čo zaberá miesto“: veľkosť každej položky priečinka cez `du` (aj na serveri cez SSH), najväčšie navrchu.
/// To isté robí okno pre Linux a Windows (SpaceDialog v linux/rsync_commander.py).
enum SpaceUsage {
    struct Item: Equatable {
        let name: String
        /// Zabrané miesto v bajtoch (bloky na disku, ako ukazuje du).
        let size: Int64
        var isDirectory: Bool
    }

    static let separator = "@@rsc-dirs@@"

    /// Príkaz pre shell (lokálny aj na serveri, macOS aj Linux): du každej položky priečinka a zoznam podpriečinkov.
    /// -x: nejde do iných diskov pripojených vnútri; chyby (bez práv, nezhodný vzor) sa zahodia.
    static func command(_ folder: String) -> String {
        let quoted = SSH.quote(folder.isEmpty ? "." : folder)
        return "cd -- \(quoted) || exit 1; du -sk -x -- * .[!.]* ..?* 2>/dev/null; echo \(separator); "
            + "find . -mindepth 1 -maxdepth 1 -type d 2>/dev/null"
    }

    /// Položky z výstupu príkazu `command`: (celkom, položky od najväčšej).
    static func parse(_ output: String) -> (total: Int64, items: [Item]) {
        let parts = output.components(separatedBy: separator)
        let directories = Set((parts.count > 1 ? parts[1] : "").split(separator: "\n").map { name(String($0)) })
        var items: [Item] = []
        for line in parts[0].split(separator: "\n", omittingEmptySubsequences: true) {
            guard let tab = line.firstIndex(of: "\t"), let kilobytes = Int64(line[..<tab].trimmingCharacters(in: .whitespaces)) else { continue }
            let itemName = name(String(line[line.index(after: tab)...]))
            items.append(Item(name: itemName, size: kilobytes * 1024, isDirectory: directories.contains(itemName)))
        }
        let total = items.reduce(Int64(0)) { $0 + $1.size }
        return (total, items.sorted { $0.size != $1.size ? $0.size > $1.size : $0.name < $1.name })
    }

    private static func trimmed(_ path: String) -> String {
        var path = path
        while path.count > 1 && path.hasSuffix("/") { path.removeLast() }
        return path
    }

    private static func name(_ path: String) -> String { (trimmed(path) as NSString).lastPathComponent }
}

#if canImport(AppKit)
import AppKit

/// Okno „Čo zaberá miesto“ nad priečinkom panela: dvojklik na priečinok ide dovnútra, Hore späť.
final class SpaceUsageController: NSObject, NSTableViewDataSource, NSTableViewDelegate {
    private let panel: NSWindow
    private let table = NSTableView()
    private let place = NSTextField(labelWithString: "")
    private let status = NSTextField(labelWithString: "")
    private let spinner = NSProgressIndicator()
    private let upButton = NSButton()
    private let showButton = NSButton()
    private let trashButton = NSButton()
    private weak var parent: NSWindow?
    private var folder: String
    private var items: [SpaceUsage.Item] = []
    private var total: Int64 = 0
    private var process: Process?
    private var generation = 0
    private static let sizeFormatter: ByteCountFormatter = {
        let formatter = ByteCountFormatter()
        formatter.countStyle = .file
        return formatter
    }()

    /// (priečinok, názov) – panel doň prejde a položku označí.
    var onShow: ((String, String) -> Void)?
    /// Po presune do koša sa panely obnovia.
    var onChange: (() -> Void)?

    private var remote: RemoteLocation? { RemoteLocation(folder) }

    init(folder: String) {
        self.folder = folder
        panel = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 700, height: 520),
                         styleMask: [.titled, .resizable], backing: .buffered, defer: false)
        super.init()
        panel.minSize = NSSize(width: 520, height: 340)
        build()
        load()
    }

    private func build() {
        let title = NSTextField(labelWithString: L("Čo zaberá miesto"))
        title.font = NSFont.boldSystemFont(ofSize: NSFont.systemFontSize)
        place.font = NSFont.systemFont(ofSize: NSFont.smallSystemFontSize)
        place.textColor = .secondaryLabelColor
        place.lineBreakMode = .byTruncatingMiddle
        place.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)

        for (id, heading, width) in [("name", L("Názov"), 330.0), ("size", L("Veľkosť"), 100.0), ("bar", "", 170.0)] {
            let column = NSTableColumn(identifier: NSUserInterfaceItemIdentifier(id))
            column.title = heading
            column.width = width
            table.addTableColumn(column)
        }
        table.columnAutoresizingStyle = .uniformColumnAutoresizingStyle
        table.rowHeight = 20
        table.allowsMultipleSelection = true
        table.usesAlternatingRowBackgroundColors = true
        table.dataSource = self
        table.delegate = self
        table.target = self
        table.doubleAction = #selector(openTapped)
        let scroll = NSScrollView()
        scroll.documentView = table
        scroll.hasVerticalScroller = true
        scroll.borderType = .bezelBorder

        spinner.style = .spinning
        spinner.controlSize = .small
        spinner.isDisplayedWhenStopped = false
        status.lineBreakMode = .byTruncatingTail
        status.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        status.setContentHuggingPriority(.init(1), for: .horizontal)
        func setup(_ button: NSButton, _ title: String, _ action: Selector) {
            button.title = title
            button.bezelStyle = .rounded
            button.target = self
            button.action = action
        }
        setup(upButton, L("Hore"), #selector(upTapped))
        setup(showButton, L("Ukázať v paneli"), #selector(showTapped))
        setup(trashButton, L("Presunúť do koša…"), #selector(trashTapped))
        trashButton.isHidden = remote != nil
        let close = NSButton(title: L("Zavrieť"), target: self, action: #selector(closeTapped))
        close.bezelStyle = .rounded
        close.keyEquivalent = "\u{1b}"
        let bottom = NSStackView(views: [spinner, status, upButton, showButton, trashButton, close])
        bottom.orientation = .horizontal
        bottom.spacing = 8

        let content = NSView()
        let m: CGFloat = 18
        var constraints: [NSLayoutConstraint] = []
        for view in [title, place, scroll, bottom] as [NSView] {
            view.translatesAutoresizingMaskIntoConstraints = false
            content.addSubview(view)
            constraints.append(view.leadingAnchor.constraint(equalTo: content.leadingAnchor, constant: m))
            constraints.append(view.trailingAnchor.constraint(equalTo: content.trailingAnchor, constant: -m))
        }
        constraints += [
            title.topAnchor.constraint(equalTo: content.topAnchor, constant: m),
            place.topAnchor.constraint(equalTo: title.bottomAnchor, constant: 4),
            scroll.topAnchor.constraint(equalTo: place.bottomAnchor, constant: 10),
            bottom.topAnchor.constraint(equalTo: scroll.bottomAnchor, constant: 12),
            bottom.bottomAnchor.constraint(equalTo: content.bottomAnchor, constant: -m),
        ]
        NSLayoutConstraint.activate(constraints)
        panel.contentView = content
        panel.initialFirstResponder = table
    }

    func begin(on window: NSWindow) {
        parent = window
        window.beginSheet(panel, completionHandler: nil)
    }

    private func load() {
        generation += 1
        let current = generation
        process?.terminate()
        items = []
        total = 0
        table.reloadData()
        place.stringValue = folder
        spinner.startAnimation(nil)
        status.stringValue = L("Počítam veľkosti…")
        updateButtons()
        let finish: (String) -> Void = { [weak self] output in
            guard let self, current == self.generation else { return }
            self.spinner.stopAnimation(nil)
            let parsed = SpaceUsage.parse(output)
            self.items = parsed.items
            self.total = parsed.total
            self.table.reloadData()
            self.status.stringValue = parsed.items.isEmpty ? L("Priečinok je prázdny alebo sa nedá prečítať.")
                : L("Spolu \(Self.sizeFormatter.string(fromByteCount: parsed.total)) · položiek: \(parsed.items.count)")
            self.updateButtons()
        }
        if let remote {
            SSH.run(host: remote.host, command: L("sh -c ") + SSH.quote(SpaceUsage.command(remote.path))) { _, output in finish(output) }
            return
        }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/sh")
        process.arguments = ["-c", SpaceUsage.command(folder)]
        process.standardInput = FileHandle.nullDevice
        process.standardError = FileHandle.nullDevice
        let pipe = Pipe()
        process.standardOutput = pipe
        self.process = process
        DispatchQueue.global(qos: .userInitiated).async {
            var output = ""
            if (try? process.run()) != nil {
                output = String(decoding: pipe.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
                process.waitUntilExit()
            }
            DispatchQueue.main.async { finish(output) }
        }
    }

    private var selectedItems: [SpaceUsage.Item] {
        table.selectedRowIndexes.compactMap { $0 < items.count ? items[$0] : nil }
    }

    private func child(_ name: String) -> String {
        if let remote { return remote.child(name) }
        return (folder as NSString).appendingPathComponent(name)
    }

    private var parentFolder: String? {
        if let remote { return remote.parent }
        return folder == "/" ? nil : (folder as NSString).deletingLastPathComponent
    }

    private func updateButtons() {
        upButton.isEnabled = parentFolder != nil
        showButton.isEnabled = selectedItems.count == 1
        trashButton.isEnabled = !selectedItems.isEmpty
    }

    @objc private func openTapped() {
        let row = table.clickedRow >= 0 ? table.clickedRow : table.selectedRow
        guard row >= 0, row < items.count else { return }
        if items[row].isDirectory {
            folder = child(items[row].name)
            load()
        } else {
            showTapped()
        }
    }

    @objc private func upTapped() {
        guard let up = parentFolder else { return }
        folder = up
        load()
    }

    @objc private func showTapped() {
        guard let item = selectedItems.first else { return }
        process?.terminate()
        parent?.endSheet(panel)
        onShow?(folder, item.name)
    }

    @objc private func trashTapped() {
        let chosen = selectedItems
        guard remote == nil, !chosen.isEmpty else { return }
        let size = chosen.reduce(Int64(0)) { $0 + $1.size }
        let alert = NSAlert()
        alert.messageText = chosen.count == 1 ? L("Presunúť „\(chosen[0].name)“ do koša?")
            : L("Presunúť \(chosen.count) položiek do koša?")
        alert.informativeText = L("Uvoľní sa približne \(Self.sizeFormatter.string(fromByteCount: size)), keď kôš vyprázdnite. Z koša ich ešte môžete vrátiť.")
        alert.addButton(withTitle: L("Presunúť do koša"))
        alert.addButton(withTitle: L("Zrušiť"))
        alert.beginSheetModal(for: panel) { [weak self] response in
            guard let self, response == .alertFirstButtonReturn else { return }
            var failed: [String] = []
            for item in chosen {
                do { try FileManager.default.trashItem(at: URL(fileURLWithPath: self.child(item.name)), resultingItemURL: nil) }
                catch { failed.append(item.name) }
            }
            self.onChange?()
            self.load()
            if !failed.isEmpty {
                self.status.stringValue = L("Do koša sa nepodarilo presunúť: \(failed.joined(separator: ", "))")
            }
        }
    }

    @objc private func closeTapped() {
        process?.terminate()
        generation += 1
        parent?.endSheet(panel)
    }

    func numberOfRows(in tableView: NSTableView) -> Int { items.count }

    func tableViewSelectionDidChange(_ notification: Notification) { updateButtons() }

    func tableView(_ tableView: NSTableView, viewFor tableColumn: NSTableColumn?, row: Int) -> NSView? {
        guard row < items.count else { return nil }
        let item = items[row]
        switch tableColumn?.identifier.rawValue {
        case "size":
            let label = NSTextField(labelWithString: Self.sizeFormatter.string(fromByteCount: item.size))
            label.alignment = .right
            return label
        case "bar":
            let bar = NSLevelIndicator()
            bar.levelIndicatorStyle = .continuousCapacity
            bar.minValue = 0
            bar.maxValue = 1000
            bar.doubleValue = total > 0 ? Double(item.size) * 1000 / Double(total) : 0
            bar.fillColor = .controlAccentColor
            bar.warningValue = 2000
            bar.criticalValue = 2000
            bar.toolTip = total > 0 ? String(format: "%.1f %%", Double(item.size) * 100 / Double(total)) : nil
            return bar
        default:
            let label = NSTextField(labelWithString: (item.isDirectory ? "📁 " : "") + item.name)
            label.lineBreakMode = .byTruncatingMiddle
            return label
        }
    }
}
#endif
