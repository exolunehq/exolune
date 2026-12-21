"""Offline cockpit startup check. Use a disposable venv, local worker and simulated pip."""

import hashlib
import msvcrt
import subprocess
import sys
import tempfile
import venv
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ordinateur"))
import bootstrap


def check(directory):
    root = directory / "runtime"
    requirements = directory / "requirements.txt"
    worker = directory / "worker.py"
    windows = b"fixture==1\r\n"
    requirements.write_bytes(windows)
    env = root / ("python-" + hashlib.sha256(windows).hexdigest()[:12])
    ready = env / "ready"
    events, installs = [], []
    run = subprocess.run

    def offline(command, **options):
        if "pip" in command:
            installs.append(command)
            if len(installs) == 1:
                raise subprocess.CalledProcessError(1, command)
            return
        assert command[-2:] == ["-c", "import worker"] and options["cwd"] == directory
        return run(command, **options)

    with (
        patch.object(bootstrap, "__file__", str(directory / "bootstrap.py")),
        patch.object(venv, "EnvBuilder", return_value=venv.EnvBuilder(with_pip=False)),
        patch.object(subprocess, "run", side_effect=offline),
    ):
        worker.write_text("raise ImportError('incomplete install')", encoding="utf-8")
        # Entering a story never creates an environment or starts pip.
        assert bootstrap.runtime(root, events.append, cached_only=True) is None
        assert not root.exists() and not events and not installs
        for reason in ("Première installation", "Reprise"):
            events.clear()
            try:
                bootstrap.runtime(root, events.append)
            except subprocess.CalledProcessError:
                assert events[0].startswith(reason) and not ready.exists()
            else:
                raise AssertionError("An interrupted or unusable installation was accepted")
        assert "incomplete install" in (root / "installation.log").read_text()
        assert "--force-reinstall" in installs[1]

        worker.write_text("pass", encoding="utf-8")
        python = bootstrap.runtime(root, events.append)
        assert ready.is_file() and python == env / "Scripts" / "python.exe"
        lf = b"fixture==1\n"
        requirements.write_bytes(lf)
        events.clear()
        worker.write_text("raise AssertionError('warm path imported worker twice')", encoding="utf-8")
        assert bootstrap.runtime(root, events.append) == python
        assert bootstrap.runtime(root, events.append, cached_only=True) == python
        assert not events and len(installs) == 3

        # A concurrent LF checkout can finish while this one waits. Prefer
        # its ready installation to an interrupted Windows installation.
        requirements.write_bytes(windows)
        ready.unlink()
        other = root / ("python-" + hashlib.sha256(lf).hexdigest()[:12])
        executable = other / "Scripts" / "python.exe"
        with (root / "install.lock").open("a+b") as owner:
            msvcrt.locking(owner.fileno(), msvcrt.LK_NBLCK, 1)

            def finish(message):
                assert "autre session" in message
                executable.parent.mkdir(parents=True)
                executable.touch()
                (other / "ready").touch()
                msvcrt.locking(owner.fileno(), msvcrt.LK_UNLCK, 1)

            with patch.object(bootstrap.time, "sleep", side_effect=[None]):
                assert bootstrap.runtime(root, finish) == executable
        assert len(installs) == 3


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="exolune-bootstrap-") as folder:
        check(Path(folder))
    print("Cockpit bootstrap passed. Interrupted install, import check, repair and EOL reuse.")
