"""Exercise the Windows bank installer with two isolated worktrees and local TARs."""

import hashlib
import http.server
import io
import json
import os
import shutil
import stat
import subprocess
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Thread


TOOLS = Path(__file__).resolve().parents[1]
DEST = Path("assets/banks/ville")
MARK = ".banque.sha256"
PS = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass"]


def archive(depot, data):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        for name in ("scene.bin", "detail/material.bin"):
            item = tarfile.TarInfo(name)
            item.size = len(data)
            tar.addfile(item, io.BytesIO(data))
    sha = hashlib.sha256(raw.getvalue()).hexdigest()
    filename = f"ville-{sha[:12]}.tar"
    (depot / filename).write_bytes(raw.getvalue())
    return dict(nom="ville", dest=DEST.as_posix(), fichier=filename, sha256=sha,
                octets=len(raw.getvalue()), parts=1, source="fixture")


def manifest(root, bank):
    # No HTTP endpoint, even if a cold download is attempted by mistake.
    spec = {"url": "offline://no-network", "banques": [bank]}
    (root / "assets/banques.json").write_text(json.dumps(spec), encoding="utf-8")


def install(root, *options, fail=False):
    args = PS + [
        "-File", "tools/banques.ps1", "-Depot", root.parent / "depot",
        "-Cache", root.parent / "cache", *options,
    ]
    proc = subprocess.run(args, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors="replace", timeout=60)
    assert (proc.returncode != 0) == fail, (args, proc.returncode, proc.stdout)


def linked(path):
    return bool(path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def check_link(root, spec, data):
    bank = root / DEST
    assert linked(bank)
    assert bank.samefile(root.parent / "cache" / spec["sha256"])
    assert (bank / MARK).read_text().strip() == spec["sha256"]
    assert (bank / "scene.bin").read_bytes() == data


def denied(operation):
    try:
        operation()
    except PermissionError:
        return
    raise AssertionError("A shared bank accepted a write or deletion")


def check_download(root, depot):
    # A cold install with no TAR in the depot must assemble the numbered parts in order.
    bank = archive(depot, b"download")
    path = depot / bank["fichier"]
    data = path.read_bytes()
    path.unlink()
    pieces = {f"/{path.name}.{i:03d}": block for i, block in enumerate((data[:349], data[349:]))}
    requests = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            block = pieces[self.path]
            requests.append(self.path)
            self.send_response(200)
            self.send_header("Content-Length", str(len(block)))
            self.end_headers()
            self.wfile.write(block)

        def log_message(self, *args):
            pass

    with http.server.HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.timeout = 5
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            bank["parts"] = len(pieces)
            spec = {"url": f"http://127.0.0.1:{server.server_port}", "banques": [bank]}
            (root / "assets/banques.json").write_text(json.dumps(spec), encoding="utf-8")
            install(root)
        finally:
            server.shutdown()
            worker.join()
    assert requests == list(pieces)
    check_link(root, bank, b"download")
    assert not list((root.parent / "cache").glob(".stage-*"))


def exercise(base):
    depot = base / "depot"
    depot.mkdir()
    first = archive(depot, b"first")
    second = archive(depot, b"second")
    a, b = base / "work one", base / "work two"
    for root in (a, b):
        (root / "assets").mkdir(parents=True)
        (root / "tools").mkdir()
        for name in ("banques.ps1", "cache_banques.ps1"):
            shutil.copyfile(TOOLS / name, root / "tools" / name)
        manifest(root, first)

    install(a, "-Exclure", "ville")
    assert not (a / DEST).exists() and not (base / "cache").exists()
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(install, (a, b)))
    for root in (a, b):
        check_link(root, first, b"first")
    assert (a / DEST / "scene.bin").samefile(b / DEST / "scene.bin")
    denied(lambda: (a / DEST / "scene.bin").write_bytes(b"edited"))
    denied(lambda: (b / DEST / "detail/material.bin").unlink())
    denied(lambda: (b / DEST / "new.bin").touch())

    # A rejected archive cannot replace a working link or poison the next attempt.
    manifest(a, second)
    path = depot / second["fichier"]
    original = path.read_bytes()
    path.write_bytes(b"x" * len(original))
    install(a, "-Nom", "ville", fail=True)
    check_link(a, first, b"first")
    assert not (base / "cache" / second["sha256"] / MARK).exists()
    path.write_bytes(original)
    install(a, "-Nom", "ville")
    check_link(a, second, b"second")
    check_link(b, first, b"first")

    # Simulate a disk error in one isolated test cache, never through the active link.
    damaged = base / "cache" / second["sha256"]
    assert damaged.resolve() == damaged and not linked(damaged)
    subprocess.run(["icacls.exe", damaged, "/reset", "/T", "/Q"], check=True, timeout=30)
    (damaged / "scene.bin").write_bytes(b"bad")
    install(a, fail=True)
    path.write_bytes(b"x" * len(original))
    install(a, "-Force", fail=True)
    assert (damaged / "scene.bin").read_bytes() == b"bad"
    path.write_bytes(original)
    install(a, "-Force")
    check_link(a, second, b"second")
    denied(lambda: (a / DEST / "scene.bin").write_bytes(b"changed"))
    saved, = damaged.parent.glob(damaged.name + ".invalid-*")
    assert (saved / "scene.bin").read_bytes() == b"bad"

    # Return to the old version without access to the archive.
    manifest(a, first)
    (depot / first["fichier"]).unlink()
    install(a)
    check_link(a, first, b"first")

    install(a, "-Nom", "ville", "-Prive")
    private = a / DEST
    assert not linked(private) and (private / MARK).read_text().strip() == first["sha256"]
    (private / "scene.bin").write_bytes(b"mine")
    install(a)
    assert not linked(private) and (private / "scene.bin").read_bytes() == b"mine"
    check_link(b, first, b"first")

    # Retiring a worktree only detaches managed links. A warm cache still works offline.
    install(a, "-Detacher")
    assert (private / "scene.bin").read_bytes() == b"mine"
    install(b, "-Detacher")
    assert not (b / DEST).exists()
    install(b)
    check_link(b, first, b"first")
    install(b, "-Force")
    check_link(b, first, b"first")

    # Reuse a hand-installed matching link, but never extract into it under -Force.
    outside = a / "outside"
    private.rename(outside)
    subprocess.run(PS + ["-Command",
        "New-Item -ItemType Junction -Path assets/banks/ville -Target (Resolve-Path outside).Path | Out-Null"],
        cwd=a, check=True, timeout=30)
    install(a)
    install(a, "-Prive", fail=True)
    install(a, "-Detacher")
    assert linked(private) and private.samefile(outside)
    manifest(a, second)
    install(a, "-Force", fail=True)
    assert linked(private) and private.samefile(outside)
    assert (outside / MARK).read_text().strip() == first["sha256"]
    assert (outside / "scene.bin").read_bytes() == b"mine"

    # Explicitly rejoin the shared version without losing local edits.
    private.rmdir()
    outside.rename(private)
    manifest(a, first)
    install(a, "-Force")
    check_link(a, first, b"first")
    saved, = private.parent.glob("ville.local-*")
    assert not linked(saved) and (saved / "scene.bin").read_bytes() == b"mine"
    check_download(b, depot)
    check_link(a, first, b"first")

    # Staging a bank for publication must not include the cache metadata.
    install(a, "-Publier", "-Nom", "ville", "-Source", str(a / DEST))
    published, = json.loads((a / "assets/banques.json").read_text(encoding="utf-8-sig"))["banques"]
    staged = depot / published["fichier"]
    assert hashlib.sha256(staged.read_bytes()).hexdigest() == published["sha256"]
    with tarfile.open(staged) as tar:
        assert set(tar.getnames()) == {"scene.bin", "detail/material.bin"}


def detach_links(folder):
    # Never follow a junction when resetting the test ACLs or removing the fixtures.
    for path in folder.iterdir():
        if linked(path):
            if path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_DIRECTORY:
                path.rmdir()
            else:
                path.unlink()
        elif path.is_dir():
            detach_links(path)


def main():
    if os.name != "nt":
        raise SystemExit("This check requires Windows and NTFS.")
    # Let Windows PowerShell locate its own modules even when started under pwsh 7.
    os.environ.pop("PSModulePath", None)
    with tempfile.TemporaryDirectory(prefix="exo banks ") as tmp:
        base = Path(tmp).resolve()
        try:
            exercise(base)
        finally:
            detach_links(base)
            cache = base / "cache"
            if cache.is_dir() and cache.resolve() == cache:
                subprocess.run(["icacls.exe", cache, "/reset", "/T", "/Q"], check=True, timeout=30)
    print("PASS: concurrent banks, ACLs, rollback, private edits, foreign junctions and offline multipart fixture.")


if __name__ == "__main__":
    main()
