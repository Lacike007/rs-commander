#if canImport(AppKit)
import AppKit

/// Počítače v miestnej sieti, ktoré sa ohlasujú cez Bonjour (mDNS): SSH/SFTP a SMB. Na naplnenie okna
/// „Pripojiť sa k serveru“ – nič sa nepripája, len sa zistí názov, adresa a port.
/// To isté robí okno pre Linux a Windows (Discovery v linux/rsync_commander.py).
final class Discovery: NSObject, NetServiceBrowserDelegate, NetServiceDelegate {
    struct Found: Hashable {
        let name: String
        let host: String
        let port: Int
        /// "ssh" alebo "smb".
        let kind: String
    }

    static let types = [("_ssh._tcp.", "ssh"), ("_sftp-ssh._tcp.", "ssh"), ("_smb._tcp.", "smb")]

    private var browsers: [NetServiceBrowser] = []
    private var kinds: [ObjectIdentifier: String] = [:]
    private var pending: [NetService: String] = [:]
    private var found: Set<Found> = []
    private var completion: (([Found]) -> Void)?

    /// Hľadá `seconds` sekúnd a potom zavolá `completion` (na hlavnom vlákne) so zoradeným zoznamom.
    func search(seconds: TimeInterval = 2.5, completion: @escaping ([Found]) -> Void) {
        self.completion = completion
        for (type, kind) in Self.types {
            let browser = NetServiceBrowser()
            browser.delegate = self
            kinds[ObjectIdentifier(browser)] = kind
            browser.searchForServices(ofType: type, inDomain: "local.")
            browsers.append(browser)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds) { [weak self] in self?.finish() }
    }

    private func finish() {
        browsers.forEach { $0.stop() }
        browsers = []
        pending.keys.forEach { $0.stop() }
        pending = [:]
        let result = found.sorted {
            let order = $0.name.localizedStandardCompare($1.name)
            return order == .orderedSame ? $0.kind < $1.kind : order == .orderedAscending
        }
        completion?(result)
        completion = nil
    }

    func netServiceBrowser(_ browser: NetServiceBrowser, didFind service: NetService, moreComing: Bool) {
        pending[service] = kinds[ObjectIdentifier(browser)] ?? "ssh"
        service.delegate = self
        service.resolve(withTimeout: 2)
    }

    func netServiceDidResolveAddress(_ sender: NetService) {
        guard let kind = pending[sender], let host = sender.hostName, sender.port > 0 else { return }
        // „mini.local.“ → „mini.local“; názov musí byť použiteľný ako adresa servera.
        let clean = host.hasSuffix(".") ? String(host.dropLast()) : host
        guard clean.range(of: #"^[A-Za-z0-9._-]+$"#, options: .regularExpression) != nil else { return }
        found.insert(Found(name: sender.name, host: clean, port: sender.port, kind: kind))
    }
}
#endif
