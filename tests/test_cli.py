"""Tests for maildigest.cli."""

from click.testing import CliRunner

from maildigest.cli import main


class TestMainGroup:
    def test_help_exits_zero(self):
        result = CliRunner().invoke(main, ["--help"])
        assert result.exit_code == 0

    def test_daemon_command_registered(self):
        result = CliRunner().invoke(main, ["daemon", "--help"])
        assert result.exit_code == 0

    def test_service_group_registered(self):
        result = CliRunner().invoke(main, ["service", "--help"])
        assert result.exit_code == 0

    def test_service_install_registered(self):
        result = CliRunner().invoke(main, ["service", "install", "--help"])
        assert result.exit_code == 0

    def test_service_uninstall_registered(self):
        result = CliRunner().invoke(main, ["service", "uninstall", "--help"])
        assert result.exit_code == 0

    def test_service_log_registered(self):
        result = CliRunner().invoke(main, ["service", "log", "--help"])
        assert result.exit_code == 0

    def test_config_group_registered(self):
        result = CliRunner().invoke(main, ["config", "--help"])
        assert result.exit_code == 0

    def test_config_setup_registered(self):
        result = CliRunner().invoke(main, ["config", "setup", "--help"])
        assert result.exit_code == 0

    def test_config_check_registered(self):
        result = CliRunner().invoke(main, ["config", "check", "--help"])
        assert result.exit_code == 0


class TestServiceFiles:
    def test_unit_prevents_restart_on_locked_keyring(self):
        from maildigest.cli import _build_unit
        from maildigest.config import EXIT_KEYRING_LOCKED

        unit = _build_unit("/bin/maildigest")
        assert f"RestartPreventExitStatus={EXIT_KEYRING_LOCKED}" in unit

    def test_login_check_mentions_locked_exit_code(self):
        from maildigest.cli import _build_login_check
        from maildigest.config import EXIT_KEYRING_LOCKED

        script = _build_login_check()
        assert f'"{EXIT_KEYRING_LOCKED}"' in script
        assert "maildigest service start" in script


class TestServiceStartPasswordCheck:
    def _run(self, monkeypatch, tmp_path, passwords, verify_side_effect):
        from unittest.mock import MagicMock, patch

        monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
        inactive = MagicMock(stdout="inactive\n")
        with (
            patch("maildigest.cli.subprocess.run", return_value=inactive) as run,
            patch("getpass.getpass", side_effect=passwords),
            patch(
                "maildigest.cli.verify_keyring_password",
                side_effect=verify_side_effect,
            ),
        ):
            result = CliRunner().invoke(main, ["service", "start"])
        started = any(
            c.args[0][:3] == ["systemctl", "--user", "start"]
            for c in run.call_args_list
        )
        return result, started

    def test_wrong_password_three_times_does_not_start(self, monkeypatch, tmp_path):
        err = RuntimeError("Wrong master password")
        result, started = self._run(
            monkeypatch, tmp_path, ["a", "b", "c"], [err, err, err]
        )
        assert result.exit_code != 0
        assert not started
        assert not (tmp_path / "maildigest.passwd").exists()

    def test_retry_then_correct_password_starts(self, monkeypatch, tmp_path):
        err = RuntimeError("Wrong master password")
        result, started = self._run(monkeypatch, tmp_path, ["bad", "good"], [err, None])
        assert result.exit_code == 0, result.output
        assert started
        assert (tmp_path / "maildigest.passwd").read_text() == "good"

    def test_missing_keyring_fails_without_retry(self, monkeypatch, tmp_path):
        from maildigest.config import KeyringMissingError

        result, started = self._run(
            monkeypatch, tmp_path, ["x"], [KeyringMissingError("No keyring found")]
        )
        assert result.exit_code != 0
        assert "No keyring found" in result.output
        assert not started
