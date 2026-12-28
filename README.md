# T3 Code for Omarchy

An Omarchy bar widget for the local T3 Code host. Left-click **T3** for threads, right-click for devices, or use the tabs. Scroll through the list and click a thread to open it in T3 Code.

![T3 Code popup with fictional input, pending, working and completed threads](preview.png)

The preview uses fictional data. This is an independent community plugin.

> **AI disclosure** — Most of this plugin’s code was generated with OpenAI Codex.

## Install

Use Omarchy with Quickshell plugin support and a local T3 Code installation with the v2 database. Thread tracking requires Python 3 with SQLite 3.38 or newer. Live device status also requires Node.js 24.2 or newer and the `t3` CLI. No npm packages are needed.

Omarchy plugins run with your user permissions. Review the code and [device access behavior](#device-status) before installing.

```sh
omarchy plugin add https://github.com/gabrielforster/omarchy-t3-code --enable
```

Choose a bar section when prompted. Start T3 Code once to initialize its local database. The widget checks dependencies on startup and when you open the popup. It uses the shell’s PATH and never installs packages or requests administrator privileges.

| If missing | What still works |
| --- | --- |
| Python 3 with SQLite 3.38+ | Live sessions are available with Node and the T3 CLI. Threads show a setup hint. |
| Node.js 24.2+ or the `t3` CLI | Threads and saved sessions remain available with Python. Devices shows which tool is missing. |
| `notify-send`, `gtk-launch` or the T3 desktop handler | The corresponding notification switch, launcher or thread links are disabled or hidden. |

Reopen the popup after installing dependencies. If you changed PATH, make sure the running Omarchy shell has received the new environment.

## Update or remove

To remove the plugin, run `omarchy plugin remove io.github.gabrielforster.t3-code`. Your T3 data stays in place.

Update a Git-managed install with `omarchy plugin update io.github.gabrielforster.t3-code`. If the old layout remains cached, run `omarchy restart shell` after unlocking your desktop. If you already installed a local copy with `./install.sh`, keep using that script to update it or remove the local copy before adding the Git version.

## Using the widget

The bar separates input (indigo), pending (amber), failed (red) and working (blue) counts. The T3 dot shows the highest priority state and turns green when only completed threads remain. Hover for the summary, which includes failures in the pending total.

| Section | What it includes |
| --- | --- |
| Input | Threads waiting for your reply. Click a row to answer in T3 Code. |
| Pending | Approvals, waiting, interrupted, failed, cancelled and idle threads. Each row shows the reason. |
| Working | Queued, preparing, starting and running work. |
| Done | Threads whose latest run completed. |
| Devices | Connected sessions in green, offline sessions with their last connection times, and trusted devices without a session. |

Each status has its own scrollbar. Scroll over a list or drag its thumb to see the 20 most recent threads in that status. The section heading and bar count every matching thread, including failures outside the visible list. Open T3 Code to browse older threads.

Counts cover threads on this host. Settled, archived and deleted threads are excluded. Pending requests take priority over run status. A thread with both an approval and a question stays in Pending until the approval is resolved. Rolled-back runs are ignored. Device rows describe sessions, so one physical device may have multiple entries. Bot sessions and the monitor itself are hidden.

**Notify when work stops** sends a desktop notification when the observed working count drops to zero, including when work pauses for input. The switch applies to this bar instance until the shell reloads. Runs that start and finish between checks can be missed.

### Device status

The local desktop uses the icon selected in T3’s environment settings. With automatic detection it uses the machine type from the local T3 descriptor. Reopen Devices to pick up a change. Other clients use their reported phone, tablet, desktop or unknown type because the access stream does not carry remote environment icon preferences. The widget draws the corresponding symbols with Omarchy’s icon font.

Opening Devices starts a local WebSocket subscription to T3’s `subscribeAuthAccess` stream. The **Live** count updates as devices connect and disconnect. Closing the popup or switching to Threads closes the socket. If the stream fails, the widget labels the saved sessions as historical and retries automatically. It never infers presence from the last connection time.

The helper uses `t3 auth session issue --scope access:read --ttl 10m`. T3 may show this short-lived session as **Omarchy device monitor**. The bearer token stays in helper memory for reuse and is exchanged for a WebSocket ticket over loopback. Only display fields go to Quickshell. The helper exits after ten minutes idle. No device is revoked or disconnected by the plugin.

Tested with T3 nightly 0.1.19-nightly.20261227.6872. The [CLI](https://github.com/pingdotgg/t3code/blob/main/apps/server/src/cli/auth.ts) creates its own auth runtime. The [session store](https://github.com/pingdotgg/t3code/blob/main/apps/server/src/auth/SessionStore.ts) tracks connections in a process-local map, so the widget uses the running server’s [access events](https://github.com/pingdotgg/t3code/blob/main/packages/contracts/src/auth.ts).

## Local development install

Use Omarchy with Quickshell plugin support and T3 Code with the v2 local database. Opening threads uses the desktop app's registered `t3code://` handler. The launcher uses `gtk-launch t3code` and notifications use `notify-send`.

```sh
./install.sh
```

The installer copies the runtime files into the user plugin directory and adds the widget to the right section. To position a new installation next to Agents, use `./install.sh --after omarchy.agents`. Re-running the installer preserves the existing position.

```sh
omarchy plugin disable io.github.gabrielforster.t3-code
omarchy plugin enable io.github.gabrielforster.t3-code
omarchy plugin remove io.github.gabrielforster.t3-code
```

## Data and troubleshooting

The helper opens `~/.t3/userdata/statev2.sqlite` in read-only mode and reads the environment ID for links. It respects `T3CODE_HOME` in the shell environment. It checks threads every 15 seconds when idle and every 5 seconds while working or open. While the popup is closed or showing Devices, the thread query returns counts only. Opening Threads fetches up to 20 rows per status from SQLite. Device queries only run while viewing Devices. The plugin only connects to the local T3 server and stores no snapshots on disk. Thread titles and device labels are displayed as plain text.

T3's internal schema can change. A question mark on the bar means the thread snapshot is unavailable. Check that the data directory is correct and that T3 has initialized its database. The following diagnostics print local display data, which may include private titles.

```sh
bash check.sh
python3 tracker.py details
python3 tracker.py devices
```

## Development

```sh
python3 -m unittest -v
node --test presence.test.mjs
omarchy plugin validate .
omarchy agent look plugin .
```

English and Brazilian Portuguese are included. Other locales fall back to English.

## License

[MIT License](LICENSE) © 2026 Gabriel Rocha.
