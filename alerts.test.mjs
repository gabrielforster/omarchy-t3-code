import test from "node:test"
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { runInNewContext } from "node:vm"

const changes = runInNewContext(readFileSync(new URL("Alerts.js", import.meta.url), "utf8") + "\nchanges")
const host = (id, reason, at, event) => ({id, rows: [{link: id + "/1", reason, at, event}]})

test("silent startup, repeated samples and new requests within the same second", () => {
  const history = new Map()
  const poll = (...args) => changes(history, [host("a", ...args)], false).length
  assert.equal(poll("approval", 1), 0)
  assert.equal(poll("approval", 1), 0)
  assert.equal(poll("reply", 2, "2.1"), 1)
  assert.equal(poll("reply", 2, "2.1"), 0)
  assert.equal(poll("reply", 2, "2.2"), 1)
  assert.equal(poll("running", 1), 0)
  assert.equal(poll("failed", 3), 1)
  assert.equal(poll("interrupted", 4), 1)
  assert.equal(poll("waiting", 5), 1)
  assert.equal(poll("cancelled", 6), 0)
  assert.equal(poll("done", 7), 0)
  assert.equal(changes(history, [host("a", "done", 8)], true).length, 1)
})

test("peers reconnect without repeats and simultaneous requests retain their identity", () => {
  const history = new Map()
  const a = host("a", "running", 1)
  const b = host("b", "approval", 1)
  changes(history, [a, b])
  assert.equal(changes(history, [host("a", "reply", 2)]).length, 1)
  assert.equal(changes(history, [b]).length, 0)
  assert.equal(changes(history, [host("a", "approval", 3), host("b", "reply", 3)]).length, 2)
})
