# Computer Use

Let Claude Code or Codex drive one window on your Omarchy desktop, where you can see it and stop it.

It is a small local MCP server plus a bar switch.
The agent picks one window, gets a screenshot, and clicks or types in it.
A blue frame and a STOP badge sit on that screen the whole time.
No network listener, no cloud vision API, nothing uploaded.

## The bar switch

- Mouse icon: control is allowed. It lights up while an agent is in control.
- Crossed-out mouse: stopped. No agent can start until you allow it again.
- Left-click: stop or allow.
- Right-click: switch between Eco and Full.
- Green dot: Eco mode is on.

**Eco** (default) sends small JPEG screenshots (960 px wide), so each step costs fewer tokens.
**Full** sends full-size PNG screenshots.

## Safety rules built in

- Stop is sticky. Once stopped, only you can allow it again (bar icon or `computer-use resume`).
  An agent cannot undo it.
- Stopping cancels the click or keypress in flight and ends the session.
- One agent at a time, one window at a time.
- Every action needs a fresh screenshot of that window, used once, valid 45 seconds.
- If focus moves to another window, the window moves, or the frame disappears, input is blocked.
- Sessions end after 5 idle minutes.
- Desktop-wide shortcuts (Super, Ctrl+Alt+F-keys, Alt+F4, Alt+Tab) are refused.
- It never closes your apps.
- Every begin, action and end is logged to `~/.local/state/computer-use/actions.jsonl` (text length only, never the typed text).

## Needs

- Omarchy 4.5 or newer (Hyprland, Quickshell)
- `grim`, `wtype`, `ydotool`, `uv`

```sh
sudo pacman -S --needed grim wtype ydotool uv
systemctl --user enable --now ydotool
```

`ydotool` needs write access to `/dev/uinput`.
Its package rule gives that to the `input` group.
If clicks fail, run `sudo usermod -aG input $USER` and log in again.

## Install

```sh
omarchy plugin add https://github.com/Phoenix-Rysing/computer-use --enable
uv tool install ~/.config/omarchy/plugins/io.github.phoenix-rysing.computer-use
computer-use doctor
```

1. The first line puts the switch in your bar.
2. The second installs the `computer-use` command in `~/.local/bin`.
3. `doctor` prints a check of every tool it needs and exits 1 if one is missing.

Then tell your agent about it.

**Claude Code:**

```sh
claude mcp add --scope user computer-use -- ~/.local/bin/computer-use serve Claude
```

**Codex**, in `~/.codex/config.toml` (use your full home path):

```toml
[mcp_servers.computer-use]
command = "/home/you/.local/bin/computer-use"
args = ["serve", "Codex"]
```

Optional: a keyboard stop, in `~/.config/hypr/bindings.lua`:

```lua
o.bind("SUPER + CTRL + ESCAPE", "Stop AI computer control", "~/.local/bin/computer-use stop")
```

## Use

Ask your agent to do something in a window, for example "fill in this form in the open Firefox window".
It goes through these tools:

| Tool | What it does |
| --- | --- |
| `desktop_status` | Lists windows, mode and stop state. Moves nothing. |
| `desktop_begin` | Takes one window, shows the frame, focuses it. |
| `desktop_observe` | Screenshot of that window plus a one-use snapshot id. |
| `desktop_step` | One click, type or key, then a fresh screenshot. |
| `desktop_action` | One click, type or key, no screenshot. |
| `desktop_share` | Saves a full-size screenshot for you to look at. |
| `desktop_end` | Lets go and removes the frame. |

Clicks are left, right or middle. Typing is up to 256 printable characters per step.
Scrolling and dragging are not in this version. Rotated monitors are not supported.

Want to try it safely first? Open the test window and ask the agent to type in it and press its button:

```sh
qs -p ~/.config/omarchy/plugins/io.github.phoenix-rysing.computer-use/demo.qml
```

From a terminal:

```sh
computer-use stop      # stop now (sticky)
computer-use resume    # allow the next session; starts nothing
computer-use doctor    # tool check
```

`desktop_share` saves the screenshot locally and works without Review Queue.
To also queue the screenshot, install [Review Queue](https://github.com/Phoenix-Rysing/review-queue)
and put its `rq` executable on `PATH`. The `python-rq` package provides a different
command with the same name.

## Where things live

| Path | What |
| --- | --- |
| `~/.local/state/computer-use/` | `STOPPED` flag, `mode`, `actions.jsonl`, shared screenshots in `media/` |
| `$XDG_RUNTIME_DIR/computer-use/` | Controller lock and the frame's heartbeat |

`XDG_STATE_HOME` moves the first one.

## Update

```sh
omarchy plugin update io.github.phoenix-rysing.computer-use
uv tool install --reinstall ~/.config/omarchy/plugins/io.github.phoenix-rysing.computer-use
```

## Remove

```sh
claude mcp remove --scope user computer-use
omarchy plugin remove io.github.phoenix-rysing.computer-use
uv tool uninstall omarchy-computer-use
rm -rf ~/.local/state/computer-use
```

Also delete the `[mcp_servers.computer-use]` block from `~/.codex/config.toml` and the stop key if you added them.
The last line deletes the action log and shared screenshots. Skip it to keep them.

## Tests

```sh
uv run pytest -q
```

## License

MIT. See `LICENSE`.
