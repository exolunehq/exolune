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


def runtime(root, notify=lambda _: None, cached_only=False):
    directory = Path(__file__).resolve().parent
    requirements = directory / "requirements.txt"
    # Keep the original Windows cache key. Also reuse an LF checkout's
    # runtime when Git checked out the same requirements with different EOLs.
    lf = requirements.read_bytes().replace(b"\r\n", b"\n")
    candidates = [
        root / ("python-" + hashlib.sha256(raw).hexdigest()[:12])
        for raw in (lf.replace(b"\n", b"\r\n"), lf)
    ]
    if cached_only:
        # A local announcement never causes a network installation.
        return next((env / "Scripts" / "python.exe" for env in candidates
                     if (env / "ready").is_file() and (env / "Scripts" / "python.exe").is_file()), None)
    root.mkdir(parents=True, exist_ok=True)
    with (root / "install.lock").open("a+b") as lock:
        waiting = False
        while True:
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if not waiting:
                    notify("Installation en cours dans une autre session. Gardez le jeu ouvert.")
                    waiting = True
                time.sleep(0.25)
        for env in candidates:
            python = env / "Scripts" / "python.exe"
            if (env / "ready").is_file() and python.is_file():
                return python

        env = next((path for path in candidates if path.is_dir()), candidates[0])
        python = env / "Scripts" / "python.exe"
        ready = env / "ready"
        resume = env.is_dir()
        action = "Reprise de l’installation" if resume else "Première installation"
        notify(f"{action} du service de bord. Gardez le jeu ouvert quelques minutes.")
        ready.unlink(missing_ok=True)
        venv.EnvBuilder(with_pip=True).create(env)
        with (root / "installation.log").open("w", encoding="utf-8") as log:
            capture = dict(stdout=log, stderr=subprocess.STDOUT, check=True)
            # A killed pip can leave package metadata before all files exist.
            repair = ["--force-reinstall"] if resume else []
            subprocess.run(
                [python, "-E", "-m", "pip", "--disable-pip-version-check", "install", *repair, "-r", requirements],
                timeout=600,
                **capture,
            )
            notify("Vérification du service de bord…")
            subprocess.run(
                [python, "-E", "-B", "-c", "import worker"], cwd=directory, timeout=90, **capture
            )
        ready.touch()
    return python


if __name__ == "__main__":
    cached_only = sys.argv[-1:] == ["--cached"]
    if cached_only:
        sys.argv.pop()
    link = None if sys.argv[1:] == ["--install"] else Bridge(*sys.argv[1:])

    def status(message):
        if link:
            link.call("status\t" + message)

    try:
        python = runtime(Path(os.environ["LOCALAPPDATA"]) / "Exolune" / "computer-runtime", status, cached_only)
        if python is None:
            sys.exit(0)
        if link:
            status("Démarrage du service de bord…")
            args = [python, "-E", Path(__file__).with_name("worker.py"), *sys.argv[1:]]
            if cached_only:
                args.append("--welcome")
            subprocess.run(args, check=True)
        else:
            print(python)
    except Exception:
        if link:
            link.call(
                "answer\tDémarrage impossible. Vérifiez Python, la connexion et le journal computer-runtime/installation.log."
            )
        raise
