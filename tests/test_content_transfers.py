import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from content_transfers import Canvas, DATA, FILE, QUESTION, QUIZ, local_url


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.canvas = Canvas("fixture", "test")
        self.canvas.api = Mock()

    @patch("content_transfers.time.sleep")
    def test_poll_to_completion(self, sleep):
        for states in (["created", "exporting", "exported"], ["running", "completed"]):
            self.canvas.api.side_effect = [{"workflow_state": state} for state in states]
            self.canvas.wait("job/1", states[-1])

    def test_failures(self):
        for state in ("failed", "waiting_for_select", "unknown", "pre_process_error"):
            self.canvas.api.return_value = {"workflow_state": state}
            with self.assertRaisesRegex(RuntimeError, state):
                self.canvas.wait("job/2", "completed")

    @patch("content_transfers.time.monotonic", side_effect=[0, 0, 1, 181])
    @patch("content_transfers.time.sleep")
    def test_stall(self, sleep, clock):
        self.canvas.api.return_value = {"workflow_state": "running"}
        with self.assertRaisesRegex(RuntimeError, "stalled in running"):
            self.canvas.wait("job/3", "completed")

    def test_file_contents(self):
        self.canvas.api.return_value = [{"display_name": FILE, "url": "https://localhost/file"}]
        self.canvas.request = Mock(return_value=DATA)
        self.canvas.verify_file("course")
        self.canvas.request.return_value = b""
        with self.assertRaisesRegex(RuntimeError, "bytes changed"):
            self.canvas.verify_file("course")

    def test_quiz(self):
        for weight in (100, 0):
            self.canvas.api.side_effect = [[{"title": QUIZ, "id": 8}], [{
                "question_text": QUESTION,
                "answers": [{"text": "4", "weight": weight}, {"text": "3", "weight": 0}]
            }]]
            if weight:
                self.canvas.verify_quiz("course")
            else:
                with self.assertRaisesRegex(RuntimeError, "grading changed"):
                    self.canvas.verify_quiz("course")

    def test_upload_stays_local(self):
        for url in ("https://localhost.example.org", "http://localhost", "https://localhost@other"):
            with self.assertRaises(ValueError):
                local_url(url)

    def test_job_ids_and_import_issues(self):
        preflight = {"upload_url": "https://localhost/upload", "upload_params": {}}
        export = {"attachment": {"url": "https://localhost/download"}}
        self.canvas.api.side_effect = [{"id": 9}, {"id": 2}, {"id": 4},
                                       {"id": 8, "pre_attachment": preflight}]
        self.canvas.wait = Mock(side_effect=[export, {"migration_issues_count": 1}])

        def download(url, destination):
            self.assertEqual(url, export["attachment"]["url"])
            with ZipFile(destination, "w") as archive:
                archive.writestr(FILE, DATA)

        self.canvas.download = Mock(side_effect=download)
        self.canvas.upload = Mock()
        with self.assertRaisesRegex(RuntimeError, "reported issues"):
            self.canvas.transfer("courses/1", "zip", "zip_file_importer")
        self.canvas.wait.assert_any_call("courses/1/content_exports/9", "exported")
        self.canvas.wait.assert_any_call("courses/2/content_migrations/8", "completed")
        self.assertEqual(self.canvas.api.call_args.kwargs["settings[folder_id]"], 4)
        self.assertEqual(self.canvas.api.call_args.kwargs["pre_attachment[name]"], "zip.zip")
        self.canvas.upload.assert_called_once()


if __name__ == "__main__":
    unittest.main()
