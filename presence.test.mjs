import test from "node:test"
import assert from "node:assert/strict"
import { spawnSync } from "node:child_process"
import { localOrigin, Presence } from "./presence.mjs"

const phone = {
  sessionId: "private-session", proofKeyThumbprint: "private-key",
  client: { label: "Phone", os: "iOS", deviceType: "mobile", ipAddress: "private-ip" },
  lastConnectedAt: "2026-12-01T12:00:00Z", connected: true
}
const event = (type, payload) => ({ version: 1, type, payload })

test("snapshot filters the monitor and bots, strips sensitive fields and merges trust", () => {
  const p = new Presence()
  p.update(event("snapshot", {
    clientSessions: [phone, { sessionId: "self", current: true },
                     { sessionId: "bot", client: { deviceType: "bot" } }],
    pairingLinks: [{ code: "private-code" }],
    connectDevices: [{ proofKeyThumbprint: phone.proofKeyThumbprint, client: phone.client },
                     { proofKeyThumbprint: "other", client: { label: "Laptop" } }]
  }))
  const groups = p.view()
  assert.deepEqual(groups.connected.map(d => d.title), ["Phone"])
  assert.deepEqual(groups.trusted.map(d => d.title), ["Laptop"])
  assert.equal(groups.offline.length, 0)
  assert.doesNotMatch(JSON.stringify(groups), /private/)
})

test("upsert moves between groups, removal and new snapshot clear old rows", () => {
  const p = new Presence()
  p.update(event("snapshot", { clientSessions: [] }))
  p.update(event("clientUpserted", phone))
  assert.equal(p.view().connected.length, 1)
  p.update(event("clientUpserted", { ...phone, connected: false }))
  assert.equal(p.view().connected.length, 0)
  assert.equal(p.view().offline.length, 1)
  p.update(event("clientRemoved", { sessionId: phone.sessionId }))
  assert.equal(p.view().offline.length, 0)
  p.update(event("clientUpserted", phone))
  p.update(event("snapshot", { clientSessions: [] }))
  assert.equal(p.view().connected.length, 0)
})

test("only loopback origins may receive a ticket request", () => {
  assert.equal(localOrigin("http://localhost:3773"), "http://127.0.0.1:3773")
  for (const value of ["http://example.org:3773", "http://127.0.0.1:1@example.org:2",
                       "http://localhost:1/other", "http://[::2]:3"]) {
    assert.throws(() => localOrigin(value))
  }
})

test("unavailable runtime signals fallback and closes cleanly", () => {
  const result = spawnSync(process.execPath, ["presence.mjs"], {
    env: { ...process.env, T3CODE_HOME: "/dev/null" },
    input: "open\n", encoding: "utf8", timeout: 3000
  })
  assert.equal(result.status, 0)
  assert.equal(result.stdout.trim(), "null")
  assert.equal(result.stderr, "")
})

test("only the local desktop uses the host icon, preserving client and trusted device types", () => {
  const p = new Presence()
  p.update(event("snapshot", {
    clientSessions: [
      { sessionId: "local", subject: "desktop-bootstrap", client: { deviceType: "desktop" }, connected: true },
      { sessionId: "remote", subject: "cloud-connect", client: { deviceType: "desktop" } },
      phone
    ],
    connectDevices: [{ client: { deviceType: "tablet" } }]
  }))
  const groups = p.view()
  assert.deepEqual(groups.connected.map(d => d.icon), ["mobile", "host"])
  assert.equal(groups.offline[0].icon, "desktop")
  assert.equal(groups.trusted[0].icon, "tablet")
})
