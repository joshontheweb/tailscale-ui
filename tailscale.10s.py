#!/usr/bin/python3
# <swiftbar.title>Tailscale</swiftbar.title>
# <swiftbar.desc>A menu for the Homebrew (command-line) Tailscale: laid out like the Mac app's menu.</swiftbar.desc>
# <swiftbar.hideAbout>true</swiftbar.hideAbout>
# <swiftbar.hideRunInTerminal>true</swiftbar.hideRunInTerminal>
# <swiftbar.hideDisablePlugin>true</swiftbar.hideDisablePlugin>
# <swiftbar.hideSwiftBar>true</swiftbar.hideSwiftBar>
"""SwiftBar plugin for the Homebrew Tailscale, which has no menu of its own.

Tailscale Menu (TailscaleMenu.swift) or SwiftBar runs this file every 10
seconds and draws what it prints. A click on a menu line runs this same file with an action
as its arguments (see ACTIONS at the bottom).

Changing settings only calls the `tailscale` command. It works without sudo
because tailscaled lets members of the Mac's admin group do so. The one thing
that needs a password is repairing the internet connection (see below).
"""
import base64
import ipaddress
import json
import os
import re
import struct
import subprocess
import sys
import textwrap
import time
import zlib
from datetime import datetime, timezone

# Homebrew's tailscale: /opt/homebrew on Apple silicon, /usr/local on Intel.
# Not looked up on PATH: an app started at login has neither folder on it.
TAILSCALE = next((p for p in ("/opt/homebrew/bin/tailscale", "/usr/local/bin/tailscale")
                  if os.path.exists(p)), "/opt/homebrew/bin/tailscale")
ME = os.path.realpath(__file__)
ADMIN = "https://console.tailscale.com/admin/machines"

# Homebrew's tailscaled deletes the Mac's own default route when an exit node is
# turned off, or Tailscale is disconnected while using one: no internet, even
# with Tailscale off, until the route is put back. So exit nodes are not offered.
# Once a release has the fix (https://github.com/tailscale/tailscale/pull/23334),
# set this to "" to offer them again; everything that uses it, and the repair
# below, can then go.
EXIT_NODE_BUG = "https://github.com/tailscale/tailscale/issues/21395"
EXIT_NODES_BLOCKED = "Turning an exit node off can cut this Mac off from the internet: a bug in the Homebrew Tailscale."


def run(*args, timeout=8):
    """Run tailscale; return (ok, output)."""
    try:
        r = subprocess.run([TAILSCALE, *args], capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr or r.stdout).strip()
    except FileNotFoundError:
        return False, TAILSCALE + " is not installed"
    except subprocess.TimeoutExpired:
        return False, "tailscale did not answer in %d seconds" % timeout


def read_json(*args):
    ok, out = run(*args)
    if not ok:
        return None, out
    try:
        return json.loads(out), ""
    except ValueError:
        return None, "could not read tailscale's answer"


def ask_mac(*command, feed=None):
    """What one of macOS's own commands prints ("" if it cannot be run)."""
    try:
        r = subprocess.run(command, input=feed, capture_output=True, text=True, timeout=5)
        return r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def lost_route():
    """(interface, router) if the Mac is on a network but its default route is
    gone, else None. The router is "" if macOS has no record of it.

    macOS keeps its own record of the network in use, which still names the
    router after something else has deleted the route."""
    try:
        r = subprocess.run(["/sbin/route", "-n", "get", "-inet", "default"],
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    # It exits 0 either way: only what it says tells.
    if "interface:" in r.stdout or "not in table" not in r.stdout + r.stderr:
        return None
    record = ask_mac("/usr/sbin/scutil", feed="show State:/Network/Global/IPv4\n")
    interface = re.search(r"^\s*PrimaryInterface : (en\d+)\s*$", record, re.M)
    if not interface:
        return None  # on no network, or on one that is not ours to repair
    router = re.search(r"^\s*Router : (\S+)\s*$", record, re.M)
    try:
        router = str(ipaddress.IPv4Address(router.group(1))) if router else ""
    except ValueError:
        router = ""
    return interface.group(1), router


def repair_command(interface, router):
    """The command, for root, that brings the default route back."""
    if router:
        return "/sbin/route -n add -inet default " + router
    if ask_mac("/usr/sbin/ipconfig", "getpacket", interface).strip():  # its address came from DHCP
        return "/usr/sbin/ipconfig set %s DHCP" % interface
    return ""


def repair():
    lost = lost_route()
    if not lost:
        dialog("Nothing to repair: this Mac has its route to the internet.")
        return
    command = repair_command(*lost)
    if not command:
        dialog("The route to the internet is gone, and macOS has no record of the router. "
               "Restart the Mac to bring it back.", icon="caution")
        return
    script = "do shell script %s with prompt %s with administrator privileges" % (
        json.dumps(command), json.dumps("Tailscale Menu wants to put back this Mac's route to the internet."))
    r = subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, text=True)
    if r.returncode != 0:
        if "-128" not in r.stderr:  # -128: cancelled
            dialog("That did not work:\n\n" + r.stderr.strip(), icon="caution")
        return
    for _ in range(10):  # renewing DHCP takes a moment
        if not lost_route():
            return
        time.sleep(1)
    dialog("The route to the internet is still missing. Restart the Mac to bring it back.", icon="caution")


def exit_node_on():
    """Whether Tailscale is connected with an exit node set."""
    prefs, _ = read_json("debug", "prefs")
    prefs = prefs or {}
    return bool(prefs.get("WantRunning") and (prefs.get("ExitNodeID") or prefs.get("ExitNodeIP")))


def clean(text):
    """A menu line ends at '|', so keep it out of names."""
    return str(text).replace("|", "/").replace("\n", " ").strip()


def line(text, level=0, action=None, **params):
    """Print one menu line. `action` is the argument list this file is re-run with."""
    parts = []
    if action:
        parts.append('bash="%s"' % ME)
        parts += ['param%d="%s"' % (i + 1, a) for i, a in enumerate(action)]
        parts += ["terminal=false", "refresh=true"]
    parts += ['%s="%s"' % (k, str(v).replace('"', "'")) for k, v in params.items()]
    print("--" * level + clean(text) + (" | " + " ".join(parts) if parts else ""))


def name_of(peer):
    dns = (peer.get("DNSName") or "").split(".")[0]
    return dns or peer.get("HostName") or "unnamed"


def address_of(peer):
    ips = peer.get("TailscaleIPs") or []
    return ips[0] if ips else ""


def ago(stamp):
    """'2026-12-27T00:09:32.1Z' -> '2 days ago'."""
    try:
        then = datetime.strptime(stamp[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return ""
    if then.year < 2000:
        return ""
    minutes = int((datetime.now(timezone.utc) - then).total_seconds() // 60)
    if minutes < 1:
        return "just now"
    for size, word in ((1440, "day"), (60, "hour"), (1, "minute")):
        if minutes >= size:
            n = minutes // size
            return "%d %s%s ago" % (n, word, "" if n == 1 else "s")
    return ""


def png(pixels, width, height):
    """A PNG from a list of (red, green, blue, alpha) pixels, row by row."""
    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))
    rows = b"".join(b"\0" + b"".join(bytes(p) for p in pixels[y * width:(y + 1) * width])
                    for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"pHYs", struct.pack(">IIB", 5669, 5669, 1))  # 144 dpi: drawn at half size, sharp
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def switch(on, green=True):
    """A picture of a macOS switch, 26 x 15 points: the knob at the right when
    on, and the track green then unless told not; grey with the knob at the
    left when off."""
    scale, width, height = 2, 52, 30
    track = (52, 199, 89, 255) if on and green else (142, 142, 147, 255 if on else 140)
    knob_x = 18.5 if on else 7.5
    pixels = []
    for py in range(height):
        for px in range(width):
            x, y = (px + 0.5) / scale, (py + 0.5) / scale
            cover = lambda d: min(1.0, max(0.0, d * scale + 0.5))
            in_track = cover(7.5 - to_segment(x, y, 7.5, 7.5, 18.5, 7.5))
            in_knob = cover(6.0 - ((x - knob_x) ** 2 + (y - 7.5) ** 2) ** 0.5)
            rgb = [round(track[i] + (255 - track[i]) * in_knob) for i in range(3)]
            alpha = track[3] * in_track
            pixels.append((*rgb, round(alpha + (255 - alpha) * in_knob * in_track)))
    return base64.b64encode(png(pixels, width, height)).decode()


def to_segment(x, y, ax, ay, bx, by):
    """How far the point (x, y) is from the line between a and b."""
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
    return ((x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2) ** 0.5


# Strokes drawn over the dots, as (x1, y1, x2, y2) in points on the icon's 22 x 22.
ARROW = ((9.0, 17.0, 19.6, 17.0), (19.6, 17.0, 16.2, 13.6), (19.6, 17.0, 16.2, 20.4))
CROSS = ((11.4, 13.4, 18.2, 20.2), (11.4, 20.2, 18.2, 13.4))
LOGO = {(1, 0), (1, 1), (1, 2), (2, 1)}
THROUGH_EXIT_NODE = {(1, 0), (1, 1), (1, 2)}
BESIDE_CROSS = {(0, 0), (0, 1), (0, 2), (1, 0), (2, 0)}  # the dots the cross leaves room for


def icon(lit, strokes=(), shown=None):
    """The Mac app's menu bar icon, as SwiftBar wants it: Tailscale's nine
    dots, with those at the (row, column)s in `lit` solid and the rest faint,
    and `strokes` drawn over them with a gap around, hiding the dots beneath.
    `shown`, if given, holds the only dots to draw."""
    scale, size, radius, half = 2, 44, 2.0, 0.85
    centres = (4.9, 10.9, 17.0)
    pixels = []
    for py in range(size):
        for px in range(size):
            x, y = (px + 0.5) / scale, (py + 0.5) / scale
            near = min([to_segment(x, y, *s) for s in strokes] or [99.0])
            alpha = min(1.0, max(0.0, (half - near) * scale + 0.5))
            room = min(1.0, max(0.0, (near - half - 1.1) * scale + 0.5))
            for r, cy in enumerate(centres):
                for c, cx in enumerate(centres):
                    if shown is not None and (r, c) not in shown:
                        continue
                    edge = (radius - ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5) * scale + 0.5
                    alpha = max(alpha, min(1.0, max(0.0, edge)) * room * (1.0 if (r, c) in lit else 0.3))
            pixels.append((0, 0, 0, int(alpha * 255)))
    return base64.b64encode(png(pixels, size, size)).decode()


def accounts():
    """[(id, account, is_current)] from `tailscale switch --list`."""
    ok, out = run("switch", "--list")
    found = []
    for row in out.splitlines()[1:] if ok else []:
        cells = row.split()
        if len(cells) >= 3:
            found.append((cells[0], cells[-1].rstrip("*"), cells[-1].endswith("*")))
    return found


def device(p, level):
    """One machine. A click copies its address, as in the Mac app."""
    addr = address_of(p)
    label = name_of(p) if p.get("DNSName") else "Shared device (%s)" % addr
    if p.get("Online"):
        line(label, level=level, action=["copy", addr], tooltip="Copy " + addr)
    else:
        seen = ago(p.get("LastSeen"))
        line(label, level=level, action=["copy", addr], color="gray",
             tooltip="Offline%s. Copy %s" % (", last seen " + seen if seen else "", addr))


def condition(status):
    """(label, warnings, cut_off, exit_dead): what to call the connection.

    BackendState stays "Running" when Tailscale is on but reaches nothing, and
    the peers' Online is then as old as the last word from the coordination
    server. tailscaled's health warnings are the only sign, and come as text."""
    warnings = [clean(w) for w in status.get("Health") or []]
    said = " ".join(warnings).lower()
    cut_off = "coordination server" in said or "logged out" in said
    exit_dead = "exit node" in said and "not responded" in said
    state = status.get("BackendState", "")
    if state == "Running":
        label = "Can't Reach Tailscale" if cut_off else "Exit Node Not Responding" if exit_dead else "Connected"
    else:
        label = {"NeedsLogin": "Login Required", "Stopped": "Not Connected"}.get(state, state)
    return label, warnings, cut_off, exit_dead


def small(text, **first_line):
    """Small print. A menu is as wide as its longest line, so wrap it."""
    level = first_line.pop("level", 0)
    first, *rest = textwrap.wrap(text, 62, break_long_words=False) or [""]
    line(first, level=level, size=11, **first_line)
    for more in rest:
        line(more, level=level, size=11)


def repair_lines():
    line("No Route to the Internet", sfimage="exclamationmark.triangle.fill", sfcolor="#ff9f0a")
    line("Repair Internet Connection…", action=["repair"], close="true",
         tooltip="Put back this Mac's default route. Asks for an administrator's password.")
    print("---")


def menu():
    lost = lost_route()
    status, problem = read_json("status", "--json")
    if status is None:
        print("| sfimage=exclamationmark.triangle.fill" if lost else "| templateImage=%s" % icon(set()))
        print("---")
        if lost:
            repair_lines()
        line("Tailscale is not answering", sfimage="exclamationmark.triangle.fill")
        line(problem, size=11)
        print("---")
        line("Try Again", refresh="true")
        return

    prefs, _ = read_json("debug", "prefs")
    prefs = prefs or {}
    state = status.get("BackendState", "")
    running = state == "Running"
    me = status.get("Self") or {}
    users = status.get("User") or {}
    peers = list((status.get("Peer") or {}).values())
    current = next((p for p in peers if p.get("ExitNode")), None)
    exit_wanted = bool(prefs.get("ExitNodeID") or prefs.get("ExitNodeIP"))
    label, warnings, cut_off, exit_dead = condition(status)

    # The icon in the menu bar, after the Mac app's: the logo when connected,
    # an arrow across it when all traffic leaves through an exit node (a cross
    # when that node cannot be reached), every dot faint when off.
    # A warning sign when the Mac has lost its route to the internet.
    if lost:
        print("| sfimage=exclamationmark.triangle.fill")
    elif not running:
        print("| templateImage=%s" % icon(set()))
    elif current and current.get("Online") and not (cut_off or exit_dead):
        print("| templateImage=%s" % icon(THROUGH_EXIT_NODE, ARROW))
    elif current or exit_wanted or cut_off:
        print("| templateImage=%s" % icon({(1, 0)}, CROSS, BESIDE_CROSS))
    else:
        print("| templateImage=%s" % icon(LOGO))
    print("---")

    if lost:
        repair_lines()

    # Connection. The Mac app has a switch here. Tailscale Menu draws a real one
    # for switch=; SwiftBar cannot, and shows the picture of one (a click on
    # the line flips it). close=: turning it off asks first, in a dialog.
    if running:
        # Green only when it is true: on but reaching nothing, the switch is grey.
        fine = label == "Connected"
        line(label, action=["down"], image=switch(True, fine), switch="on", close="true",
             **({"track": "#34c759"} if fine else {}))
    elif state == "NeedsLogin":
        line(label, image=switch(False), switch="off")
        line("Log In…", action=["login"])
    else:
        line(label, action=["up"],
             image=switch(False), switch="off")
    for warning in warnings:
        small(warning, sfimage="exclamationmark.triangle.fill", sfcolor="#ff9f0a")

    # Account.
    login = (users.get(str(me.get("UserID"))) or {}).get("LoginName") or ""
    if state != "NeedsLogin":
        known = accounts()
        line(login or (status.get("CurrentTailnet") or {}).get("Name") or "Account")
        for ident, account, is_current in known:
            line(account, level=1, action=None if is_current else ["switch", ident],
                 checked="true" if is_current else "false")
        if known:
            line("---", level=1)
        line("Add Account…", level=1, action=["login"])
        line("Log Out", level=1, action=["logout"])
    if not running:
        print("---")
        line("Admin Console…", href=ADMIN)
        return
    print("---")

    # This device, then the others: mine first, then one submenu per other owner.
    line("This Device: %s (%s)" % (name_of(me), address_of(me)), action=["copy", address_of(me)],
         tooltip="Copy " + address_of(me))
    order = lambda p: (not p.get("Online"), name_of(p).lower())
    devices = [p for p in peers if not p.get("Location")]
    mine = sorted((p for p in devices if p.get("UserID") == me.get("UserID")), key=order)
    line("Network Devices")
    line("My Devices", level=1, size=11)
    for p in mine:
        device(p, 1)
    if not mine:
        line("None", level=1)
    owners = {}
    for p in devices:
        if p.get("UserID") != me.get("UserID"):
            who = users.get(str(p.get("UserID"))) or {}
            owner = "Tagged Devices" if p.get("Tags") else who.get("DisplayName") or who.get("LoginName")
            owners.setdefault(owner or "Unknown User", []).append(p)
    if owners:
        line("---", level=1)
    for owner in sorted(owners, key=str.lower):
        line(owner, level=1)
        for p in sorted(owners[owner], key=order):
            device(p, 2)

    # Exit nodes. While they are blocked, only the one in use (if any) is listed.
    options = [p for p in peers if p.get("ExitNodeOption") and (p.get("ExitNode") or not EXIT_NODE_BUG)]
    own = sorted((p for p in options if not p.get("Location")), key=name_of)
    hosted = [p for p in options if p.get("Location")]  # Mullvad's, if the add-on is bought

    if current:
        loc = current.get("Location") or {}
        where = loc.get("City") or name_of(current)
        line("Exit Node: " + where + ("" if current.get("Online") else " (offline)"))
    elif exit_wanted:
        line("Exit Node: unknown device (offline)")
    else:
        line("Exit Nodes")
    line("None", level=1, action=["exit", ""], checked="true" if not (current or exit_wanted) else "false")
    if EXIT_NODE_BUG:
        line("---", level=1)
        small(EXIT_NODES_BLOCKED, level=1)
        line("About This Bug…", level=1, href=EXIT_NODE_BUG)
    elif not options:
        line("No Exit Nodes Available", level=1)
    # "Suggested exit node: lab.example.ts.net."
    ok, said = (False, "") if EXIT_NODE_BUG else run("exit-node", "suggest")
    best = said.splitlines()[0].split(": ")[-1].strip() if ok and said else ""
    for p in options:
        if best and p.get("DNSName") == best:
            line("Recommended: " + (p.get("Location") or {}).get("City", name_of(p)), level=1,
                 action=["exit", address_of(p)])
    if own:
        line("---", level=1)
        line("Tailnet Exit Nodes", level=1, size=11)
    for p in own:
        line(name_of(p) if p.get("Online") else name_of(p) + " (offline)", level=1, action=["exit", address_of(p)],
             checked="true" if p.get("ExitNode") else "false",
             **({} if p.get("Online") else {"color": "gray"}))
    if hosted:
        line("---", level=1)
        line("Location Based Exit Nodes", level=1, size=11)
        countries = {}
        for p in hosted:
            loc = p["Location"]
            countries.setdefault(loc.get("Country", "?"), {}).setdefault(loc.get("City", "?"), []).append(p)
        for country in sorted(countries):
            cities = countries[country]
            inside = any(p.get("ExitNode") for ps in cities.values() for p in ps)
            line(country, level=1, checked="true" if inside else "false")
            for city in sorted(cities):
                # One line per city: the best of its servers that is up.
                servers = sorted(cities[city], key=lambda p: (not p.get("Online"),
                                 -(p["Location"].get("Priority") or 0), name_of(p)))
                chosen = next((p for p in servers if p.get("ExitNode")), servers[0])
                line(city, level=2, action=["exit", address_of(chosen)],
                     checked="true" if chosen.get("ExitNode") else "false")
    line("---", level=1)
    lan = bool(prefs.get("ExitNodeAllowLANAccess"))
    line("Allow Local Network Access", level=1, action=["set", "exit-node-allow-lan-access", str(not lan).lower()],
         checked=str(lan).lower())
    serving = any(r in ("0.0.0.0/0", "::/0") for r in prefs.get("AdvertiseRoutes") or [])
    line("Run as Exit Node", level=1, action=["set", "advertise-exit-node", str(not serving).lower()],
         checked=str(serving).lower())
    print("---")

    # Settings, as in the Mac app's menu.
    line("Settings")
    for label, flag, on in (
            ("Allow Incoming Connections", "shields-up", not prefs.get("ShieldsUp")),
            ("Use Tailscale DNS Settings", "accept-dns", bool(prefs.get("CorpDNS"))),
            ("Use Tailscale Subnets", "accept-routes", bool(prefs.get("RouteAll")))):
        # "Allow incoming" is the opposite of the shields-up setting.
        turn_on = not on
        value = (not turn_on) if flag == "shields-up" else turn_on
        line(label, level=1, action=["set", flag, str(value).lower()], checked=str(on).lower())
    if os.environ.get("TAILSCALE_MENU"):
        line("Open Tailscale Window…", window="true")
    line("Admin Console…", href=ADMIN)
    line("Tailscale v" + (status.get("Version") or "").split("-")[0], size=11)


# What Tailscale Menu's window shows.

def connection(p):
    """How traffic reaches a machine right now."""
    if not p.get("Online"):
        return ""
    if not p.get("Active"):
        return "Idle"
    if p.get("CurAddr"):
        return "Direct, at " + p["CurAddr"]
    if p.get("Relay"):
        return "Relayed through " + p["Relay"]
    return ""


def data():
    """Print the tailnet as JSON: the connection, and every machine."""
    status, problem = read_json("status", "--json")
    if status is None:
        print(json.dumps({"problem": problem}))
        return
    label, warnings, _, _ = condition(status)
    me = status.get("Self") or {}
    users = status.get("User") or {}
    ok, said = (False, "") if EXIT_NODE_BUG else run("exit-node", "suggest")
    best = said.splitlines()[0].split(": ")[-1].strip() if ok and said else ""

    def describe(p, is_self=False):
        who = users.get(str(p.get("UserID"))) or {}
        loc = p.get("Location") or {}
        return {
            "id": p.get("ID") or p.get("PublicKey") or address_of(p),
            "name": name_of(p) if p.get("DNSName") else "Shared device",
            "dns": (p.get("DNSName") or "").rstrip("."),
            "addresses": p.get("TailscaleIPs") or [],
            "os": p.get("OS") or "",
            "owner": "Tagged Devices" if p.get("Tags") else who.get("DisplayName") or who.get("LoginName") or "",
            "mine": not p.get("Tags") and p.get("UserID") == me.get("UserID"),
            "isSelf": is_self,
            "online": bool(p.get("Online")),
            "lastSeen": "" if p.get("Online") else ago(p.get("LastSeen")),
            "connection": "" if is_self else connection(p),
            "tags": p.get("Tags") or [],
            "expires": (p.get("KeyExpiry") or "")[:10],
            "exitOption": bool(p.get("ExitNodeOption")),
            "exitNode": bool(p.get("ExitNode")),
            "recommended": bool(best) and p.get("DNSName") == best,
            "city": loc.get("City") or "",
            "country": loc.get("Country") or "",
        }

    peers = sorted((status.get("Peer") or {}).values(), key=lambda p: (not p.get("Online"), name_of(p).lower()))
    print(json.dumps({
        "problem": "",
        "label": label,
        "on": status.get("BackendState") == "Running",
        "fine": label == "Connected",
        "warnings": warnings,
        "routeLost": bool(lost_route()),
        "exitsBlocked": EXIT_NODES_BLOCKED if EXIT_NODE_BUG else "",
        "tailnet": (status.get("CurrentTailnet") or {}).get("Name") or "",
        "version": (status.get("Version") or "").split("-")[0],
        "admin": ADMIN,
        "devices": [describe(me, True)] + [describe(p) for p in peers],
    }))


# What a click does.

def dialog(text, buttons=("OK",), default="OK", icon="note"):
    """Show a dialog; return the button pressed, or None if cancelled."""
    script = 'display dialog %s with title "Tailscale" buttons {%s} default button %s with icon %s' % (
        json.dumps(text), ", ".join(json.dumps(b) for b in buttons), json.dumps(default), icon)
    r = subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    return r.stdout.strip().replace("button returned:", "")


def do(*args):
    ok, out = run(*args, timeout=20)
    if not ok:
        dialog("That did not work:\n\n" + (out or "no reason given"), icon="caution")
    return ok


SETTINGS = ("exit-node-allow-lan-access", "advertise-exit-node", "shields-up", "accept-dns", "accept-routes")


LOSES_ROUTE = ("\n\nAn exit node is on. Turning it off, which this does, can cut this Mac off from the internet "
               "(a bug in the Homebrew Tailscale). If it does, you will be asked for a password to repair it.")


def act(action, args):
    leaves_exit_node = (bool(EXIT_NODE_BUG) and action in ("down", "logout", "switch", "exit") and exit_node_on())
    act_on(action, args, LOSES_ROUTE if leaves_exit_node else "")
    if leaves_exit_node:
        time.sleep(1)  # the route goes just after tailscale answers
        if lost_route():
            repair()


def act_on(action, args, caution):
    """Do it. `caution` is what else to say before cutting anything off."""
    if action == "up":
        do("up")
    elif action == "repair":
        repair()
    elif action == "down":
        # Anyone working on this Mac from another machine over Tailscale is cut off by this.
        answer = dialog("Disconnect this Mac from Tailscale?\n\nOther machines will no longer reach it, "
                        "and it will not reach them, until it is connected again here." + caution,
                        buttons=("Cancel", "Disconnect"), default="Cancel", icon="caution")
        if answer == "Disconnect":
            do("down")
    elif action == "login":
        subprocess.Popen([TAILSCALE, "login"])  # opens the sign-in page in the browser
    elif action == "logout":
        answer = dialog("Log this Mac out of Tailscale?\n\nIt leaves the tailnet, and someone has to sign in "
                        "again at this Mac to bring it back." + caution,
                        buttons=("Cancel", "Log Out"), default="Cancel", icon="caution")
        if answer == "Log Out":
            do("logout")
    elif action == "switch" and args:
        if caution and dialog("Switch to another account?" + caution, buttons=("Cancel", "Switch"),
                              default="Cancel", icon="caution") != "Switch":
            return
        do("switch", args[0])
    elif action == "exit":
        if EXIT_NODE_BUG and args and args[0]:
            dialog(EXIT_NODES_BLOCKED + "\n\n" + EXIT_NODE_BUG, icon="caution")
            return
        if caution and dialog("Turn the exit node off?" + caution, buttons=("Cancel", "Turn Off"),
                              default="Cancel", icon="caution") != "Turn Off":
            return
        do("set", "--exit-node=" + (args[0] if args else ""))
    elif action == "set" and len(args) == 2 and args[0] in SETTINGS and args[1] in ("true", "false"):
        if args == ["shields-up", "true"]:
            # Anyone working on this Mac from another machine over Tailscale is cut off by this.
            answer = dialog("Stop allowing incoming connections?\n\nOther machines will no longer reach "
                            "this Mac over Tailscale (screen sharing, ssh) until this is turned back on here.",
                            buttons=("Cancel", "Stop Allowing"), default="Cancel", icon="caution")
            if answer != "Stop Allowing":
                return
        do("set", "--%s=%s" % (args[0], args[1]))
    elif action == "data":
        data()
    elif action == "ping" and args:
        # The window shows what this prints.
        ok, out = run("ping", "--c", "1", "--timeout", "5s", args[0], timeout=10)
        # One ping over a relay also ends "direct connection not established": show the pong.
        said = out.splitlines()
        print(next((row for row in said if row.startswith("pong")), said[-1] if said else "No answer"))
    elif action == "send" and len(args) > 1:
        # Taildrop. The window shows what this prints.
        ok, out = run("file", "cp", *args[1:], args[0] + ":", timeout=600)
        count = len(args) - 1
        print("Sent %d file%s." % (count, "" if count == 1 else "s") if ok
              else "Could not send: " + (out or "no reason given"))
    elif action == "copy" and args:
        subprocess.run(["/usr/bin/pbcopy"], input=args[0], text=True)
        # The Mac app says so in a notification.
        subprocess.run(["/usr/bin/osascript", "-e", 'display notification %s with title "Tailscale"'
                        % json.dumps("Copied %s to the Clipboard." % args[0])])


if __name__ == "__main__":
    if len(sys.argv) > 1:
        act(sys.argv[1], sys.argv[2:])
    else:
        menu()
