"""Build the fixture board into .dev-home and print the address that opens it. For checking the page by hand.

  python tests/dev_board.py [--lang en]
"""
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOME = REPO / ".dev-home"
BOARD_PY = REPO / "skills" / "chalkboard" / "scripts" / "board.py"
sys.path.insert(0, str(BOARD_PY.parent))

from chalk import server  # noqa: E402
from chalk.paths import BoardFiles  # noqa: E402


def main():
    board = json.loads((REPO / "tests" / "fixtures" / "board.json").read_text(encoding="utf-8"))
    if "--lang" in sys.argv:
        board["lang"] = sys.argv[sys.argv.index("--lang") + 1]
    target = HOME / "demo" / "board.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.is_file() or "--reset" in sys.argv or "--lang" in sys.argv:
        target.write_text(json.dumps(board, ensure_ascii=False, indent=1), encoding="utf-8")
    env = dict(os.environ, CHALKBOARD_HOME=str(HOME), PYTHONIOENCODING="utf-8")
    env.pop("CHALKBOARD_NO_SERVER", None)
    subprocess.run([sys.executable, str(BOARD_PY), "build", str(target), "--root", str(REPO / "tests" / "fixtures" / "project")], env=env, check=True)
    info = server.read_info(HOME)
    if info:
        print("open: " + server.open_url(info, BoardFiles(target)))
    print("wait: CHALKBOARD_HOME=%s python %s wait %s --timeout 60" % (HOME, BOARD_PY, target))


if __name__ == "__main__":
    main()
