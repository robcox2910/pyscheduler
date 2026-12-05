"""Tests for the log and command notifiers."""

import json
import os
import select
import time
from collections.abc import Mapping
from pathlib import Path

import pynet.loop
import pytest
from pynet.messaging import JsonValue

from pyscheduler.config import load_config
from pyscheduler.config.model import NotifierDef
from pyscheduler.notifiers import NotifyError, build_notifier
from pyscheduler.notifiers.local import CommandNotifier, LogNotifier

ALERT: Mapping[str, JsonValue] = {"alert_id": "load.20261017.1:failed:1", "message": "load failed"}
OTHER: Mapping[str, JsonValue] = {"alert_id": "load.20261017.2:failed:2", "message": "again"}
EXIT_CODE = 3
BIGGER_THAN_A_PIPE = 1024 * 1024
TIMEOUT_LIMIT_SECONDS = 3.0
START_LIMIT_SECONDS = 5.0
GONE_LIMIT_SECONDS = 5.0
POLL_SECONDS = 0.02


def load_notifier(tmp_path: Path, body: str) -> NotifierDef:
    """Load a config with one notifier ``n`` (``body`` is its options) and return it."""
    text = f"notifiers:\n  n: {body}\njobs:\n  a: {{command: 'true', schedule: manual}}\n"
    path = tmp_path / "scheduler.yaml"
    path.write_text(text, encoding="utf-8")
    return load_config(path, env={}).notifiers["n"]


def build(tmp_path: Path, body: str) -> CommandNotifier | LogNotifier:
    """Build the notifier ``n`` of a one-notifier config."""
    definition = load_notifier(tmp_path, body)
    config = load_config(tmp_path / "scheduler.yaml", env={})
    notifier = build_notifier(definition, config.settings)
    assert isinstance(notifier, CommandNotifier | LogNotifier)
    return notifier


class GroupWitness:
    """Tell whether a command and everything it started have died.

    The command opens a FIFO for writing as fd 3 before it starts a
    background ``sleep`` and a foreground one, so all three hold it. The
    test holds the read end: it sees end-of-file only once every one of
    them has exited, because a process drops its fds the moment it dies.

    Asking the process table instead (``os.killpg(pgid, 0)``) is not
    enough: killed children stay there as zombies until their new parent
    reaps them. Orphans go to PID 1 (or a subreaper), and how soon that
    happens is up to the machine -- some container inits take a second or
    more, and a container whose PID 1 never reaps keeps them for ever.
    """

    def __init__(self, tmp_path: Path) -> None:
        """Make the FIFO and the marker file the command will create."""
        self._fifo = tmp_path / "witness.fifo"
        self._ready = tmp_path / "ready"
        os.mkfifo(self._fifo)
        self._fd = -1

    @property
    def command(self) -> str:
        """Return the shell text for a command that leaves a child running."""
        return f"exec 3> {self._fifo}; touch {self._ready}; sleep 30 & sleep 30"

    def __enter__(self) -> GroupWitness:
        """Open the read end, so the command's open for writing does not block."""
        self._fd = os.open(self._fifo, os.O_RDONLY | os.O_NONBLOCK)
        return self

    def __exit__(self, *_exc: object) -> None:
        """Close the read end."""
        os.close(self._fd)

    def started(self) -> bool:
        """Return whether the command has opened the FIFO (and so is running)."""
        return self._ready.exists()

    def all_gone(self) -> bool:
        """Return whether every writer has gone within ``GONE_LIMIT_SECONDS``."""
        deadline = time.monotonic() + GONE_LIMIT_SECONDS
        while (left := deadline - time.monotonic()) > 0:
            readable, _, _ = select.select([self._fd], [], [], left)
            if readable and os.read(self._fd, 1) == b"":
                return True
        return False


class TestLogNotifier:
    """The log notifier appends JSON lines."""

    def test_log_notifier_appends_json_lines(self, tmp_path: Path) -> None:
        """Two sends write two lines, next to the config file when the path is relative."""
        notifier = build(tmp_path, "{type: log, path: logs/alerts.log}")

        async def main() -> None:
            """Send two alerts."""
            await notifier.send(ALERT)
            await notifier.send(OTHER)

        pynet.loop.run(main())
        lines = (tmp_path / "logs" / "alerts.log").read_text(encoding="utf-8").splitlines()
        assert [json.loads(line) for line in lines] == [ALERT, OTHER]

    def test_log_notifier_unwritable_path_is_a_notify_error(self, tmp_path: Path) -> None:
        """A path under a file cannot be written: the send fails cleanly."""
        (tmp_path / "file").write_text("x", encoding="utf-8")
        notifier = build(tmp_path, "{type: log, path: file/alerts.log}")
        with pytest.raises(NotifyError, match="cannot write"):
            pynet.loop.run(notifier.send(ALERT))


class TestCommandNotifier:
    """The command notifier feeds the alert to a process."""

    def test_command_notifier_gets_alert_on_stdin(self, tmp_path: Path) -> None:
        """The command's stdin holds the alert JSON."""
        notifier = build(tmp_path, f"{{type: command, command: 'cat > {tmp_path}/out.json'}}")
        pynet.loop.run(notifier.send(ALERT))
        assert json.loads((tmp_path / "out.json").read_text(encoding="utf-8")) == ALERT

    def test_command_notifier_list_form(self, tmp_path: Path) -> None:
        """A list command runs without a shell."""
        notifier = build(tmp_path, f"{{type: command, command: [tee, {tmp_path}/out.json]}}")
        pynet.loop.run(notifier.send(ALERT))
        assert json.loads((tmp_path / "out.json").read_text(encoding="utf-8")) == ALERT

    def test_command_notifier_nonzero_exit(self, tmp_path: Path) -> None:
        """A failing command reports its exit code and last stderr line."""
        notifier = build(tmp_path, "{type: command, command: 'echo boom >&2; exit 3'}")
        with pytest.raises(NotifyError) as caught:
            pynet.loop.run(notifier.send(ALERT))
        assert f"exited {EXIT_CODE}" in str(caught.value)
        assert "boom" in str(caught.value)

    def test_command_notifier_that_ignores_stdin_reports_its_exit(self, tmp_path: Path) -> None:
        """A command that exits without reading the alert still reports its own exit code.

        The alert is bigger than a pipe holds, so the write is still going
        when the command exits and the pipe breaks -- every time, however
        busy the machine. That broken pipe is not the failure to report.
        """
        notifier = build(tmp_path, "{type: command, command: 'echo boom >&2; exit 3'}")
        big = {**ALERT, "message": "x" * BIGGER_THAN_A_PIPE}
        with pytest.raises(NotifyError) as caught:
            pynet.loop.run(notifier.send(big))
        assert str(caught.value) == f"command exited {EXIT_CODE}: boom"

    def test_command_notifier_missing_program(self, tmp_path: Path) -> None:
        """A program that does not exist is a failed send."""
        notifier = build(tmp_path, f"{{type: command, command: [{tmp_path}/nope]}}")
        with pytest.raises(NotifyError, match="cannot start command"):
            pynet.loop.run(notifier.send(ALERT))

    def test_command_notifier_timeout_kills_group(self, tmp_path: Path) -> None:
        """A slow command is killed with its children when the timeout passes."""
        with GroupWitness(tmp_path) as witness:
            notifier = build(
                tmp_path, f"{{type: command, timeout: 1s, command: '{witness.command}'}}"
            )
            started = time.monotonic()
            with pytest.raises(NotifyError) as caught:
                pynet.loop.run(notifier.send(ALERT))
            assert str(caught.value) == "command timed out after 1s"
            assert time.monotonic() - started < TIMEOUT_LIMIT_SECONDS
            assert witness.started()
            assert witness.all_gone(), "a child of the command is still alive"

    def test_command_notifier_cancel_kills_group(self, tmp_path: Path) -> None:
        """Cancelling a send kills the command and everything it started."""
        with GroupWitness(tmp_path) as witness:
            notifier = build(tmp_path, f"{{type: command, command: '{witness.command}'}}")

            async def main() -> None:
                """Start a send, wait for the command to run, then cancel it."""
                task = pynet.loop.spawn(notifier.send(ALERT), name="send")
                deadline = time.monotonic() + START_LIMIT_SECONDS
                while not witness.started() and time.monotonic() < deadline:
                    await pynet.loop.sleep(POLL_SECONDS)
                task.cancel()
                with pytest.raises(pynet.loop.Cancelled):
                    await task

            pynet.loop.run(main())
            assert witness.started()
            assert witness.all_gone(), "a child of the command is still alive"
