"""Read T3's local projections. Only display fields cross the QML boundary."""
import http.client
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from urllib.parse import quote

HOME = Path(os.environ.get("T3CODE_HOME") or Path.home() / ".t3") / "userdata"
ID = re.compile(r"[a-zA-Z0-9_:-]{1,128}")
ROW_LIMIT = 20
GROUPS = ("input", "pending", "working", "done")

# Classify once within the snapshot. Only fetch display text for the top
# rows, and skip sorting and display joins entirely for bar-only refreshes.
CLASSIFIED = """
WITH latest AS MATERIALIZED (
    SELECT t.thread_id, r.status,
           coalesce(r.completed_at,r.requested_at,t.updated_at) AS stamp,
           (SELECT json_array(kind, created_at) FROM orchestration_v2_projection_runtime_requests q
            WHERE q.thread_id=t.thread_id AND q.status='pending'
            ORDER BY (kind='user_input'), created_at DESC LIMIT 1) AS request
    FROM orchestration_v2_projection_threads t
    LEFT JOIN orchestration_v2_projection_runs r ON r.run_id=(
        SELECT run_id FROM orchestration_v2_projection_runs
        WHERE thread_id=t.thread_id AND status <> 'rolled_back'
        ORDER BY ordinal DESC LIMIT 1)
    WHERE t.archived_at IS NULL AND t.deleted_at IS NULL
      AND json_extract(t.payload_json,'$.settledAt') IS NULL
), classified AS MATERIALIZED (
    SELECT thread_id, coalesce(json_extract(request, '$[1]'), stamp) AS stamp, stamp AS run_stamp,
           CASE WHEN json_extract(request, '$[0]')='user_input' THEN 'input'
                WHEN request IS NOT NULL THEN 'pending'
                WHEN status IN ('running','starting','preparing','queued') THEN 'working'
                WHEN status='completed' THEN 'done'
                ELSE 'pending' END AS bucket,
           CASE WHEN json_extract(request, '$[0]')='user_input' THEN 'reply'
                WHEN request IS NOT NULL THEN 'approval'
                WHEN status='completed' THEN 'done'
                WHEN status IN ('running','starting','preparing','queued','failed',
                                'cancelled','interrupted','waiting') THEN status
                ELSE 'idle' END AS reason
    FROM latest
)
"""
TOTALS = """
SELECT bucket, count(*), sum(reason='failed'), NULL, NULL, NULL, NULL, NULL, NULL
FROM classified GROUP BY bucket
"""
# GROUPS contains only fixed, internal SQL literals.
TOP_ROWS = " UNION ALL ".join(
    f"""SELECT * FROM (SELECT * FROM classified WHERE bucket='{bucket}'
                       ORDER BY stamp DESC, run_stamp DESC, thread_id LIMIT :limit)"""
    for bucket in GROUPS
)
DETAILS = f"""
UNION ALL
SELECT * FROM (
    SELECT c.bucket, NULL, NULL, c.thread_id, substr(t.title,1,200),
           substr(p.title,1,100), c.reason, unixepoch(c.stamp), c.stamp
    FROM ({TOP_ROWS}) c
    JOIN orchestration_v2_projection_threads t ON t.thread_id=c.thread_id
    LEFT JOIN projection_projects p ON p.project_id=t.project_id
    ORDER BY c.stamp DESC, c.run_stamp DESC, c.thread_id
)
"""


def clean(value):
    return " ".join((value or "").split())[:160]


def threads(db, environment, details=True):
    totals = dict.fromkeys((*GROUPS, "failed"), 0)
    groups = {key: [] for key in GROUPS}
    query = CLASSIFIED + TOTALS + (DETAILS if details else "")
    for group, count, failed, tid, title, project, reason, at, event in db.execute(query, {"limit": ROW_LIMIT}):
        if count is not None:
            totals[group] = count
            totals["failed"] += failed
            continue
        link = ""
        if ID.fullmatch(environment) and ID.fullmatch(tid):
            link = f"t3code://threads/{quote(environment)}/{quote(tid)}"
        groups[group].append(dict(title=clean(title), detail=clean(project),
                                  reason=reason, at=at, event=str(event or "")[:48], link=link))
    return dict(totals=totals, groups=groups if details else None)


MACHINES = ("desktop", "laptop", "server", "cloud", "linux", "mac-mini", "mac-studio")


def host_icon(home):
    """Match T3's settings override, then the local environment descriptor."""
    try:
        icon = json.loads((home / "settings.json").read_text()).get("environmentIcon")
        if icon in MACHINES:
            return icon
    except (OSError, ValueError, AttributeError):
        pass
    try:
        origin = json.loads((home / "server-runtime.json").read_text())["origin"]
        match = re.fullmatch(r"http://(127[.]0[.]0[.]1|localhost|\[::1\]):([0-9]{1,5})", origin)
        if match:
            host = "::1" if match[1] == "[::1]" else "127.0.0.1"
            conn = http.client.HTTPConnection(host, int(match[2]), timeout=0.7)
            try:
                conn.request("GET", "/.well-known/t3/environment")
                response = conn.getresponse()
                if response.status == 200:
                    machine = json.loads(response.read(65536))["platform"]["machine"]
                    if machine in MACHINES:
                        return machine
            finally:
                conn.close()
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException, OverflowError):
        pass
    return None


# A CLI listing has its own in-memory connection map. Only report persisted
# connection times. Keep approvals visible even after a session expires.
DEVICES = """
WITH sessions AS (
  SELECT proof_key_thumbprint AS key, client_label AS label, client_os AS os,
         client_browser AS browser,
         CASE WHEN subject='desktop-bootstrap' THEN 'host'
              ELSE client_device_type END AS kind,
         last_connected_at AS seen
  FROM auth_sessions
  WHERE revoked_at IS NULL AND julianday(expires_at)>julianday('now')
    AND coalesce(client_device_type, '') <> 'bot'
)
SELECT label, os, browser, kind, unixepoch(seen) AS at, 'sessions'
FROM sessions
UNION ALL
SELECT json_extract(client_json,'$.label'), json_extract(client_json,'$.os'),
       json_extract(client_json,'$.browser'), json_extract(client_json,'$.deviceType'),
       unixepoch(approved_at), 'trusted'
FROM auth_connect_devices d
WHERE NOT EXISTS (SELECT 1 FROM sessions s WHERE s.key=d.proof_key_thumbprint)
ORDER BY at DESC
"""


def devices(db):
    groups = {"sessions": [], "trusted": []}
    for label, system, browser, kind, at, group in db.execute(DEVICES):
        detail = " · ".join(clean(v) for v in (system, browser) if v)
        groups[group].append(dict(title=clean(label or kind), detail=detail,
                                  icon=kind or "unknown", at=at))
    return groups


def snapshot():
    path = HOME / "statev2.sqlite"
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1) as db:
        if sys.argv[1:] == ["devices"]:
            return dict(hostIcon=host_icon(HOME), groups=devices(db))
        result = threads(db, (HOME / "environment-id").read_text().strip(),
                         details=sys.argv[1:] != ["summary"])
        # A running shell can retain the previous QML after an update.
        # Its no-argument command expects just the three (now bounded) arrays.
        if sys.argv[1:]:
            return result
        groups = result["groups"]
        groups["pending"] = (groups.pop("input") + groups["pending"])[:ROW_LIMIT]
        return groups


if __name__ == "__main__":
    try:
        print(json.dumps(snapshot()))
    except (OSError, ValueError, sqlite3.Error):
        print("null")
