#!/usr/bin/python3
# <swiftbar.title>Tailscale</swiftbar.title>
# <swiftbar.desc>A menu for the Homebrew (command-line) Tailscale: connect, exit node, machines.</swiftbar.desc>
# <swiftbar.hideAbout>true</swiftbar.hideAbout>
# <swiftbar.hideRunInTerminal>true</swiftbar.hideRunInTerminal>
# <swiftbar.hideDisablePlugin>true</swiftbar.hideDisablePlugin>
# <swiftbar.hideSwiftBar>true</swiftbar.hideSwiftBar>
"""SwiftBar plugin for the Homebrew Tailscale, which has no menu of its own.

SwiftBar runs this file every 10 seconds (the "10s" in its name) and draws
what it prints. A click on a menu line runs this same file with an action
as its arguments (see ACTIONS at the bottom).

It only calls the `tailscale` command. Changing settings works without
sudo because tailscaled lets members of the Mac's admin group do so.
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

TAILSCALE = "/opt/homebrew/bin/tailscale"
ME = os.path.realpath(__file__)
ADMIN = "https://login.tailscale.com/admin/machines"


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
    parts += ['%s="%s"' % (k, v) for k, v in params.items()]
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


def menu():
    status, problem = read_json("status", "--json")
    if status is None:
        print("| sfimage=network.slash sfcolor=red")
        print("---")
        line("Tailscale is not answering")
        line(problem, size=11)
        print("---")
        line("Try again", refresh="true")
        return

    prefs, _ = read_json("debug", "prefs")
    prefs = prefs or {}
    state = status.get("BackendState", "")
    running = state == "Running"
    me = status.get("Self") or {}
    peers = list((status.get("Peer") or {}).values())
    current = next((p for p in peers if p.get("ExitNode")), None)
    exit_wanted = bool(prefs.get("ExitNodeID") or prefs.get("ExitNodeIP"))

    # The icon in the menu bar.
    if not running:
        print("| sfimage=network.slash")
    elif current or exit_wanted:
        print("| sfimage=network.badge.shield.half.filled sfcolor=#3b82f6")
    else:
        print("| sfimage=network")
    print("---")

    # Connection.
    if running:
        line("Connected as %s  (%s)" % (name_of(me), address_of(me)))
        line("Disconnect…", action=["down"])
    elif state == "NeedsLogin":
        line("Not signed in")
        line("Sign in…", action=["login"])
    else:
        line("Disconnected" if state == "Stopped" else "Tailscale: " + state)
        line("Connect", action=["up"])
    if not running:
        print("---")
        line("Admin console", href=ADMIN)
        return
    print("---")

    # Exit node.
    options = [p for p in peers if p.get("ExitNodeOption")]
    own = sorted((p for p in options if not p.get("Location")), key=name_of)
    hosted = [p for p in options if p.get("Location")]  # Mullvad's, if the add-on is bought

    if current:
        where = name_of(current)
        loc = current.get("Location") or {}
        if loc:
            where = "%s, %s (%s)" % (loc.get("City", "?"), loc.get("Country", "?"), where)
        line("Exit node: " + where + ("" if current.get("Online") else "  (offline!)"))
    elif exit_wanted:
        line("Exit node: set, but that machine is gone", color="red")
    else:
        line("Exit node: none")

    line("None", level=1, action=["exit", ""], checked="true" if not (current or exit_wanted) else "false")
    for p in own:
        label = name_of(p) + ("" if p.get("Online") else "  (offline)")
        line(label, level=1, action=["exit", address_of(p)],
             checked="true" if p.get("ExitNode") else "false")
    if hosted:
        line("---", level=1)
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
    if not options:
        line("No machine offers to be an exit node", level=1)

    if current or exit_wanted:
        lan = bool(prefs.get("ExitNodeAllowLANAccess"))
        line("Reach the local network too", action=["lan", "false" if lan else "true"],
             checked="true" if lan else "false")
    print("---")

    # Machines. A click copies the address.
    mine = [p for p in peers if not p.get("Location")]
    mine.sort(key=lambda p: (not p.get("Online"), name_of(p).lower()))
    up = sum(1 for p in mine if p.get("Online"))
    line("Machines: %d of %d online" % (up, len(mine)))
    for p in mine:
        addr = address_of(p)
        shared = not p.get("DNSName")
        label = ("shared device" if shared else name_of(p)) + "   " + addr
        if p.get("Online"):
            line("● " + label, level=1, action=["copy", addr])
        else:
            seen = ago(p.get("LastSeen"))
            line("○ " + label + ("   " + seen if seen else ""), level=1,
                 action=["copy", addr], color="gray")
    print("---")
    line("Admin console", href=ADMIN)
    line("Refresh", refresh="true")
    line("Tailscale " + (status.get("Version") or "").split("-")[0], size=11)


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


def act(action, args):
    if action == "up":
        do("up")
    elif action == "down":
        # Anyone working on this Mac from another machine over Tailscale is cut off by this.
        answer = dialog("Disconnect this Mac from Tailscale?\n\nOther machines will no longer reach it, "
                        "and it will not reach them, until it is connected again here.",
                        buttons=("Cancel", "Disconnect"), default="Cancel", icon="caution")
        if answer == "Disconnect":
            do("down")
    elif action == "login":
        subprocess.Popen([TAILSCALE, "login"])  # opens the sign-in page in the browser
    elif action == "exit":
        do("set", "--exit-node=" + (args[0] if args else ""))
    elif action == "lan":
        do("set", "--exit-node-allow-lan-access=" + ("true" if args and args[0] == "true" else "false"))
    elif action == "copy" and args:
        subprocess.run(["/usr/bin/pbcopy"], input=args[0], text=True)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        act(sys.argv[1], sys.argv[2:])
    else:
        menu()
