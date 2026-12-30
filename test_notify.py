import unittest
from unittest.mock import patch

import notify


class NotificationTest(unittest.TestCase):
    @patch("notify.subprocess.Popen")
    @patch("notify.subprocess.run")
    def test_markup_and_action(self, run, launch):
        run.return_value.returncode = 0
        run.return_value.stdout = b"open\n"
        link = "t3code://threads/host/mcp%3Aone"
        notify.deliver("Reply needed", "-a <img src='x'> &", link, "Open")
        args = run.call_args.args[0]
        self.assertEqual(args[-3:], ["--", "Reply needed", "-a &lt;img src='x'&gt; &amp;"])
        self.assertIn("open=Open", args)
        launch.assert_called_once_with(["xdg-open", link])

    @patch("notify.subprocess.Popen")
    @patch("notify.subprocess.run")
    def test_no_open_on_dismiss_or_external_url(self, run, launch):
        run.return_value.returncode = 0
        run.return_value.stdout = b"open\n"
        notify.deliver("Failed", "Example", "https://example.org/", "Open")
        self.assertNotIn("-A", run.call_args.args[0])
        run.return_value.stdout = b""
        notify.deliver("Failed", "Example", "t3code://threads/a/b", "Open")
        launch.assert_not_called()
