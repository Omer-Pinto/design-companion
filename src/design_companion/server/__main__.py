"""Start the server: uv run python -m design_companion.server [--host H] [--port N]"""
import argparse

import uvicorn

parser = argparse.ArgumentParser()
parser.add_argument("--host", default="127.0.0.1")
parser.add_argument("--port", type=int, default=8765)
args = parser.parse_args()
uvicorn.run("design_companion.server.app:app", host=args.host, port=args.port)
