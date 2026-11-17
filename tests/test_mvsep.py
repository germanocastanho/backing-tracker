import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, call, patch

import requests

from src.cli import build_parser
from src.mvsep import (
    create_separation,
    download_stems,
    select_stems,
    wait_for_result,
)


class MVSEPTests(unittest.TestCase):
    def test_default_output_directory(self) -> None:
        args = build_parser().parse_args(["https://www.youtube.com/watch?v=test"])

        self.assertEqual(args.output_dir, Path("output"))

    def test_model_selection_is_not_available(self) -> None:
        parser = build_parser()

        with self.assertRaises(SystemExit):
            parser.parse_args(
                [
                    "https://www.youtube.com/watch?v=test",
                    "--model",
                    "0",
                ]
            )

    def test_wait_settings_are_not_configurable(self) -> None:
        parser = build_parser()

        with self.assertRaises(SystemExit):
            parser.parse_args(
                [
                    "https://www.youtube.com/watch?v=test",
                    "--timeout",
                    "3600",
                    "--poll-interval",
                    "15",
                ]
            )

    def test_create_separation_posts_file_and_hammond_parameters(self) -> None:
        response = Mock()
        response.json.return_value = {
            "success": True,
            "data": {"hash": "job-hash"},
        }
        session = Mock(spec=requests.Session)
        session.post.return_value = response

        with tempfile.TemporaryDirectory() as temporary_dir:
            audio_path = Path(temporary_dir) / "song.mp3"
            audio_path.write_bytes(b"audio")
            job_hash = create_separation(audio_path, "secret", session)

        self.assertEqual(job_hash, "job-hash")
        request = session.post.call_args
        self.assertEqual(request.args[0], "https://mvsep.com/api/separation/create")
        self.assertEqual(
            request.kwargs["data"],
            {
                "api_token": "secret",
                "sep_type": "58",
                "add_opt1": "3",
                "output_format": "0",
            },
        )
        self.assertIn("audiofile", request.kwargs["files"])

    def test_wait_for_result_polls_until_done(self) -> None:
        waiting = Mock()
        waiting.json.return_value = {
            "success": True,
            "status": "waiting",
            "data": {"current_order": 1},
        }
        done = Mock()
        done.json.return_value = {
            "success": True,
            "status": "done",
            "data": {"files": []},
        }
        session = Mock(spec=requests.Session)
        session.get.side_effect = [waiting, done]

        with (
            patch("src.mvsep.time.monotonic", side_effect=[0, 0, 0, 0, 30]),
            patch("src.mvsep.time.sleep") as sleep,
        ):
            result = wait_for_result("job-hash", session)

        self.assertEqual(result, {"files": []})
        self.assertEqual(session.get.call_count, 2)
        self.assertEqual(
            session.get.call_args.kwargs["params"],
            {"hash": "job-hash"},
        )
        sleep.assert_called_once_with(30)

    def test_wait_for_result_times_out_after_two_hours(self) -> None:
        session = Mock(spec=requests.Session)

        with (
            patch("src.mvsep.time.monotonic", side_effect=[0, 7200]),
            self.assertRaisesRegex(TimeoutError, "job-hash"),
        ):
            wait_for_result("job-hash", session)

        session.get.assert_not_called()

    def test_wait_for_result_limits_request_timeout_to_remaining_time(self) -> None:
        done = Mock()
        done.json.return_value = {
            "success": True,
            "status": "done",
            "data": {"files": []},
        }
        session = Mock(spec=requests.Session)
        session.get.return_value = done

        with patch("src.mvsep.time.monotonic", side_effect=[0, 7198]):
            result = wait_for_result("job-hash", session)

        self.assertEqual(result, {"files": []})
        self.assertEqual(session.get.call_args.kwargs["timeout"], 2)

    def test_wait_for_result_retries_transient_connection_error(self) -> None:
        done = Mock()
        done.json.return_value = {
            "success": True,
            "status": "done",
            "data": {"files": []},
        }
        session = Mock(spec=requests.Session)
        session.get.side_effect = [
            requests.ConnectionError("connection reset"),
            requests.ConnectionError("connection reset"),
            done,
        ]
        output = StringIO()

        with (
            patch("src.mvsep.time.sleep") as sleep,
            redirect_stdout(output),
        ):
            result = wait_for_result("job-hash", session)

        self.assertEqual(result, {"files": []})
        self.assertEqual(session.get.call_count, 3)
        self.assertEqual(sleep.call_args_list, [call(5), call(5)])
        self.assertIn("ConnectionError: connection reset", output.getvalue())
        self.assertIn("retrying in 5 seconds", output.getvalue())

    def test_wait_for_result_reports_transient_server_error(self) -> None:
        unavailable = Mock()
        unavailable.status_code = 503
        unavailable.reason = "Service Unavailable"
        server_error = requests.HTTPError(
            "503 Server Error: Service Unavailable",
            response=unavailable,
        )
        done = Mock()
        done.json.return_value = {
            "success": True,
            "status": "done",
            "data": {"files": []},
        }
        session = Mock(spec=requests.Session)
        session.get.side_effect = [server_error, done]
        output = StringIO()

        with (
            patch("src.mvsep.time.sleep") as sleep,
            redirect_stdout(output),
        ):
            result = wait_for_result("job-hash", session)

        self.assertEqual(result, {"files": []})
        sleep.assert_called_once_with(5)
        self.assertIn("HTTP 503 Service Unavailable", output.getvalue())
        self.assertIn("retrying in 5 seconds", output.getvalue())

    def test_wait_for_result_reports_request_timeout(self) -> None:
        done = Mock()
        done.json.return_value = {
            "success": True,
            "status": "done",
            "data": {"files": []},
        }
        session = Mock(spec=requests.Session)
        session.get.side_effect = [requests.Timeout("read timed out"), done]
        output = StringIO()

        with (
            patch("src.mvsep.time.sleep") as sleep,
            redirect_stdout(output),
        ):
            result = wait_for_result("job-hash", session)

        self.assertEqual(result, {"files": []})
        sleep.assert_called_once_with(5)
        self.assertIn("Timeout: read timed out", output.getvalue())

    def test_wait_for_result_does_not_retry_client_error(self) -> None:
        not_found = Mock()
        not_found.status_code = 404
        client_error = requests.HTTPError("404 Client Error", response=not_found)
        session = Mock(spec=requests.Session)
        session.get.side_effect = client_error

        with (
            patch("src.mvsep.time.sleep") as sleep,
            self.assertRaises(requests.HTTPError),
        ):
            wait_for_result("job-hash", session)

        session.get.assert_called_once()
        sleep.assert_not_called()

    def test_select_stems_uses_labels_and_links(self) -> None:
        files = [
            {"name": "organ.mp3", "url": "https://mvsep.com/organ.mp3"},
            {"name": "other.mp3", "url": "https://mvsep.com/other.mp3"},
        ]

        self.assertEqual(
            select_stems(files),
            {
                "organ": "https://mvsep.com/organ.mp3",
                "other": "https://mvsep.com/other.mp3",
            },
        )

    def test_download_stems_saves_both_files(self) -> None:
        response = Mock()
        response.iter_content.return_value = [b"audio", b"data"]
        session = Mock(spec=requests.Session)
        session.get.return_value = response
        files = [
            {"name": "organ.mp3", "url": "https://mvsep.com/organ.mp3"},
            {"name": "other.mp3", "url": "https://mvsep.com/other.mp3"},
        ]

        with tempfile.TemporaryDirectory() as temporary_dir:
            output_dir = Path(temporary_dir)
            audio_path = output_dir / "song.mp3"
            result_paths = download_stems(files, audio_path, output_dir, session)

            self.assertEqual(
                {path.name for path in result_paths},
                {"song_organ.mp3", "song_other.mp3"},
            )
            self.assertTrue(
                all(path.read_bytes() == b"audiodata" for path in result_paths)
            )


if __name__ == "__main__":
    unittest.main()
