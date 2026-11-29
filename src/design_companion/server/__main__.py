"""Start the server: uv run python -m design_companion.server [--host H]... [--port N]

Listens on every --host given (it may repeat). Default: this machine, and its Tailscale address if there is one
(the private-network 100.x address), so another of the owner's machines can reach it. Never opens a browser.
"""
import argparse
import shutil
import socket
import subprocess

import uvicorn

from .app import create_app


def private_address() -> list[str]:
    """The Tailscale address of this machine, or nothing."""
    if not shutil.which("tailscale"):
        return []
    out = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True)
    return out.stdout.split()[:1] if out.returncode == 0 else []


parser = argparse.ArgumentParser()
parser.add_argument("--host", action="append", help="an address to listen on; repeat for several")
parser.add_argument("--port", type=int, default=8765)
args = parser.parse_args()
hosts = args.host or ["127.0.0.1", *private_address()]
sockets = []
for host in hosts:
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((host, args.port))
    sockets.append(s)
    print(f"Design Companion: http://{host}:{args.port}/app/", flush=True)
uvicorn.Server(uvicorn.Config(create_app())).run(sockets=sockets)
