"""Launcher tests using mocked processes, HTTP checks and browser calls."""
import importlib.util
import io
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

SPEC = importlib.util.spec_from_file_location(
    "dajis_dev_launcher", Path(__file__).resolve().parents[1] / "dev.py"
)
launcher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(launcher)


class LauncherTests(unittest.TestCase):
    def test_smtp_template_placeholders_are_not_treated_as_configured(self):
        values = {
            "SMTP_HOST": "smtp.gmail.com",
            "SMTP_USERNAME": "your-gmail-address@gmail.com",
            "SMTP_PASSWORD": "replace-with-gmail-app-password",
            "EMAIL_FROM": "your-gmail-address@gmail.com",
        }
        self.assertFalse(launcher.smtp_configuration_ready(values))

    def test_legacy_sender_is_used_when_email_from_is_placeholder(self):
        values = {
            "SMTP_HOST": "smtp.gmail.com",
            "SMTP_USERNAME": "owner@gmail.com",
            "SMTP_PASSWORD": "real-app-password",
            "EMAIL_FROM": "your-gmail-address@gmail.com",
            "SMTP_FROM_EMAIL": "legacy-owner@gmail.com",
        }
        self.assertTrue(launcher.smtp_configuration_ready(values))

    def test_smtp_requires_both_authentication_fields(self):
        values = {
            "SMTP_HOST": "smtp.gmail.com",
            "SMTP_USERNAME": "owner@gmail.com",
            "SMTP_PASSWORD": "",
            "EMAIL_FROM": "owner@gmail.com",
        }
        self.assertFalse(launcher.smtp_configuration_ready(values))

    def run_application(self, browser_result=True, browser_error=None, failed_check=None):
        events = []
        output = io.StringIO()
        process = MagicMock()
        process.poll.return_value = None
        ticks = 0

        def check_url(url, timeout):
            name = "backend" if "/api/v1/health" in url else "frontend"
            events.append(("check", name, url))
            response = MagicMock()
            response.__enter__.return_value.status = 503 if name == failed_check else 200
            return response

        def open_browser(url, new):
            events.append(("browser", url, new))
            if browser_error:
                raise browser_error
            return browser_result

        def monitor_sleep(_seconds):
            nonlocal ticks
            ticks += 1
            if ticks == 3:
                raise KeyboardInterrupt

        with ExitStack() as stack:
            stack.enter_context(patch.object(launcher, "port_is_available", return_value=True))
            stack.enter_context(patch.object(launcher.subprocess, "Popen", return_value=process))
            stack.enter_context(patch.object(launcher, "urlopen", side_effect=check_url))
            stack.enter_context(patch.object(launcher.webbrowser, "open", side_effect=open_browser))
            stack.enter_context(patch.object(launcher.time, "sleep", side_effect=monitor_sleep))
            stop = stack.enter_context(patch.object(launcher, "stop_process"))
            stack.enter_context(redirect_stdout(output))
            if failed_check:
                with self.assertRaises(RuntimeError):
                    launcher.start_application(Path("python"), 5182)
            else:
                launcher.start_application(Path("python"), 5182)
            self.assertEqual(stop.call_count, 2)
        return events, output.getvalue(), ticks

    def test_browser_opens_once_after_both_checks_on_selected_port(self):
        events, output, ticks = self.run_application()
        self.assertEqual(events, [
            ("check", "backend", "http://127.0.0.1:8000/api/v1/health"),
            ("check", "frontend", "http://127.0.0.1:5182"),
            ("browser", "http://127.0.0.1:5182", 2),
        ])
        self.assertEqual(ticks, 3)
        self.assertIn("Opening DAJIS in your default browser: http://127.0.0.1:5182", output)

    def test_browser_failure_keeps_monitoring(self):
        for result, error in ((False, None), (True, launcher.webbrowser.Error("unavailable"))):
            with self.subTest(error=error):
                events, output, ticks = self.run_application(result, error)
                self.assertEqual(sum(event[0] == "browser" for event in events), 1)
                self.assertEqual(ticks, 3)
                self.assertIn("Warning: Could not open the browser", output)
                self.assertIn("http://127.0.0.1:5182", output)

    def test_failed_health_checks_do_not_open_browser(self):
        for failed_check in ("backend", "frontend"):
            with self.subTest(failed_check=failed_check):
                events, _, _ = self.run_application(failed_check=failed_check)
                self.assertFalse(any(event[0] == "browser" for event in events))

    def test_main_prepares_database_and_dependencies_before_starting(self):
        events = []
        with ExitStack() as stack:
            for name in ("check_prerequisites", "check_ollama", "start_database", "prepare_frontend"):
                stack.enter_context(patch.object(launcher, name, side_effect=lambda *args, n=name: events.append(n)))
            stack.enter_context(patch.object(launcher, "port_is_available", return_value=True))
            stack.enter_context(patch.object(launcher, "choose_frontend_port", return_value=5182))
            stack.enter_context(patch.object(launcher, "prepare_environment", return_value={"db": "mock"}))
            stack.enter_context(patch.object(launcher, "prepare_backend", side_effect=lambda: events.append("migrations") or Path("python")))
            start = stack.enter_context(patch.object(launcher, "start_application"))
            stack.enter_context(redirect_stdout(io.StringIO()))
            launcher.main()
            start.assert_called_once_with(Path("python"), 5182)
        self.assertEqual(events, [
            "check_prerequisites", "check_ollama", "start_database", "migrations", "prepare_frontend",
        ])


if __name__ == "__main__":
    unittest.main()
