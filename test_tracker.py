import json
import sqlite3
import tempfile
from unittest.mock import patch
import unittest
from pathlib import Path

import tracker


class TrackerTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE projection_projects(project_id, title);
            CREATE TABLE orchestration_v2_projection_threads(
                thread_id, title, project_id, updated_at, archived_at, deleted_at, payload_json);
            CREATE TABLE orchestration_v2_projection_runs(
                run_id, thread_id, ordinal, status, requested_at, completed_at);
            CREATE TABLE orchestration_v2_projection_runtime_requests(
                thread_id, kind, status, created_at);
            INSERT INTO orchestration_v2_projection_threads VALUES
                ('mcp:one','<img src="https://example.invalid">',1,NULL,NULL,NULL,'{}'),
                ('two','two',1,NULL,NULL,NULL,'{}'),
                ('old','old',1,NULL,NULL,NULL,'{"settledAt":"2026-12-24"}'),
                ('gone','gone',1,NULL,NULL,1,'{}'),
                ('archived','archived',1,NULL,1,NULL,'{}');
            INSERT INTO orchestration_v2_projection_runs VALUES
                (1,'mcp:one',1,'failed',NULL,NULL),
                (2,'mcp:one',2,'running',NULL,NULL),
                (3,'two',1,'completed',NULL,NULL),
                (4,'two',2,'rolled_back',NULL,NULL);
        """)

    def test_latest_visible_run_and_links(self):
        groups = tracker.threads(self.db, "host")["groups"]
        self.assertEqual([len(v) for v in groups.values()], [0, 0, 1, 1])
        row = groups["working"][0]
        self.assertEqual(row["link"], "t3code://threads/host/mcp%3Aone")
        self.assertTrue(row["title"].startswith("<img"))
        self.assertFalse(tracker.threads(self.db, "../bad")["groups"]["working"][0]["link"])
        qml = Path(__file__).with_name("Tracker.qml").read_text()
        self.assertIn("textFormat: Text.PlainText", qml)
        for line in qml.splitlines():
            if "tooltipText:" in line or "notify-send" in line:
                self.assertNotIn("modelData", line)

    def test_requests_override_run_until_resolved(self):
        self.db.execute("""INSERT INTO orchestration_v2_projection_runtime_requests
                           VALUES ('mcp:one','user_input','pending',1)""")
        snapshot = tracker.threads(self.db, "host")
        self.assertEqual(snapshot["groups"]["input"][0]["reason"], "reply")
        self.assertEqual(snapshot["totals"], dict(input=1, pending=0, working=0, done=1, failed=0))
        self.assertEqual(tracker.threads(self.db, "host", details=False)["totals"], snapshot["totals"])
        self.db.execute("UPDATE orchestration_v2_projection_runtime_requests SET status='resolved'")
        self.assertEqual(len(tracker.threads(self.db, "host")["groups"]["working"]), 1)
        self.db.execute("UPDATE orchestration_v2_projection_runtime_requests SET status='pending', kind='command'")
        self.assertEqual(tracker.threads(self.db, "host")["groups"]["pending"][0]["reason"], "approval")

    def test_new_question_on_old_run_uses_request_timestamp(self):
        stamp = "2026-12-29T10:00:00.321Z"
        self.db.execute("INSERT INTO orchestration_v2_projection_runtime_requests VALUES ('mcp:one','user_input','pending',?)", (stamp,))
        row = tracker.threads(self.db, "host")["groups"]["input"][0]
        self.assertEqual(row["event"], stamp)
        self.assertIsInstance(row["at"], int)

    def test_approval_precedes_input_without_double_counting(self):
        self.db.executescript("""
            INSERT INTO orchestration_v2_projection_runtime_requests VALUES
                ('mcp:one','command','pending',1), ('mcp:one','user_input','pending',2);
        """)
        result = tracker.threads(self.db, "host")
        self.assertEqual(result["groups"]["pending"][0]["reason"], "approval")
        self.assertEqual(result["totals"]["input"], 0)
        self.db.execute("UPDATE orchestration_v2_projection_runtime_requests SET status='resolved' WHERE kind='command'")
        self.assertEqual(tracker.threads(self.db, "host")["totals"]["input"], 1)

    def test_input_limit_and_scroll_counts(self):
        for n in range(25):
            tid = f"question-{n:02d}"
            self.db.execute("INSERT INTO orchestration_v2_projection_threads VALUES (?,?,1,?,NULL,NULL,'{}')",
                            (tid, tid, n))
            self.db.execute("INSERT INTO orchestration_v2_projection_runtime_requests VALUES (?,'user_input','pending',1)", (tid,))
        result = tracker.threads(self.db, "host")
        self.assertEqual(result["totals"]["input"], 25)
        self.assertEqual(len(result["groups"]["input"]), 20)
        self.assertEqual(result["groups"]["input"][0]["title"], "question-24")

    def test_large_history_limits_details_but_counts_hidden_failures(self):
        self.db.executescript("""
            DELETE FROM orchestration_v2_projection_threads;
            DELETE FROM orchestration_v2_projection_runs;
            CREATE UNIQUE INDEX thread_key ON orchestration_v2_projection_threads(thread_id);
            CREATE UNIQUE INDEX run_key ON orchestration_v2_projection_runs(run_id);
            CREATE INDEX latest_run ON orchestration_v2_projection_runs(thread_id,ordinal);
            WITH RECURSIVE ids(n) AS (VALUES(1) UNION ALL SELECT n+1 FROM ids WHERE n<3000)
            INSERT INTO orchestration_v2_projection_threads
                SELECT printf('id-%d',n), n, 1, datetime(1700000000+n,'unixepoch'), NULL, NULL, '{}'
                FROM ids;
            INSERT INTO orchestration_v2_projection_runs
                SELECT thread_id, thread_id, 1,
                    CASE WHEN title<=30 THEN 'failed' WHEN title%3=0 THEN 'waiting'
                         WHEN title%3=1 THEN 'running' ELSE 'completed' END,
                    updated_at, NULL FROM orchestration_v2_projection_threads;
        """)
        full = tracker.threads(self.db, "host")
        summary = tracker.threads(self.db, "host", details=False)
        self.assertEqual(summary["totals"], dict(input=0, pending=1020, working=990, done=990, failed=30))
        self.assertEqual(summary["totals"], full["totals"])
        self.assertIsNone(summary["groups"])
        for key, newest in (("pending", 3000), ("working", 2998), ("done", 2999)):
            rows = full["groups"][key]
            self.assertEqual([int(row["title"]) for row in rows], list(range(newest, newest-60, -3)))
        self.assertTrue(all(row["reason"] == "waiting" for row in full["groups"]["pending"]))
        self.assertEqual(len(list(self.db.execute(tracker.CLASSIFIED + tracker.TOTALS + tracker.DETAILS,
                                                  {"limit": 20}))), 63)

    def test_empty_summary(self):
        self.db.execute("DELETE FROM orchestration_v2_projection_threads")
        self.assertEqual(tracker.threads(self.db, "host")["totals"],
                         dict(input=0, pending=0, working=0, done=0, failed=0))

    def test_host_icon_prefers_configuration_then_detected_machine(self):
        with tempfile.TemporaryDirectory() as directory, patch("tracker.http.client.HTTPConnection") as http:
            home = Path(directory)
            runtime = home / "server-runtime.json"
            runtime.write_text('{"origin":"http://127.0.0.1:3773"}')
            response = http.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"platform":{"machine":"laptop"}}'
            for icon in tracker.MACHINES:
                (home / "settings.json").write_text(json.dumps({"environmentIcon": icon}))
                self.assertEqual(tracker.host_icon(home), icon)
            http.assert_not_called()
            (home / "settings.json").write_text('{"environmentIcon":null}')
            self.assertEqual(tracker.host_icon(home), "laptop")
            runtime.write_text('{"origin":"http://example.org:3773"}')
            self.assertIsNone(tracker.host_icon(home))
            http.assert_called_once()

    def test_sessions_exclude_bots_revoked_expired_and_duplicate_approvals(self):
        self.db.executescript("""
            CREATE TABLE auth_sessions(proof_key_thumbprint, client_label, client_os,
                client_browser, client_device_type, last_connected_at, revoked_at, expires_at);
            CREATE TABLE auth_connect_devices(proof_key_thumbprint, client_json, approved_at);
            INSERT INTO auth_sessions VALUES
                ('a','Phone','iOS',NULL,'mobile',NULL,NULL,'2999-01-01'),
                ('b','Bot',NULL,NULL,'bot',NULL,NULL,'2999-01-01'),
                ('c','Revoked',NULL,NULL,'desktop',NULL,1,'2999-01-01'),
                ('d','Expired',NULL,NULL,'desktop',NULL,NULL,'2000-01-01');
            ALTER TABLE auth_sessions ADD COLUMN subject;
            INSERT INTO auth_sessions(client_label,client_device_type,expires_at,subject)
                VALUES ('Local','desktop','2999-01-01','desktop-bootstrap');
            INSERT INTO auth_connect_devices VALUES
                ('a','{"label":"Phone"}',NULL), ('e','{"label":"Laptop"}',NULL);
        """)
        groups = tracker.devices(self.db)
        self.assertEqual([d["title"] for d in groups["sessions"]], ["Phone", "Local"])
        self.assertEqual([d["icon"] for d in groups["sessions"]], ["mobile", "host"])
        self.assertEqual([d["title"] for d in groups["trusted"]], ["Laptop"])
