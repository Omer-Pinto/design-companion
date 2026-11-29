# Tiny notes

A very small notes service, used only as the project that Design Companion's real tests design a feature for. It is not part of the application.

- `notes/store.py`: notes kept in one JSON file.
- `notes/service.py`: add, list (`all`), find and delete a note, with the rules (a title is needed, titles are unique).
- `notes/cli.py`: `python -m notes.cli add "title" "body"`, `list`, `find <word>`, `delete <id>`.

The feature the tests ask to design is in `FEATURE.md`.
