# Tailscale menu

Josh's Mac mini runs the Homebrew Tailscale (so it joins the tailnet at boot, before
anyone logs in), which has no menu bar icon. This is one for it, made to look
and work like the Mac app's menu.

- `TailscaleMenu.swift`: Tailscale Menu, a small menu bar app. Every 10 seconds
  it runs the script below and shows the menu the script prints. It is its own
  app, not a [SwiftBar](https://swiftbar.app) plugin, because the Mac app's
  Connected line is a real switch and SwiftBar can only draw text and pictures.
- `tailscale.10s.py`: prints the menu, in SwiftBar's format; a click
  runs it again with an action (`up`, `down`, `exit ADDRESS`, `set FLAG true|false`,
  `copy ADDRESS`, `switch ID`, `login`, `logout`). It only calls
  `/opt/homebrew/bin/tailscale`, without sudo (tailscaled accepts changes from
  the Mac's admin group).
- The menu follows the Mac app's: Connected, with a switch, the
  account, This Device, Network Devices (mine, then a submenu per other owner;
  a click copies the address), Exit Nodes (with the recommended one, Allow Local
  Network Access and Run as Exit Node), Settings (incoming connections, DNS, subnets), Admin Console.
- The icon is drawn after the Mac app's: Tailscale's nine dots, as the logo
  when connected, with an arrow across them while an exit node is in use (a
  cross if that node cannot be reached), and all faint when off.
- Labels are the Mac app's own (read from Tailscale.app 1.106.4's strings).
  Copying an address posts "Copied … to the Clipboard." as the app does.
- Unlike the Mac app, it asks before the three things that cut this Mac off
  from someone working on it remotely: disconnecting, logging out, and
  refusing incoming connections.

## Install

    ./install.sh

It builds the app (needs Xcode's `swiftc`), puts it in `~/Applications`, and
adds a login entry (`~/Library/LaunchAgents/local.tailscale-menu.plist`). Run
it again after changing either file; `./install.sh uninstall` removes it.
`TailscaleMenu --dump tailscale.10s.py` prints the menu without showing it.

The script still works as a SwiftBar plugin (link it into SwiftBar's plugin
folder); there the switch is a picture, and a click on the line flips it.

Not checked: the Mullvad part of the exit-node menu (no such nodes on the
tailnet to test with), and switching between accounts (only one is signed in).
