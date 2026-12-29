# Tailscale Menu

A menu bar menu for the Homebrew (command-line) Tailscale on macOS, made to
look and work like the Tailscale Mac app's menu.

![The menu: a Connected switch, the account, This Device, Network Devices, Exit Nodes, Settings, Admin Console](screenshot.png)

The Homebrew Tailscale runs `tailscaled` as a system service, so a Mac joins
the tailnet at boot, before anyone logs in. That suits a headless or shared
machine, but it has no menu bar icon. This is one for it.

Not affiliated with or endorsed by Tailscale.

## What it does

- **Connected**, with a switch: on, off, or log in. The switch is green only
  when Tailscale is really connected. If it is on but cannot reach the
  coordination server, or the exit node has stopped responding, the line says
  so, and Tailscale's own health warnings are listed under it.
- **Account**: switch between accounts, add one, log out.
- **This Device** and **Network Devices**: your own machines first, then a
  submenu per other owner. Offline ones are grey, with when they were last
  seen. A click copies the address.
- **Exit Nodes**: pick one (with the recommended one), Allow Local Network
  Access, Run as Exit Node.
- **Settings**: incoming connections, DNS, subnets.
- **Open Tailscale Window…**: a window, after the Mac app's, for looking
  through the tailnet (below).
- **Admin Console**.
- The icon is Tailscale's nine dots: the logo when connected, an arrow across
  them while an exit node is in use (a cross if it cannot be reached), and all
  faint when off.
- Unlike the Mac app, it asks before the three things that can cut the Mac off
  from someone working on it remotely: disconnecting, logging out, and refusing
  incoming connections.

## The window

![The window: Devices and Exit Nodes in a sidebar, a searchable list of machines, and the selected machine's details](window.png)

- **Devices**: every machine you can reach, searchable by name, address,
  owner, OS or tag. Selecting one shows its addresses and MagicDNS name (each
  with a copy button), owner, OS, how traffic reaches it right now (direct or
  relayed), tags and key expiry.
- **Ping** a machine, or **send it files** with Taildrop: the Send File…
  button, or drop files on its details.
- **Exit Nodes**: searchable, with the recommended one marked. The play button
  sends all traffic through a node; stop ends that.
- The foot of the sidebar shows the connection and any of Tailscale's health
  warnings.

The Mac app's mini player and its debug window are not here.

## Requirements

- macOS 14 or later. Written and tested on Apple silicon. It should work on
  an Intel Mac too (it looks for `tailscale` in both `/opt/homebrew/bin` and
  `/usr/local/bin`), but that has not been tested.
- Tailscale from Homebrew, running as a service:

      brew install tailscale
      sudo brew services start tailscale

- An account in the Mac's admin group. The menu calls `tailscale` without
  sudo, which `tailscaled` accepts from admins.
- Xcode or its command line tools (`xcode-select --install`), for `swiftc` and
  `/usr/bin/python3`.

## Install

    git clone https://github.com/joshontheweb/tailscale-ui.git
    cd tailscale-ui
    ./install.sh

It builds the app, puts it in `~/Applications`, and adds a login entry
(`~/Library/LaunchAgents/local.tailscale-menu.plist`) so it starts at login.
Run it again after changing either source file. `./install.sh uninstall`
removes the app and its login entry.

## How it works

- `tailscale.10s.py` prints the menu as text, in
  [SwiftBar](https://swiftbar.app)'s plugin format. A click on a line runs the
  script again with an action (`up`, `down`, `exit ADDRESS`,
  `set FLAG true|false`, `copy ADDRESS`, `switch ID`, `login`, `logout`). It
  only ever calls the `tailscale` command.
- `TailscaleMenu.swift` is a small menu bar app that runs the script every 10
  seconds and draws what it prints. It exists because SwiftBar can only put
  text and pictures in a menu, and the Connected line should be a switch that
  flips in place.
- The window draws what `tailscale.10s.py data` prints (the tailnet as JSON),
  and its buttons run the script's actions too (`ping ADDRESS`,
  `send ADDRESS FILE…`).
- `TailscaleMenu --dump tailscale.10s.py` prints the menu it would show and
  exits, for checking a change without opening the menu.

The script also works as a plain SwiftBar plugin: link it into SwiftBar's
plugin folder. There the switch is a picture, and a click on the line flips it.

## Not tested

- The Mullvad part of the exit-node menu (needs the Mullvad add-on).
- Switching between accounts (written against one signed-in account).
- Sending files with Taildrop from the window.
- Intel Macs: nothing in it is specific to Apple silicon, but it has not been run on one.

Menu labels follow the Tailscale Mac app, version 1.106.4.

## Licence

MIT. See [LICENSE](LICENSE).
