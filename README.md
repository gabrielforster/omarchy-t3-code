# T3 Code for Omarchy

An Omarchy bar widget for local T3 Code activity and optional cross-machine thread tracking. Left-click **T3** for threads, right-click for devices, or use the tabs. Scroll through the list and click a thread to open it in T3 Code.

![T3 Code popup with fictional threads from paired machines](preview.png)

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

By default, counts cover threads on this host. Settled, archived and deleted threads are excluded. Pending requests take priority over run status. A thread with both an approval and a question stays in Pending until the approval is resolved. Rolled-back runs are ignored. Device rows describe sessions, so one physical device may have multiple entries. Bot sessions and the monitor itself are hidden.

### Desktop notifications

Open **Threads → Notifications** to change alerts or send a test. Omarchy saves these switches in the widget’s bar settings. **Replies, approvals and problems** is on by default. It covers requests for input or approval, waiting, failed and interrupted runs. **Thread completed** and **Notify when work stops** are optional. The latter fires when the observed working count reaches zero, including pauses for input. A thread alert takes precedence over a simultaneous stop alert.

Alerts show thread and project titles, plus the machine when paired. These can appear in desktop notification history. Use **Open thread** to jump to T3 Code when notification actions and the T3 handler are available. More than three changes in one poll produce one summary. The first snapshot for each host and changes of machine filter establish a baseline silently. Missing peers do not trigger stop alerts.

Alerts follow the selected machine filter. Polling sees up to 20 recent threads per status per host. Changes between polls or outside that window can be missed. Older peers may not distinguish consecutive requests on the same run.

### Pair machines (optional)

Both machines need the widget running, Tailscale with a Linux `tailscale0` interface and IPv4, and permission to reach each other on TCP 47383. No SSH or T3 access token is needed. Only pair machines you trust. **Any process on a paired machine can request counts, recent thread and project titles, status, timestamps, machine icon and thread links.** Device sessions stay local. Tailscale encrypts the traffic. The widget checks the peer’s Tailscale node ID on each request and the expected T3 environment ID on the response.

1. On each machine, find its Tailscale host name with `tailscale status --json | jq -r .Self.HostName` and its T3 environment ID with `cat "${T3CODE_HOME:-$HOME/.t3}/userdata/environment-id"`.
2. On each machine run the command below using the **other** machine’s values. Repeat for up to eight peers.

   ```sh
   cd ~/.config/omarchy/plugins/io.github.gabrielforster.t3-code
   python3 -B machines.py pair OTHER_HOST OTHER_ENVIRONMENT_ID
   ```

3. Reopen the popup on both machines. **All machines** merges the latest 20 rows per status across reachable hosts. Counts include all matching threads. A warning identifies unavailable hosts. Opening a remote thread requires that environment to be linked in the local T3 app.

**This machine** limits the bar and popup to local activity until you switch back or reload the shell. It keeps sharing enabled. To stop sharing, remove `~/.config/omarchy-t3-code/peers.json` (under `$XDG_CONFIG_HOME` if set) and reopen the popup. To revoke one peer, remove its entry on both sides. With no pairing file the widget starts no listener.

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

The helper opens `~/.t3/userdata/statev2.sqlite` in read-only mode and reads the environment ID for links. It respects `T3CODE_HOME` in the shell environment. It checks threads every 15 seconds when idle and every 5 seconds while working or open. Opening Threads or enabling per-thread notifications fetches up to 20 rows per status from SQLite and each selected peer, including during background polling for alerts. Otherwise the widget requests counts only. Device queries only run while viewing Devices. T3 server connections stay local. Optional peer connections exchange thread snapshots in memory. Thread titles and device labels are displayed as plain text.

T3's internal schema can change. A question mark on the bar means the thread snapshot is unavailable. Check that the data directory is correct and that T3 has initialized its database. The following diagnostics print local display data, which may include private titles.

```sh
bash check.sh
python3 tracker.py details
python3 tracker.py devices
```

## Development

```sh
python3 -m unittest -v
node --test *.test.mjs
omarchy plugin validate .
omarchy agent look plugin .
```

English and Brazilian Portuguese are included. Other locales fall back to English.

## License

[MIT License](LICENSE) © 2026 Gabriel Rocha.
