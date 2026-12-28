# Tailscale menu

Josh's Mac mini runs the Homebrew Tailscale (so it joins the tailnet at boot, before
anyone logs in), which has no menu bar icon. This is one for it, drawn by
[SwiftBar](https://swiftbar.app).

- `tailscale.10s.py`: the plugin. SwiftBar runs it every 10 seconds; a click
  runs it again with an action (`up`, `down`, `exit ADDRESS`, `lan true|false`,
  `copy ADDRESS`). It only calls `/opt/homebrew/bin/tailscale`, without sudo
  (tailscaled accepts changes from the Mac's admin group).
- Menu: connect / disconnect (asks first), exit node (own machines; Mullvad's
  servers by country and city if the add-on is ever bought), machines with a
  click to copy the address.

## Install

    brew install --cask swiftbar
    P="$HOME/Library/Application Support/SwiftBar/Plugins"
    mkdir -p "$P" && ln -sfn "$PWD/tailscale.10s.py" "$P/"
    defaults write com.ameba.SwiftBar PluginDirectory -string "$P"
    open -a SwiftBar

SwiftBar is in the Mac's login items (System Settings > General > Login Items).

Not checked: the Mullvad part of the exit-node menu (no such nodes on the
tailnet to test with).
