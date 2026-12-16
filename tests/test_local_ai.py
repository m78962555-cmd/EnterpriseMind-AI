"""離線驗證，不下載模型。"""
import unittest
from unittest.mock import patch

from app import local_ai as ai


class ModelTests(unittest.TestCase):
    def test_document(self):
        self.assertIn("三至五個工作天", ai.example())

    @patch("app.local_ai.version", return_value="other")
    @patch("app.local_ai.subprocess.run")
    def test_conflict(self, run, version):
        with self.assertRaises(RuntimeError):
            ai.serve()
        run.assert_not_called()

    @patch("app.local_ai.api", return_value={"models": [{"name": ai.MODEL}]})
    @patch("app.local_ai.version", return_value=ai.VERSION)
    @patch("app.local_ai.subprocess.run")
    def test_reuse(self, run, version, api):
        ai.serve()
        run.assert_not_called()

    @patch("app.local_ai.api")
    def test_truncated(self, api):
        api.return_value = {"message": {"content": "答"}, "done_reason": "length"}
        with self.assertRaises(RuntimeError):
            ai.evaluate("問題", "文件")

    @patch("builtins.print")
    @patch("app.local_ai.api")
    def test_metrics(self, api, output):
        api.side_effect = [
            {"message": {"content": "答"}, "eval_count": 20, "eval_duration": 10**9},
            {"models": [{"name": ai.MODEL, "size_vram": 2**30}]},
        ]
        ai.evaluate("問題", "文件")
        self.assertIn("20.0 tokens/s", str(output.call_args_list))
        self.assertIn("1.00 GiB", str(output.call_args_list))

    def test_bad_archive(self):
        with ai.tempfile.TemporaryDirectory() as folder:
            home = ai.Path(folder)
            archive = home / "ollama-windows-amd64.zip"
            archive.write_bytes(b"invalid")
            with patch.object(ai, "HOME", home), patch.object(ai, "EXE", home / "absent"):
                with self.assertRaisesRegex(RuntimeError, "校驗失敗"):
                    ai.install()
            self.assertTrue(archive.is_file())

    @patch("app.local_ai.time.sleep")
    @patch("app.local_ai.subprocess.Popen")
    @patch("app.local_ai.install")
    @patch("app.local_ai.version", side_effect=[None, TimeoutError(), None, ai.VERSION, ai.VERSION])
    @patch("app.local_ai.api", side_effect=[TimeoutError(), {"models": []}])
    def test_slow_gpu(self, api, version, install, popen, sleep):
        popen.return_value.poll.return_value = None
        self.assertEqual(ai.wait_ready(), [])
        popen.assert_called_once()
        install.assert_called_once()

    @patch("app.local_ai.version", side_effect=TimeoutError())
    @patch("app.local_ai.install")
    def test_unresponsive_existing_service(self, install, version):
        with self.assertRaisesRegex(RuntimeError, "初始化逾時"):
            ai.wait_ready(0)
        install.assert_not_called()

    @patch("app.local_ai.HTTPConnection")
    @patch("builtins.print")
    def test_stream(self, output, client):
        response = client.return_value.getresponse.return_value
        response.status = 200
        response.__iter__.return_value = [
            b'{"status":"pulling","total":200,"completed":100}',
            b'{"status":"success"}',
        ]
        ai.pull_once()
        self.assertIn("50%", str(output.call_args_list))
        self.assertIn("100/200 bytes", str(output.call_args_list))
        client.return_value.close.assert_called_once()

    @patch("app.local_ai.HTTPConnection")
    def test_error_inside_http_ok(self, client):
        response = client.return_value.getresponse.return_value
        response.status = 200
        response.__iter__.return_value = [b'{"error":"no space left on device"}']
        with self.assertRaisesRegex(RuntimeError, "空間不足"):
            ai.pull_once()

    @patch("app.local_ai.HTTPConnection")
    def test_incomplete_stream(self, client):
        response = client.return_value.getresponse.return_value
        response.status = 200
        response.__iter__.return_value = [b'{"status":"pulling manifest"}']
        with self.assertRaises(ConnectionError):
            ai.pull_once()

    @patch("app.local_ai.wait_ready", return_value=[])
    @patch("app.local_ai.time.sleep")
    @patch("app.local_ai.pull_once", side_effect=[TimeoutError(), ConnectionError(), None])
    @patch("app.local_ai.api", return_value={"models": [{"name": ai.MODEL}]})
    def test_resumed_pull(self, api, pull, sleep, wait):
        ai.serve()
        self.assertEqual(pull.call_count, 3)

    @patch("app.local_ai.wait_ready", return_value=[])
    @patch("app.local_ai.time.sleep")
    @patch("app.local_ai.pull_once", side_effect=TimeoutError())
    def test_retry_limit(self, pull, sleep, wait):
        with self.assertRaisesRegex(RuntimeError, "三次"):
            ai.serve()
        self.assertEqual(pull.call_count, 3)

    @patch("app.local_ai.wait_ready", return_value=[])
    @patch("app.local_ai.pull_once")
    @patch("app.local_ai.api", return_value={"models": []})
    def test_missing_after_pull(self, api, pull, wait):
        with self.assertRaisesRegex(RuntimeError, "模型清單"):
            ai.serve()
