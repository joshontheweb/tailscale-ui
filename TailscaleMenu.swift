// Tailscale Menu: a small menu bar app that shows the menu printed by
// tailscale.10s.py, with a real switch on the line that asks for one.
//
// It exists because SwiftBar can only draw text and pictures in a menu, and
// the Mac app's Connected line is a control (an NSSwitch). The script still
// prints SwiftBar's format, so it runs under SwiftBar too; this app reads the
// same lines and understands two more settings on a line:
//   switch=on|off   draw the line as a switch; flipping it runs the line's action
//   close=true      close the menu before running the action (it shows a dialog)
//   window=true     the line opens the window
//
// The window (at the end of this file) lists the tailnet's machines and exit
// nodes, after the Mac app's: search, a machine's details, ping, Taildrop.
// It draws what `tailscale.10s.py data` prints, as the menu draws the rest.
//
// Build and install with ./install.sh. `TailscaleMenu --dump [script]` prints
// the menu it would show and exits.
import SwiftUI

let refreshEvery: TimeInterval = 10

struct Line {
    var level = 0
    var title = ""
    var params: [String: String] = [:]
    var isSeparator = false

    /// The command a click runs: the script, then param1, param2, ...
    var command: [String]? {
        guard let bash = params["bash"] else { return nil }
        var args = [bash]
        var n = 1
        while let p = params["param\(n)"] { args.append(p); n += 1 }
        return args
    }
    var hasAction: Bool {
        params["bash"] != nil || params["href"] != nil || params["refresh"] == "true" || params["window"] == "true"
    }
}

/// `key=value key="two words"` -> [key: value]
func parseParams(_ text: String) -> [String: String] {
    var out: [String: String] = [:]
    let c = Array(text)
    var i = 0
    while i < c.count {
        while i < c.count, c[i] == " " { i += 1 }
        var key = ""
        while i < c.count, c[i] != "=", c[i] != " " { key.append(c[i]); i += 1 }
        guard i < c.count, c[i] == "=" else { continue }
        i += 1
        var value = ""
        if i < c.count, c[i] == "\"" {
            i += 1
            while i < c.count, c[i] != "\"" { value.append(c[i]); i += 1 }
            i += 1
        } else {
            while i < c.count, c[i] != " " { value.append(c[i]); i += 1 }
        }
        if !key.isEmpty { out[key] = value }
    }
    return out
}

/// The script's output -> the line for the menu bar, and the menu's lines.
func parse(_ output: String) -> (header: Line?, body: [Line]) {
    var header: Line?
    var body: [Line] = []
    var inBody = false
    for raw in output.split(separator: "\n", omittingEmptySubsequences: true) {
        var text = String(raw)
        if !inBody && text == "---" { inBody = true; continue }
        var line = Line()
        while inBody, text.hasPrefix("--"), text != "---" {  // each "--" is one submenu deeper
            text.removeFirst(2)
            line.level += 1
        }
        if text == "---" {
            line.isSeparator = true
        } else if let bar = text.firstIndex(of: "|") {
            line.title = text[..<bar].trimmingCharacters(in: .whitespaces)
            line.params = parseParams(String(text[text.index(after: bar)...]))
        } else {
            line.title = text.trimmingCharacters(in: .whitespaces)
        }
        if inBody { body.append(line) } else if header == nil { header = line }
    }
    return (header, body)
}

func color(_ name: String) -> NSColor? {
    switch name.lowercased() {
    case "gray", "grey": return .secondaryLabelColor
    case "red": return .systemRed
    default: break
    }
    guard name.hasPrefix("#"), name.count == 7, let v = Int(name.dropFirst(), radix: 16) else { return nil }
    return NSColor(srgbRed: CGFloat(v >> 16 & 255) / 255, green: CGFloat(v >> 8 & 255) / 255,
                   blue: CGFloat(v & 255) / 255, alpha: 1)
}

func image(_ params: [String: String]) -> NSImage? {
    for (key, isTemplate) in [("templateImage", true), ("image", false)] {
        if let b64 = params[key], let data = Data(base64Encoded: b64), let img = NSImage(data: data) {
            img.isTemplate = isTemplate
            return img
        }
    }
    if let name = params["sfimage"], let img = NSImage(systemSymbolName: name, accessibilityDescription: nil) {
        if let c = params["sfcolor"].flatMap(color) {
            return img.withSymbolConfiguration(.init(paletteColors: [c]))
        }
        return img
    }
    return nil
}

/// A small switch, drawn here: NSSwitch takes the system accent colour and
/// goes grey in a menu, whose window is never the key one. `tint` is the track
/// when on (the script's track=); without one it is grey, as when off.
final class Toggle: NSControl {
    var state: NSControl.StateValue = .off { didSet { needsDisplay = true } }
    var tint: NSColor? { didSet { needsDisplay = true } }
    override var isEnabled: Bool { didSet { needsDisplay = true } }
    override var intrinsicContentSize: NSSize { NSSize(width: 26, height: 15) }

    override func draw(_ dirtyRect: NSRect) {
        let on = state == .on
        let track = on ? tint ?? NSColor.secondaryLabelColor : NSColor.tertiaryLabelColor
        track.withAlphaComponent(track.alphaComponent * (isEnabled ? 1 : 0.5)).setFill()
        NSBezierPath(roundedRect: bounds, xRadius: bounds.height / 2, yRadius: bounds.height / 2).fill()
        let side = bounds.height - 3
        let knob = NSRect(x: on ? bounds.maxX - side - 1.5 : 1.5, y: 1.5, width: side, height: side)
        NSColor.white.setFill()
        NSBezierPath(ovalIn: knob).fill()
    }

    override func mouseDown(with event: NSEvent) {}
    override func mouseUp(with event: NSEvent) {
        guard isEnabled, bounds.contains(convert(event.locationInWindow, from: nil)) else { return }
        state = state == .on ? .off : .on
        sendAction(action, to: target)
    }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
}

/// The Connected line: a switch and its label, as in the Mac app's menu.
final class SwitchRow: NSView {
    let toggle = Toggle()
    let label = NSTextField(labelWithString: "")
    var line: Line
    var whenFlipped: ((Line) -> Void)?

    init(_ line: Line) {
        self.line = line
        super.init(frame: NSRect(x: 0, y: 0, width: 220, height: 30))
        autoresizingMask = [.width]
        toggle.target = self
        toggle.action = #selector(flip)
        label.font = .menuFont(ofSize: 0)
        for v in [toggle, label] as [NSView] {
            v.translatesAutoresizingMaskIntoConstraints = false
            addSubview(v)
        }
        NSLayoutConstraint.activate([
            toggle.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 14),
            toggle.centerYAnchor.constraint(equalTo: centerYAnchor),
            label.leadingAnchor.constraint(equalTo: toggle.trailingAnchor, constant: 8),
            label.centerYAnchor.constraint(equalTo: centerYAnchor),
            label.trailingAnchor.constraint(lessThanOrEqualTo: trailingAnchor, constant: -14),
        ])
        show(line)
    }
    required init?(coder: NSCoder) { fatalError("not used") }

    func show(_ line: Line) {
        self.line = line
        label.stringValue = line.title
        toggle.state = line.params["switch"] == "on" ? .on : .off
        toggle.tint = line.params["track"].flatMap(color)
        toggle.isEnabled = line.hasAction
        toolTip = line.params["tooltip"]
        setFrameSize(NSSize(width: max(220, label.intrinsicContentSize.width + 14 + 40 + 8 + 14), height: 30))
    }

    @objc func flip() {
        toggle.isEnabled = false  // until the script reports the new state
        whenFlipped?(line)
    }
}

final class Controller: NSObject, NSApplicationDelegate, NSMenuDelegate {
    let script: String
    var statusItem: NSStatusItem?
    var lines: [Line] = []
    var menuIsOpen = false
    weak var switchRow: SwitchRow?
    var window: NSWindow?
    lazy var tailnet = Tailnet(script: script)

    init(script: String) { self.script = script }

    func applicationDidFinishLaunching(_ note: Notification) {
        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        item.button?.image = NSImage(systemSymbolName: "network", accessibilityDescription: "Tailscale")
        statusItem = item
        NSApp.mainMenu = mainMenu()
        refresh()
        let timer = Timer(timeInterval: refreshEvery, repeats: true) { [weak self] _ in self?.refresh() }
        RunLoop.main.add(timer, forMode: .common)  // .common: keeps ticking while the menu is open
    }

    /// Run the script off the main thread, then show what it printed.
    func refresh() {
        DispatchQueue.global(qos: .userInitiated).async {
            let output = Controller.run([self.script]) ?? ""
            DispatchQueue.main.async { self.show(output) }
        }
    }

    func show(_ output: String) {
        var (header, body) = parse(output)
        if body.isEmpty {
            header = Line(params: ["sfimage": "network.slash"])
            body = [Line(title: "The menu script printed nothing"), Line(title: script, params: ["size": "11"]),
                    Line(isSeparator: true), Line(title: "Try Again", params: ["refresh": "true"])]
        }
        lines = body
        if let button = statusItem?.button {
            button.image = header.flatMap { image($0.params) }
            button.title = header?.title ?? ""
            button.setAccessibilityLabel("Tailscale")
        }
        if window?.isVisible == true { tailnet.refresh() }
        if menuIsOpen {
            // Rebuilding a menu while it is open makes it jump; only move the switch.
            if let row = switchRow, let line = body.first(where: { $0.params["switch"] != nil }) { row.show(line) }
        } else {
            statusItem?.menu = build(body)
        }
    }

    func build(_ lines: [Line]) -> NSMenu {
        let root = NSMenu()
        root.autoenablesItems = false
        root.delegate = self
        var menus = [root]                 // menus[level] is the menu being filled at that depth
        var last: [NSMenuItem?] = [nil]    // the last line added at each depth
        for line in lines {
            if line.level >= menus.count {
                guard line.level == menus.count, let parent = last[line.level - 1] else { continue }
                let sub = NSMenu()
                sub.autoenablesItems = false
                parent.submenu = sub
                parent.isEnabled = true
                menus.append(sub)
                last.append(nil)
            } else {
                menus.removeLast(menus.count - line.level - 1)
                last.removeLast(last.count - line.level - 1)
            }
            let item = line.isSeparator ? NSMenuItem.separator() : self.item(line)
            menus[line.level].addItem(item)
            last[line.level] = item
        }
        root.addItem(.separator())
        root.addItem(withTitle: "Quit", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        return root
    }

    func item(_ line: Line) -> NSMenuItem {
        if line.params["switch"] != nil {
            let row = SwitchRow(line)
            row.whenFlipped = { [weak self] line in self?.act(line) }
            switchRow = row
            let item = NSMenuItem()
            item.view = row
            return item
        }
        if !line.hasAction, line.params["size"] != nil {
            return NSMenuItem.sectionHeader(title: line.title)  // small grey heading, as macOS draws them
        }
        let item = NSMenuItem(title: line.title, action: line.hasAction ? #selector(clicked(_:)) : nil,
                              keyEquivalent: "")
        item.target = self
        item.representedObject = line
        item.isEnabled = line.hasAction
        item.state = line.params["checked"] == "true" ? .on : .off
        item.toolTip = line.params["tooltip"]
        item.image = image(line.params)
        if let c = line.params["color"].flatMap(color) {
            item.attributedTitle = NSAttributedString(string: line.title, attributes: [
                .foregroundColor: c, .font: NSFont.menuFont(ofSize: 0)])
        }
        return item
    }

    @objc func clicked(_ sender: NSMenuItem) {
        if let line = sender.representedObject as? Line { act(line) }
    }

    func act(_ line: Line) {
        if line.params["close"] == "true" { statusItem?.menu?.cancelTracking() }
        if line.params["window"] == "true" {
            openWindow()
        } else if let href = line.params["href"], let url = URL(string: href) {
            NSWorkspace.shared.open(url)
        } else if let command = line.command {
            DispatchQueue.global(qos: .userInitiated).async {
                _ = Controller.run(command)
                DispatchQueue.main.async { self.refresh() }
            }
        } else {
            refresh()
        }
    }

    func openWindow() {
        if window == nil {
            let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 900, height: 560),
                             styleMask: [.titled, .closable, .miniaturizable, .resizable],
                             backing: .buffered, defer: false)
            w.title = "Tailscale"
            w.contentViewController = NSHostingController(rootView: TailnetView(tailnet: tailnet))
            w.setContentSize(NSSize(width: 900, height: 560))
            w.isReleasedWhenClosed = false
            w.center()
            w.setFrameAutosaveName("Tailnet")
            window = w
        }
        tailnet.refresh()
        NSApp.activate(ignoringOtherApps: true)
        window?.makeKeyAndOrderFront(nil)
    }

    /// Never seen (the app has no Dock icon), but it is what gives the window
    /// Command-W, and its search field Command-C, -V, -X and -A.
    func mainMenu() -> NSMenu {
        let main = NSMenu()
        func add(_ title: String, _ items: [(String, Selector, String)]) {
            let sub = NSMenu(title: title)
            for (name, action, key) in items { sub.addItem(withTitle: name, action: action, keyEquivalent: key) }
            let top = NSMenuItem()
            top.submenu = sub
            main.addItem(top)
        }
        add("Tailscale Menu", [("Quit Tailscale Menu", #selector(NSApplication.terminate(_:)), "q")])
        add("Edit", [("Cut", #selector(NSText.cut(_:)), "x"), ("Copy", #selector(NSText.copy(_:)), "c"),
                     ("Paste", #selector(NSText.paste(_:)), "v"), ("Select All", #selector(NSText.selectAll(_:)), "a")])
        add("Window", [("Close", #selector(NSWindow.performClose(_:)), "w")])
        return main
    }

    func menuWillOpen(_ menu: NSMenu) { menuIsOpen = true }
    func menuDidClose(_ menu: NSMenu) {
        menuIsOpen = false
        refresh()  // pick up whatever changed while it was open
    }

    /// Run a command and return what it printed, or nil if it could not be run.
    static func run(_ command: [String]) -> String? {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: command[0])
        p.arguments = Array(command.dropFirst())
        let out = Pipe()
        p.standardOutput = out
        p.standardError = FileHandle.nullDevice
        p.environment = ProcessInfo.processInfo.environment.merging(["TAILSCALE_MENU": "1"]) { $1 }
        do { try p.run() } catch { return nil }
        let data = out.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        return String(data: data, encoding: .utf8)
    }
}

// The window.

struct Device: Codable, Identifiable {
    var id: String
    var name: String
    var dns: String
    var addresses: [String]
    var os: String
    var owner: String
    var mine: Bool
    var isSelf: Bool
    var online: Bool
    var lastSeen: String
    var connection: String
    var tags: [String]
    var expires: String
    var exitOption: Bool
    var exitNode: Bool
    var recommended: Bool
    var city: String
    var country: String

    var status: String {
        if isSelf { return "This device" }
        if online { return "Connected" }
        return lastSeen.isEmpty ? "Offline" : "Offline, last seen " + lastSeen
    }
    func matches(_ search: String) -> Bool {
        search.isEmpty || ([name, dns, owner, os, city, country] + addresses + tags)
            .contains { $0.localizedCaseInsensitiveContains(search) }
    }
}

/// What `tailscale.10s.py data` prints.
struct Snapshot: Codable {
    var problem = ""
    var label = ""
    var on = false
    var fine = false
    var warnings: [String] = []
    var routeLost = false    // the Mac has lost its route to the internet
    var exitsBlocked = ""    // why exit nodes cannot be turned on, if they cannot
    var tailnet = ""
    var version = ""
    var admin = ""
    var devices: [Device] = []
}

final class Tailnet: ObservableObject {
    let script: String
    @Published var snapshot = Snapshot()
    @Published var said: [String: String] = [:]  // what the last ping or send to a machine answered, by its id

    init(script: String) { self.script = script }

    /// Run the script with an action, off the main thread; `then` gets what it printed.
    func run(_ action: [String], then: @escaping (String) -> Void = { _ in }) {
        DispatchQueue.global(qos: .userInitiated).async {
            let out = (Controller.run([self.script] + action) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            DispatchQueue.main.async { then(out) }
        }
    }

    func refresh() {
        run(["data"]) { out in
            if let new = try? JSONDecoder().decode(Snapshot.self, from: Data(out.utf8)) {
                self.snapshot = new
            } else {
                self.snapshot = Snapshot(problem: out.isEmpty ? "The menu script printed nothing" : out)
            }
        }
    }

    /// An action that changes something: run it, then read the tailnet again.
    func act(_ action: [String]) { run(action) { _ in self.refresh() } }

    func ping(_ device: Device) {
        guard let address = device.addresses.first else { return }
        said[device.id] = "Pinging…"
        run(["ping", address]) { self.said[device.id] = $0.isEmpty ? "No answer" : $0 }
    }

    func send(_ files: [URL], to device: Device) {
        guard let address = device.addresses.first, !files.isEmpty else { return }
        said[device.id] = files.count == 1 ? "Sending \(files[0].lastPathComponent)…" : "Sending \(files.count) files…"
        run(["send", address] + files.map(\.path)) { self.said[device.id] = $0 }
    }
}

struct TailnetView: View {
    @ObservedObject var tailnet: Tailnet
    @State private var section: String? = "devices"
    @State private var chosen: String?
    @State private var search = ""

    var exits: Bool { section == "exits" }

    /// The middle column: the machines of this section that match the search, under headings.
    var groups: [(title: String, devices: [Device])] {
        let all = tailnet.snapshot.devices.filter { $0.matches(search) }
        var out: [(String, [Device])] = []
        func add(_ title: String, _ devices: [Device]) { if !devices.isEmpty { out.append((title, devices)) } }
        if exits {
            let nodes = all.filter(\.exitOption)
            add("Tailnet Exit Nodes", nodes.filter { $0.country.isEmpty })
            for country in Set(nodes.map(\.country)).subtracting([""]).sorted() {
                add(country, nodes.filter { $0.country == country }.sorted { ($0.city, $0.name) < ($1.city, $1.name) })
            }
        } else {
            let machines = all.filter { $0.country.isEmpty }
            add("This Device", machines.filter(\.isSelf))
            add("My Devices", machines.filter { $0.mine && !$0.isSelf })
            let others = machines.filter { !$0.mine }
            for owner in Set(others.map(\.owner)).sorted() {
                add(owner.isEmpty ? "Unknown User" : owner, others.filter { $0.owner == owner })
            }
        }
        return out
    }

    var body: some View {
        NavigationSplitView {
            List(selection: $section) {
                Label("Devices", systemImage: "laptopcomputer").tag("devices")
                Label("Exit Nodes", systemImage: "globe").tag("exits")
            }
            .safeAreaInset(edge: .bottom) { ConnectionFooter(tailnet: tailnet) }
            .navigationSplitViewColumnWidth(min: 180, ideal: 200, max: 260)
        } content: {
            Group {
                if !tailnet.snapshot.problem.isEmpty {
                    Text(tailnet.snapshot.problem).foregroundStyle(.secondary).padding()
                } else if groups.isEmpty {
                    Text(search.isEmpty ? (exits ? "No Exit Nodes Available" : "No devices") : "Nothing matches “\(search)”")
                        .foregroundStyle(.secondary).frame(maxWidth: .infinity, maxHeight: .infinity)
                } else {
                    List(selection: $chosen) {
                        ForEach(groups, id: \.title) { group in
                            Section(group.title) {
                                ForEach(group.devices) { DeviceRow(device: $0, exits: exits, tailnet: tailnet).tag($0.id) }
                            }
                        }
                    }
                }
            }
            .safeAreaInset(edge: .top, spacing: 0) {
                VStack(alignment: .leading, spacing: 6) {
                    TextField(exits ? "Search exit nodes" : "Search devices", text: $search)
                        .textFieldStyle(.roundedBorder)
                    if exits, !tailnet.snapshot.exitsBlocked.isEmpty {
                        Text(tailnet.snapshot.exitsBlocked)
                            .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    }
                }
                .padding(8)
            }
            .navigationSplitViewColumnWidth(min: 240, ideal: 280, max: 400)
        } detail: {
            if let device = tailnet.snapshot.devices.first(where: { $0.id == chosen }) {
                DeviceDetail(device: device, tailnet: tailnet)
            } else {
                Text(exits ? "Select an exit node" : "Select a device").foregroundStyle(.secondary)
            }
        }
        .frame(minWidth: 760, minHeight: 420)
    }
}

/// At the foot of the sidebar: the connection, and Tailscale's warnings about it.
struct ConnectionFooter: View {
    @ObservedObject var tailnet: Tailnet

    var body: some View {
        let now = tailnet.snapshot
        VStack(alignment: .leading, spacing: 6) {
            if now.routeLost {
                Label("No Route to the Internet", systemImage: "exclamationmark.triangle.fill")
                    .font(.caption).foregroundStyle(.orange)
                Button("Repair Internet Connection…") { tailnet.act(["repair"]) }.font(.caption)
            }
            ForEach(now.warnings, id: \.self) { warning in
                Label(warning, systemImage: "exclamationmark.triangle.fill")
                    .font(.caption).foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
            }
            HStack(spacing: 6) {
                Circle().fill(now.fine ? Color.green : now.on ? .orange : .gray).frame(width: 8, height: 8)
                Text(now.label.isEmpty ? "Tailscale" : now.label).font(.callout.weight(.medium))
            }
            if !now.tailnet.isEmpty { Text(now.tailnet).font(.caption).foregroundStyle(.secondary) }
            if let url = URL(string: now.admin), !now.admin.isEmpty {
                Button("Admin Console…") { NSWorkspace.shared.open(url) }.buttonStyle(.link).font(.caption)
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct DeviceRow: View {
    let device: Device
    let exits: Bool
    @ObservedObject var tailnet: Tailnet

    var body: some View {
        HStack(spacing: 8) {
            Circle().fill(device.online ? Color.green : .gray.opacity(0.4)).frame(width: 8, height: 8)
            VStack(alignment: .leading, spacing: 1) {
                Text(exits && !device.city.isEmpty ? device.city : device.name)
                Text(exits ? (device.recommended ? "Recommended" : device.city.isEmpty ? device.status : device.name)
                           : (device.addresses.first ?? ""))
                    .font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
            if exits {
                // As in the Mac app: play to send all traffic through it, stop to stop.
                Button { tailnet.act(["exit", device.exitNode ? "" : device.addresses.first ?? ""]) } label: {
                    Image(systemName: device.exitNode ? "stop.fill" : "play.fill")
                }
                .buttonStyle(.borderless)
                .foregroundStyle(device.exitNode ? Color.green : .secondary)
                .disabled(!device.exitNode && (!device.online || !tailnet.snapshot.exitsBlocked.isEmpty))
                .help(device.exitNode ? "Stop using this exit node" : "Use this exit node")
            }
        }
        .padding(.vertical, 2)
    }
}

struct DeviceDetail: View {
    let device: Device
    @ObservedObject var tailnet: Tailnet

    /// (label, value, can be copied)
    var fields: [(String, String, Bool)] {
        var out: [(String, String, Bool)] = device.addresses.map { ("Address", $0, true) }
        func add(_ label: String, _ value: String, copy: Bool = false) { if !value.isEmpty { out.append((label, value, copy)) } }
        add("MagicDNS Name", device.dns, copy: true)
        add("Owner", device.owner)
        add("OS", device.os)
        add("Connection", device.connection)
        add("Tags", device.tags.joined(separator: ", "))
        add("Key Expires", device.expires)
        add("Location", [device.city, device.country].filter { !$0.isEmpty }.joined(separator: ", "))
        return out
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(device.name).font(.title2.bold())
                    HStack(spacing: 6) {
                        Circle().fill(device.online ? Color.green : .gray.opacity(0.4)).frame(width: 8, height: 8)
                        Text(device.status).foregroundStyle(.secondary)
                    }
                }
                Grid(alignment: .leading, horizontalSpacing: 14, verticalSpacing: 7) {
                    ForEach(Array(fields.enumerated()), id: \.offset) { _, field in
                        GridRow {
                            Text(field.0).foregroundStyle(.secondary)
                            HStack(spacing: 6) {
                                Text(field.1).textSelection(.enabled)
                                if field.2 {
                                    Button { tailnet.run(["copy", field.1]) } label: { Image(systemName: "doc.on.doc") }
                                        .buttonStyle(.borderless).help("Copy " + field.1)
                                }
                            }
                        }
                    }
                }
                if !device.isSelf {
                    HStack {
                        Button("Ping") { tailnet.ping(device) }.disabled(!device.online)
                        Button("Send File…") {
                            let panel = NSOpenPanel()
                            panel.allowsMultipleSelection = true
                            panel.prompt = "Send"
                            if panel.runModal() == .OK { tailnet.send(panel.urls, to: device) }
                        }
                        .disabled(!device.online)
                        if device.exitOption {
                            Button(device.exitNode ? "Stop Using as Exit Node" : "Use as Exit Node") {
                                tailnet.act(["exit", device.exitNode ? "" : device.addresses.first ?? ""])
                            }
                            .disabled(!device.exitNode && (!device.online || !tailnet.snapshot.exitsBlocked.isEmpty))
                        }
                    }
                    if let answer = tailnet.said[device.id] {
                        Text(answer).font(.callout).textSelection(.enabled)
                    }
                    Text("Drop files here to send them to \(device.name) with Taildrop.")
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
            .padding(20)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .dropDestination(for: URL.self) { files, _ in
            guard !device.isSelf, device.online else { return false }
            tailnet.send(files.filter(\.isFileURL), to: device)
            return true
        }
    }
}

func dump(_ menu: NSMenu, indent: String = "") {
    for item in menu.items {
        var what = item.isSeparatorItem ? "────" : item.title
        if let row = item.view as? SwitchRow {
            what = "[switch \(row.toggle.state == .on ? "ON" : "off")\(row.toggle.tint == nil ? "" : ", tinted")\(row.toggle.isEnabled ? "" : ", disabled")] \(row.label.stringValue)"
        }
        var notes: [String] = []
        if item.state == .on { notes.append("✓") }
        if !item.isEnabled && !item.isSeparatorItem { notes.append("disabled") }
        if item.isSectionHeader { notes.append("heading") }
        if item.image != nil { notes.append("image") }
        if let line = item.representedObject as? Line, let c = line.command { notes.append("runs: " + c.dropFirst().joined(separator: " ")) }
        print(indent + what + (notes.isEmpty ? "" : "   (" + notes.joined(separator: ", ") + ")"))
        if let sub = item.submenu { dump(sub, indent: indent + "    ") }
    }
}

let arguments = Array(CommandLine.arguments.dropFirst())
let wantsDump = arguments.first == "--dump"
let script = arguments.last(where: { !$0.hasPrefix("--") })
    ?? Bundle.main.path(forResource: "tailscale.10s", ofType: "py")
    ?? ""
let controller = Controller(script: script)
if wantsDump {
    let (header, body) = parse(Controller.run([script]) ?? "")
    let icon = header.flatMap { image($0.params) }
    print("menu bar icon: " + (icon.map { "\(Int($0.size.width)) x \(Int($0.size.height)) points, template=\($0.isTemplate)" } ?? "none"))
    dump(controller.build(body))
} else {
    let app = NSApplication.shared
    app.delegate = controller
    app.setActivationPolicy(.accessory)  // no Dock icon
    app.run()
}
