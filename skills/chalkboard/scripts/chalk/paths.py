"""Where a board's files live. Everything about one board sits next to its JSON."""
import os
from pathlib import Path


def home():
    """The boards folder. Read from the environment on every call so tests can move it."""
    return Path(os.environ.get("CHALKBOARD_HOME", str(Path.home() / "boards")))


class BoardFiles:
    """The set of files that belong to one board, named after its JSON file."""

    def __init__(self, board_json):
        self.json = Path(board_json)
        self.project = self.json.parent.name
        self.topic = self.json.stem
        self.data_js = self._sibling(".data.js")
        self.html = self._sibling(".html")
        self.lock = self._sibling(".lock.json")
        self.user = self._sibling(".user.json")
        self.inbox = self._sibling(".inbox.jsonl")
        self.inbox_pos = self._sibling(".inbox.pos")
        self.listening = self._sibling(".listening")

    def _sibling(self, suffix):
        return self.json.parent / (self.topic + suffix)

    @classmethod
    def find(cls, home_dir, project, topic):
        """The board named by a URL, or None. Only a real board directly under home/<project> counts."""
        for part in (project, topic):
            if not part or part in (".", "..") or any(c in part for c in "/\\\0") or part.startswith("_"):
                return None
        root = Path(home_dir).resolve()
        board_json = (root / project / (topic + ".json")).resolve()
        if board_json.parent.parent != root or not board_json.is_file():
            return None
        return cls(board_json)
