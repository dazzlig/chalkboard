"""Fixture source for chalkboard tests. Line numbers are referenced by tests/fixtures/board.json."""

def read_board(value):
    """Step: read board."""
    return value

def check_strokes(value):
    """Step: check strokes."""
    return value

def write_files(value):
    """Step: write files."""
    return value

def hash_sources(value):
    """Step: hash sources."""
    return value

def serve_board(value):
    """Step: serve board."""
    return value

def load_page(value):
    """Step: load page."""
    return value

PIPELINE = [read_board, check_strokes, write_files, hash_sources, serve_board, load_page]

# padding line 29
# padding line 30
