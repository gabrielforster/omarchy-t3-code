// Local T3 auth-access stream. Emit only the fields the widget displays.
import { execFileSync } from "node:child_process"
import { readFileSync } from "node:fs"
import { homedir } from "node:os"
import { join } from "node:path"
import { createInterface } from "node:readline"
import { setTimeout as delay } from "node:timers/promises"

const base = process.env.T3CODE_HOME || join(homedir(), ".t3")
const ttl = 10 * 60_000
let credential

function bearer() {
  if (!credential || Date.now() >= credential.renewAt) {
    const token = execFileSync("t3", [
      "auth", "session", "issue", "--base-dir", base, "--scope", "access:read",
      "--ttl", "10m", "--label", "Omarchy device monitor", "--token-only"
    ], { encoding: "utf8", timeout: 8000, stdio: ["ignore", "pipe", "ignore"] }).trim()
    credential = { token, renewAt: Date.now() + ttl - 30_000 }
  }
  return credential
}

export function localOrigin(origin) {
  if (!/^http:\/\/(127\.0\.0\.1|\[::1\]|localhost):\d+$/.test(origin))
    throw new Error("Expected local T3 server")
  return origin.replace("localhost", "127.0.0.1")
}

async function endpoint(signal) {
  const runtime = JSON.parse(readFileSync(join(base, "userdata/server-runtime.json"), "utf8"))
  const origin = localOrigin(runtime.origin)
  const { token } = bearer()
  const response = await fetch(origin + "/api/auth/websocket-ticket/rpc", {
    method: "POST", headers: { Authorization: "Bearer " + token }, redirect: "error",
    signal: AbortSignal.any([signal, AbortSignal.timeout(5000)])
  })
  if (!response.ok) throw new Error("Ticket unavailable")
  const { ticket } = await response.json()
  if (!ticket) throw new Error("Missing ticket")
  const url = new URL("/ws", origin)
  url.protocol = "ws:"
  url.searchParams.set("orchestrationProtocol", "2")
  url.searchParams.set("wsTicket", ticket)
  return url
}

const clean = value => typeof value === "string" ? value.slice(0, 160).replace(/\s+/g, " ").trim() : ""

function row(client = {}, time) {
  return {
    title: clean(client.label) || clean(client.deviceType) || "T3 Code",
    detail: [clean(client.os), clean(client.browser)].filter(Boolean).join(" · "),
    icon: clean(client.deviceType) || "unknown",
    at: Math.floor(Date.parse(time) / 1000) || null
  }
}

export class Presence {
  sessions = new Map()
  trusted = []
  ready = false

  update({ version, type, payload }) {
    if (version !== 1) throw new Error("Unsupported access event")
    if (type === "snapshot") {
      if (payload.clientSessions.length > 1000 || payload.connectDevices?.length > 1000)
        throw new Error("Oversized access snapshot")
      this.sessions.clear()
      for (const session of payload.clientSessions) this.upsert(session)
      this.trusted = (payload.connectDevices ?? []).map(device => ({
        key: device.proofKeyThumbprint, display: row(device.client, device.approvedAt)
      }))
      this.ready = true
    } else if (type === "clientUpserted") {
      this.upsert(payload)
    } else if (type === "clientRemoved") {
      this.sessions.delete(payload.sessionId)
    }
  }

  upsert(session) {
    if (session.current || session.client?.deviceType === "bot") {
      this.sessions.delete(session.sessionId)
      return
    }
    if (this.sessions.size >= 1000 && !this.sessions.has(session.sessionId))
      throw new Error("Too many sessions")
    const display = row(session.client, session.lastConnectedAt)
    if (session.subject === "desktop-bootstrap") display.icon = "host"
    this.sessions.set(session.sessionId, {
      key: session.proofKeyThumbprint, connected: session.connected === true,
      display
    })
  }

  view() {
    const groups = { connected: [], offline: [], trusted: [] }
    const keys = new Set()
    for (const { key, connected, display } of this.sessions.values()) {
      if (key) keys.add(key)
      groups[connected ? "connected" : "offline"].push(display)
    }
    for (const { key, display } of this.trusted)
      if (!keys.has(key)) groups.trusted.push(display)
    for (const group of Object.values(groups)) group.sort((a, b) => b.at - a.at)
    return groups
  }
}

export async function subscribe(signal, publish) {
  const url = await endpoint(signal)
  signal.throwIfAborted()
  const socket = new WebSocket(url)
  socket.binaryType = "arraybuffer"
  const presence = new Presence()
  await new Promise(resolve => {
    let lastFrame = Date.now()
    const heartbeat = setInterval(() => {
      if (Date.now() - lastFrame > 15_000 || Date.now() >= credential.renewAt) finish()
      else if (socket.readyState === WebSocket.OPEN) socket.send('{"_tag":"Ping"}')
    }, 5000)
    const initial = setTimeout(finish, 8000)
    function finish() {
      clearInterval(heartbeat)
      clearTimeout(initial)
      signal.removeEventListener("abort", finish)
      socket.onmessage = socket.onclose = socket.onerror = socket.onopen = null
      socket.close()
      resolve()
    }
    signal.addEventListener("abort", finish, { once: true })
    socket.onclose = socket.onerror = finish
    socket.onopen = () => socket.send(JSON.stringify({
      _tag: "Request", id: "1", tag: "subscribeAuthAccess", payload: {}, headers: []
    }))
    socket.onmessage = ({ data }) => {
      try {
        if ((data.byteLength ?? data.length) > 4_000_000) return finish()
        const message = JSON.parse(typeof data === "string" ? data : new TextDecoder().decode(data))
        lastFrame = Date.now()
        if (message._tag === "Pong") return
        if (message._tag !== "Chunk" || message.requestId !== "1") return finish()
        for (const event of message.values) presence.update(event)
        socket.send(JSON.stringify({ _tag: "Ack", requestId: "1" }))
        if (presence.ready) {
          clearTimeout(initial)
          publish(presence.view())
        }
      } catch { finish() }
    }
  })
}

async function watch(signal) {
  let retry = 1000
  while (!signal.aborted) {
    try {
      await subscribe(signal, groups => {
        retry = 1000
        console.log(JSON.stringify(groups))
      })
    } catch { /* Never log credentials, access events or ticket URLs. */ }
    if (signal.aborted) return
    console.log("null")
    await delay(retry, undefined, { signal }).catch(() => {})
    retry = Math.min(retry * 2, 30_000)
  }
}

if (import.meta.main) {
  // Keep the short-lived credential in memory across popup opens. Closing
  // the tab cancels the socket and any outstanding connection attempt.
  let controller, idle
  const commands = createInterface({ input: process.stdin })
  commands.on("line", command => {
    clearTimeout(idle)
    controller?.abort()
    if (command === "open") {
      controller = new AbortController()
      watch(controller.signal)
    } else {
      idle = setTimeout(() => process.exit(0), Math.max(0, (credential?.renewAt ?? Date.now()) - Date.now()))
    }
  })
  commands.on("close", () => process.exit(0))
}
