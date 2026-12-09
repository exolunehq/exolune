"""Install the optional cockpit runtime on first use, then run it inside the game's Windows job."""

import hashlib
import msvcrt
import os
import subprocess
import sys
import time
import venv
from pathlib import Path

from bridge import Bridge


def runtime(root):
    directory = Path(__file__).resolve().parent
    requirements = directory / "requirements.txt"
    revision = hashlib.sha256(requirements.read_bytes()).hexdigest()[:12]
    env = root / ("python-" + revision)
    python = env / "Scripts" / "python.exe"
    root.mkdir(parents=True, exist_ok=True)
    with (root / "install.lock").open("a+b") as lock:
        while True:
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(0.25)
        ready = env / "ready"
        if not (ready.is_file() and python.is_file()):
            venv.EnvBuilder(with_pip=True).create(env)
            with (root / "installation.log").open("w", encoding="utf-8") as log:
                subprocess.run(
                    [python, "-m", "pip", "--disable-pip-version-check", "install", "-r", requirements],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=600,
                )
            ready.touch()
    return python


if __name__ == "__main__":
    link = None if sys.argv[1:] == ["--install"] else Bridge(*sys.argv[1:])
    try:
        if link:
            link.call("status\tPréparation du service vocal et des outils…")
        python = runtime(Path(os.environ["LOCALAPPDATA"]) / "Exolune" / "computer-runtime")
        if link:
            subprocess.run([python, "-E", Path(__file__).with_name("worker.py"), *sys.argv[1:]], check=True)
        else:
            print(python)
    except Exception:
        if link:
            link.call(
                "answer\tDémarrage impossible. Vérifiez Python, la connexion et le journal computer-runtime/installation.log."
            )
        raise
