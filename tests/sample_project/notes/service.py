"""The rules of the notes: a title is needed and is unique."""
from .store import NoteStore


class NoteError(ValueError):
    pass


class NoteService:
    def __init__(self, store: NoteStore):
        self.store = store

    def add(self, title: str, body: str = "") -> dict:
        title = title.strip()
        if not title:
            raise NoteError("a note needs a title")
        notes = self.store.load()
        if any(n["title"] == title for n in notes):
            raise NoteError(f"a note named {title!r} already exists")
        note = {"id": max((n["id"] for n in notes), default=0) + 1, "title": title, "body": body}
        notes.append(note)
        self.store.save(notes)  # one write per added note
        return note

    def all(self) -> list[dict]:
        return self.store.load()

    def find(self, word: str) -> list[dict]:
        word = word.lower()
        return [n for n in self.store.load() if word in n["title"].lower() or word in n["body"].lower()]

    def delete(self, note_id: int) -> None:
        notes = self.store.load()
        kept = [n for n in notes if n["id"] != note_id]
        if len(kept) == len(notes):
            raise NoteError(f"no note with id {note_id}")
        self.store.save(kept)
