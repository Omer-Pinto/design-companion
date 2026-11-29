"""The result pages of a design: one self-contained page per accepted step, in the design's folder.

The server calls write_page right after a step is accepted and serves the file at page_path.
"""
from pathlib import Path

from . import Design

PAGES = {"map": "design-map.html", "tasks": "task-breakdown.html"}  # zones has no result page


def page_path(d: Design, step: str) -> Path:
    return d.dir / PAGES[step]


def write_page(d: Design, step: str) -> Path:
    """Write the result page of an accepted step from its last good round; returns the file."""
    path = page_path(d, step)
    path.write_text("<!doctype html><title>result</title>")  # part 4B writes the real pages
    return path
