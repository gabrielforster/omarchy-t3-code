"""Opt-in thread snapshots between explicitly paired Tailscale nodes."""
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
import time
from urllib.parse import quote

import tracker

CONFIG = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "omarchy-t3-code/peers.json"
PORT = 47383
LIMIT = 512 * 1024
REASONS = {"input": {"reply"}, "working": {"queued", "running", "preparing", "starting"},
           "pending": {"approval", "failed", "interrupted", "waiting", "idle", "cancelled"},
           "done": {"done"}}
ERRORS = (ValueError, OSError, KeyError, TypeError, AttributeError, subprocess.SubprocessError,
          sqlite3.Error, RecursionError)


def network():
    status = json.loads(subprocess.check_output(
        ["tailscale", "status", "--json"], timeout=2, stderr=subprocess.DEVNULL))
    if status["BackendState"] != "Running":
        raise ValueError("Tailscale is offline")
    return status["Self"], list(status["Peer"].values())


def address(node):
    return next((ip for ip in node["TailscaleIPs"]
                 if ipaddress.ip_address(ip) in ipaddress.ip_network("100.64.0.0/10")), None)


def pair(name, environment):
    _, nodes = network()
    matches = [node for node in nodes if node["HostName"] == name]
    if len(matches) != 1 or not tracker.ID.fullmatch(environment):
        raise ValueError("Expected one Tailscale host and a T3 environment ID")
    peers = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    peers[name] = {"node": matches[0]["ID"], "environment": environment}
    if len(peers) > 8:
        raise ValueError("Maximum eight peers")
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(peers, indent=2) + "\n")


def tail_socket():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(2)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, b"tailscale0")
    return sock


def local(details):
    env = (tracker.HOME / "environment-id").read_text().strip()
    path = tracker.HOME / "statev2.sqlite"
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1) as db:
        result = tracker.threads(db, env, details)
    result.update(environment=env, icon=tracker.host_icon(tracker.HOME) if details else None)
    return result


def serve():
    # Bind exclusively to the local tailnet interface. Recheck the peer's
    # stable node identity on every request, including after IP reassignment.
    me, _ = network()
    with tail_socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((address(me), PORT))
        sock.listen(8)
        sock.settimeout(None)
        while CONFIG.exists():
            conn, (ip, _) = sock.accept()
            with conn:
                try:
                    allowed = {p["node"] for p in json.loads(CONFIG.read_text()).values()}
                    _, nodes = network()
                    if not any(n["ID"] in allowed and ip in n["TailscaleIPs"] for n in nodes):
                        continue
                    conn.settimeout(1)
                    mode = conn.recv(1)
                    if mode in (b"S", b"D"):
                        data = json.dumps(local(mode == b"D"), ensure_ascii=False).encode()
                        if len(data) <= LIMIT:
                            conn.sendall(data)
                except ERRORS:
                    continue


def fetch(ip, details):
    with tail_socket() as sock:
        sock.connect((ip, PORT))
        sock.sendall(b"D" if details else b"S")
        data = bytearray()
        deadline = time.monotonic() + 3
        while len(data) <= LIMIT:
            sock.settimeout(max(0, deadline - time.monotonic()))
            chunk = sock.recv(65536)
            if not chunk:
                return json.loads(data)
            data.extend(chunk)
        raise ValueError("Oversized snapshot")


def validated(data, env, name, details):
    if data["environment"] != env or not tracker.ID.fullmatch(env):
        raise ValueError("Unexpected environment")
    totals = {key: data["totals"][key] for key in (*tracker.GROUPS, "failed")}
    if any(type(n) is not int or not 0 <= n <= 10**7 for n in totals.values()) or totals["failed"] > totals["pending"]:
        raise ValueError("Invalid totals")
    groups = {key: [] for key in tracker.GROUPS}
    if details:
        icon = data.get("icon")
        prefix = "t3code://threads/" + quote(env) + "/"
        for key in groups:
            rows = data["groups"][key]
            if not isinstance(rows, list) or len(rows) > min(tracker.ROW_LIMIT, totals[key]):
                raise ValueError("Invalid row count")
            for row in rows:
                link, at = row["link"], row["at"]
                if not isinstance(link, str) or link and not (link.startswith(prefix) and re.fullmatch(r"(?:[a-zA-Z0-9_-]|%3A){1,128}", link[len(prefix):])):
                    raise ValueError("Unexpected thread link")
                if row["reason"] not in REASONS[key]:
                    raise ValueError("Invalid status")
                groups[key].append(dict(title=tracker.clean(row["title"]), detail=tracker.clean(row["detail"]),
                    machine=tracker.clean(name)[:40], icon=icon if icon in tracker.MACHINES else "desktop",
                    reason=row["reason"], event=str(row.get("event") or "")[:48], link=link, at=at if type(at) is int and 0 < at < 10**11 else None))
    return dict(totals=totals, groups=groups if details else None)


def alert_host(env, groups):
    return dict(id=env, rows=[row for group in groups.values() for row in group])


def combined(details, alerts=False):
    here = local(details)
    result = validated(here, here["environment"], socket.gethostname(), details)
    if alerts and details:
        result["hosts"] = [alert_host(here["environment"], result["groups"])]
    result["unavailable"] = []
    try:
        peers = json.loads(CONFIG.read_text())
        if not isinstance(peers, dict) or len(peers) > 8:
            raise ValueError()
        _, nodes = network()
        ips = {node["ID"]: address(node) for node in nodes if node.get("Online")}
    except ERRORS:
        result["unavailable"] = ["Tailscale"]
        return result
    seen = {here["environment"]}
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = {}
        for name, peer in peers.items():
            try:
                env, ip = peer["environment"], ips[peer["node"]]
                if not ip:
                    raise ValueError("Missing Tailscale IPv4 address")
                if env not in seen:
                    seen.add(env)
                    jobs[name] = (env, pool.submit(fetch, ip, details))
            except ERRORS:
                result["unavailable"].append(name[:40])
        for name, (env, job) in jobs.items():
            try:
                remote = validated(job.result(), env, name, details)
            except ERRORS:
                result["unavailable"].append(name[:40])
                continue
            for key in result["totals"]:
                result["totals"][key] += remote["totals"][key]
            if details:
                if alerts:
                    result["hosts"].append(alert_host(env, remote["groups"]))
                for key, rows in result["groups"].items():
                    rows.extend(remote["groups"][key])
                    rows.sort(key=lambda r: r["at"] or 0, reverse=True)
                    del rows[tracker.ROW_LIMIT:]
    return result


if __name__ == "__main__":
    if sys.argv[1:] == ["serve"]:
        serve()
    elif len(sys.argv) == 4 and sys.argv[1] == "pair":
        pair(*sys.argv[2:])
    else:
        try:
            print(json.dumps(combined(sys.argv[1:] in (["details"], ["alerts"]), sys.argv[1:] == ["alerts"])))
        except ERRORS:
            print("null")
