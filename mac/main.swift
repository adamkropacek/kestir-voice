import AppKit
import Darwin
import Foundation

private let home = FileManager.default.homeDirectoryForCurrentUser
private let root = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources")

// All state transitions and callbacks run on the main queue. A broken pipe
// ends the session without replaying an OPEN request or printing its reply.
final class Session {
    enum Phase { case starting, idle, opening, quitting, finished }
    private(set) var phase: Phase = .starting
    private let process = Process()
    private let input = Pipe()
    private let output = Pipe()
    private var buffer = Data()
    private var timeout: DispatchWorkItem?
    private var quitRequested = false
    var onURL: (String) -> Void = { _ in }
    var onBusy: () -> Void = {}
    var onExit: (Bool) -> Void = { _ in }

    func start(check: Bool) {
        process.executableURL = Bundle.main.bundleURL.deletingLastPathComponent().appendingPathComponent(".venv/bin/python3")
        process.arguments = ["-B", "-m", "meetings.local", "--desktop"] + (check ? ["--check"] : [])
        process.currentDirectoryURL = root
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = home.appendingPathComponent(".local/bin").path + ":/opt/homebrew/bin:/usr/local/bin:" +
            (env["PATH"] ?? "/usr/bin:/bin:/usr/sbin:/sbin")
        env["HF_HUB_OFFLINE"] = "1"
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONHOME"] = nil
        env["PYTHONPATH"] = nil
        process.environment = env
        process.standardInput = input
        process.standardOutput = output
        process.standardError = FileHandle.nullDevice
        process.terminationHandler = { [weak self] task in
            let clean = task.terminationReason == .exit && task.terminationStatus == 0
            DispatchQueue.main.async {
                guard let self else { return }
                self.finish(clean && self.phase == .quitting)
            }
        }
        output.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil }
            DispatchQueue.main.async { self?.receive(data) }
        }
        expect(.starting)
        do { try process.run() } catch { finish(false) }
    }

    private func expect(_ next: Phase) {
        timeout?.cancel()
        phase = next
        let deadline = DispatchWorkItem { [weak self] in self?.finish(false) }
        timeout = deadline
        DispatchQueue.main.asyncAfter(deadline: .now() + 30, execute: deadline)
    }

    private func send(_ command: String, waitingFor next: Phase) {
        expect(next)
        do { try input.fileHandleForWriting.write(contentsOf: Data((command + "\n").utf8)) }
        catch { finish(false) }
    }

    func open() {
        if phase == .idle { send("OPEN", waitingFor: .opening) }
    }

    func quit() {
        if phase == .idle { send("QUIT", waitingFor: .quitting) }
        else if phase == .opening || phase == .starting { quitRequested = true }
    }

    private func receive(_ data: Data) {
        guard phase != .finished else { return }
        if data.isEmpty {
            if phase != .quitting || !buffer.isEmpty { finish(false) }
            return
        }
        buffer.append(data)
        guard buffer.count <= 4096 else { finish(false); return }
        while let end = buffer.firstIndex(of: 10) {
            let line = String(decoding: buffer[..<end], as: UTF8.self)
            buffer.removeSubrange(...end)
            let previous = phase
            timeout?.cancel()
            phase = .idle
            switch (previous, line) {
            case (.starting, "READY"):
                if quitRequested { quit() } else { open() }
            case (.opening, _) where line.hasPrefix("URL "):
                let address = String(line.dropFirst(4))
                let local = #"^http://127\.0\.0\.1:[1-9][0-9]{0,4}/meetings/login\.html#[A-Za-z0-9._~-]+$"#
                guard address.range(of: local, options: .regularExpression) != nil,
                      let port = URLComponents(string: address)?.port, port <= 65535
                else { finish(false); return }
                if quitRequested { quit() } else { onURL(address) }
            case (.quitting, "BUSY"):
                quitRequested = false
                onBusy()
            default:
                finish(false)
                return
            }
        }
    }

    private func finish(_ clean: Bool) {
        guard phase != .finished else { return }
        phase = .finished
        timeout?.cancel()
        output.fileHandleForReading.readabilityHandler = nil
        try? input.fileHandleForWriting.close()
        onExit(clean)
    }
}

final class VoiceApp: NSObject, NSApplicationDelegate, NSMenuItemValidation {
    private let session = Session()
    private var item: NSStatusItem?

    func applicationDidFinishLaunching(_ notification: Notification) {
        let status = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        status.button?.image = NSImage(systemSymbolName: "waveform", accessibilityDescription: "KESTIR Voice")
        status.button?.toolTip = "KESTIR Voice"
        let menu = NSMenu()
        menu.addItem(withTitle: "Otevřít KESTIR Voice", action: #selector(openVoice), keyEquivalent: "o").target = self
        menu.addItem(.separator())
        menu.addItem(withTitle: "Ukončit KESTIR Voice", action: #selector(quitVoice), keyEquivalent: "q").target = self
        status.menu = menu
        item = status
        session.onURL = { [weak self] in self?.openBrowser($0) }
        session.onBusy = { [weak self] in
            self?.alert("Probíhá nahrávání nebo přepis. Počkejte na dokončení a zkuste aplikaci ukončit znovu.")
        }
        session.onExit = { [weak self] clean in
            if !clean {
                self?.alert("Místní služba neodpovídá. Spusťte aplikaci znovu ze složky se soubory KESTIR Voice.")
            }
            NSApp.terminate(nil)
        }
        session.start(check: false)
    }

    func validateMenuItem(_ item: NSMenuItem) -> Bool {
        item.action == #selector(quitVoice) ? session.phase != .quitting : session.phase == .idle
    }

    @objc private func openVoice() { session.open() }
    @objc private func quitVoice() { session.quit() }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        session.open()
        return false
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if session.phase == .finished { return .terminateNow }
        session.quit()
        return .terminateCancel
    }

    private func openBrowser(_ address: String) {
        // User-initiated activation only. Pass the single-use fragment via
        // Launch Services, never in the arguments of a shell or subprocess.
        let workspace = NSWorkspace.shared
        guard let url = URL(string: address),
              let chrome = workspace.urlForApplication(withBundleIdentifier: "com.google.Chrome")
        else {
            alert("Pro KESTIR Voice je potřeba Google Chrome.")
            return
        }
        let configuration = NSWorkspace.OpenConfiguration()
        configuration.activates = true
        workspace.open([url], withApplicationAt: chrome, configuration: configuration) { [weak self] app, error in
            if app == nil || error != nil {
                DispatchQueue.main.async {
                    self?.alert("Chrome se nepodařilo otevřít. Zkuste to znovu z nabídky v horní liště.")
                }
            }
        }
    }

    private func alert(_ text: String) {
        NSApp.activate(ignoringOtherApps: true)
        let dialog = NSAlert()
        dialog.messageText = "KESTIR Voice"
        dialog.informativeText = text
        dialog.addButton(withTitle: "Zavřít")
        dialog.runModal()
    }
}

signal(SIGPIPE, SIG_IGN)
if CommandLine.arguments.contains("--check") {
    // No NSApplication or browser in this path. Check both pipe directions,
    // the local origin, the one-time link format and a clean backend exit.
    let session = Session()
    session.onURL = { _ in session.quit() }
    session.onBusy = { exit(1) }
    session.onExit = { clean in
        print(clean ? "KESTIR Voice OK" : "Kontrola místní služby selhala.")
        exit(clean ? 0 : 1)
    }
    session.start(check: true)
    dispatchMain()
} else {
    let app = NSApplication.shared
    let delegate = VoiceApp()
    app.setActivationPolicy(.accessory)
    app.delegate = delegate
    withExtendedLifetime(delegate) { app.run() }
}
