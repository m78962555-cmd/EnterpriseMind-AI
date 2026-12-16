"""啟動流程測試不會修改真正的資料庫或打開瀏覽器。"""
import unittest
from unittest.mock import Mock, patch

from app import launch


class LaunchTest(unittest.TestCase):
    @patch("app.launch.listening", return_value=False)
    def test_wait_for_startup(self, listening):
        start = Mock()
        start.return_value.poll.return_value = None
        with patch("app.launch.time.sleep"):
            launch.ensure(5432, Mock(side_effect=[False, True]), start, "error")
        start.assert_called_once_with()

    @patch("app.launch.listening", return_value=True)
    def test_reuse(self, listening):
        start = Mock()
        launch.ensure(8750, lambda: True, start, "error")
        start.assert_not_called()

    @patch("app.launch.listening", return_value=True)
    def test_busy_port(self, listening):
        start = Mock()
        with self.assertRaisesRegex(RuntimeError, "busy"):
            launch.ensure(8750, lambda: False, start, "busy", timeout=0)
        start.assert_not_called()

    @patch("app.launch.listening", return_value=False)
    def test_failed_process(self, listening):
        start = Mock()
        start.return_value.poll.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "failed"):
            launch.ensure(5432, lambda: False, start, "failed")

    @patch("app.launch.Path.exists", return_value=True)
    @patch("app.launch.Path.is_file", return_value=True)
    @patch("app.launch.subprocess.Popen")
    @patch("app.launch.subprocess.run")
    def test_preserve_lock(self, run, popen, is_file, exists):
        for code in (0, 1, 4):
            run.return_value.returncode = code
            with self.assertRaisesRegex(RuntimeError, "鎖定"):
                launch.start_database()
        run.side_effect = OSError
        with self.assertRaisesRegex(RuntimeError, "鎖定"):
            launch.start_database()
        popen.assert_not_called()

    @patch("app.launch.webbrowser.open")
    @patch("app.launch.Path.is_file", return_value=True)
    @patch("app.launch.ensure", side_effect=[None, RuntimeError("offline")])
    def test_no_browser_before_data(self, ensure, is_file, browser):
        with self.assertRaisesRegex(RuntimeError, "offline"):
            launch.launch()
        browser.assert_not_called()

    @patch("app.launch.webbrowser.open")
    @patch("app.launch.Path.is_file", return_value=True)
    @patch("app.launch.ensure")
    def test_browser_last(self, ensure, is_file, browser):
        launch.launch()
        self.assertEqual([call.args[0] for call in ensure.call_args_list], [5432, 8750])
        browser.assert_called_once_with(launch.URL)

    @patch("app.launch.HTTPConnection")
    def test_incomplete_dashboard(self, client):
        response = client.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"orders": 3000, "people": []}'
        self.assertFalse(launch.dashboard_ready())
        client.return_value.close.assert_called_once_with()

    @patch("app.launch.Path.exists", return_value=True)
    @patch("app.launch.Path.is_file", return_value=True)
    @patch("app.launch.subprocess.Popen")
    @patch("app.launch.subprocess.run")
    def test_restart_with_old_pid(self, run, popen, is_file, exists):
        run.return_value.returncode = 3
        launch.start_database()
        self.assertEqual(run.call_args.args[0][-1], "status")
        self.assertEqual(popen.call_args.args[0], [launch.POSTGRES, "-D", launch.DATA])
