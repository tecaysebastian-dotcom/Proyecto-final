"""Supervisor efímero enviado por SSH. Se ejecuta solo en la Raspberry."""
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
from urllib.request import ProxyHandler, build_opener

def salud(url):
    try:
        with build_opener(ProxyHandler({})).open(url + "/v1/salud", timeout=3) as r:
            return json.load(r) == {"estado": "listo", "version": 1}
    except (OSError, ValueError):
        return False


def supervisar(puente, url):
    try:
        print("TUNEL_OK", flush=True)
        while puente.poll() is None:
            if select.select([sys.stdin], [], [], 3)[0]:
                return 0
            if not salud(url):
                return 42
        return 43
    finally:
        if puente.poll() is None:
            puente.send_signal(signal.SIGINT)
            try:
                puente.wait(timeout=5)
            except subprocess.TimeoutExpired:
                puente.kill()
                puente.wait()


def main():
    import fcntl
    url = f"http://127.0.0.1:{int(sys.argv[1])}"
    casa = Path.home()
    carpeta = casa / "motiondj_31b"
    python = casa / "venvs/tic/bin/python"
    perfiles = casa / "perfiles-motiondj.json"
    if not (os.access(python, os.X_OK) and (carpeta / "puente.py").is_file()
            and perfiles.is_file()):
        return 40
    with (carpeta / "puente.py").open("rb") as bloqueo:
        try:
            fcntl.flock(bloqueo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 41
        for proceso in Path("/proc").glob("[0-9]*/cmdline"):
            try:
                args = proceso.read_bytes().split(b"\0")
            except OSError:
                continue
            if args and b"python" in args[0] and any(
                a.split(b"/")[-1] in (b"puente.py", b"integrador.py", b"raspberry.puente",
                                      b"raspberry.integrador") for a in args[1:]):
                return 41
        if not salud(url):
            return 42
        puente = subprocess.Popen(
            [python, "-B", "puente.py", "--receptor", url, "--perfiles", perfiles, "--distancias"],
            cwd=carpeta, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        return supervisar(puente, url)


if __name__ == "__main__":
    sys.exit(main())
