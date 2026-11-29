"""Start the server: uv run python -m design_companion.server [--host H]... [--port N]

Listens on every --host given (it may repeat). Default: this machine, and its Tailscale address if there is one
(the private-network 100.x address), so another of the owner's machines can reach it. Never opens a browser.
"""
import argparse
import shutil
import socket
import subprocess
import sys

import uvicorn

from .app import create_app


def private_address() -> list[str]:
    """The Tailscale address of this machine (100.x), or nothing."""
    if not shutil.which("tailscale"):
        return []
    try:
        out = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return []
    found = out.stdout.split()[:1] if out.returncode == 0 else []
    return found if found and found[0].startswith("100.") else []


parser = argparse.ArgumentParser()
parser.add_argument("--host", action="append", help="an address to listen on; repeat for several")
parser.add_argument("--port", type=int, default=8765)
parser.add_argument("--model", help="the model of the sessions the site starts (default: Fable 5.2, falling back to Opus 5.5)")
args = parser.parse_args()
private = [] if args.host else private_address()
if not args.host and not private:
    print("No private-network address found: the site is reachable from this machine only. --host <address> adds another.", flush=True)
sockets = []
for host in args.host or ["127.0.0.1", *private]:
    s = socket.socket()
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, args.port))
    except OSError as e:
        s.close()
        if args.host:  # asked for by name: say so and stop
            for opened in sockets:
                opened.close()
            sys.exit(f"cannot listen on {host}:{args.port}: {e.strerror or e}")
        print(f"skipped {host}: {e.strerror or e}", flush=True)
        continue
    sockets.append(s)
    print(f"Design Companion: http://{host}:{args.port}/app/", flush=True)
uvicorn.Server(uvicorn.Config(create_app(**({"model": args.model} if args.model else {})))).run(sockets=sockets)
