from pathlib import Path

import chess
import chess.pgn


FEN_CATEGORY = "FEN"
ROOT_DIR = Path(__file__).resolve().parent.parent


def parse_fen_text(text: str):
    """Returns valid named boards and line-specific errors from a FEN text file."""
    positions = []
    errors = []
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        if " | " in line:
            name, fen = line.rsplit(" | ", 1)
            name = name.strip()
        elif "\t" in line:
            name, fen = line.split("\t", 1)
            name = name.strip()
        else:
            name = f"Imported position {len(positions) + 1}"
            fen = line

        try:
            board = chess.Board(fen.strip())
        except ValueError as error:
            errors.append(f"Line {line_number}: {error}")
            continue

        if not board.is_valid():
            errors.append(f"Line {line_number}: position is not a valid chess position")
            continue
        positions.append((name or f"Imported position {len(positions) + 1}", board))

    return positions, errors


def create_fen_game(board: chess.Board, name: str) -> chess.pgn.Game:
    """Wraps a position in a PGN game whose root board is the supplied position."""
    game = chess.pgn.Game()
    game.setup(board)
    title = (name or "FEN Position").strip() or "FEN Position"
    game.headers["Event"] = title
    game.headers["White"] = title
    game.headers["Black"] = "FEN Position"
    game.headers["Result"] = "*"
    return game


def _fen_collection_path() -> Path:
    """Registers the FEN category and returns its PGN file path without creating it."""
    from gui.mixed_collections.edit_constants import (
        CATEGORY_FOLDER_MAP as EDIT_CATEGORY_FOLDER_MAP,
        load_categories_config,
        save_categories_config,
    )
    from gui.mixed_collections.mixed_constants import CATEGORY_FOLDER_MAP as MIXED_CATEGORY_FOLDER_MAP

    categories = load_categories_config()
    category = next((item for item in categories if item.casefold() == FEN_CATEGORY.casefold()), None)
    if category is None:
        category = FEN_CATEGORY
        categories.append(category)

    mapping = EDIT_CATEGORY_FOLDER_MAP.get(category) or MIXED_CATEGORY_FOLDER_MAP.get(category)
    if not mapping or not mapping[0]:
        mapping = ("fen", "fen_positions.pgn")
    EDIT_CATEGORY_FOLDER_MAP[category] = mapping
    MIXED_CATEGORY_FOLDER_MAP[category] = mapping
    save_categories_config(categories)

    return ROOT_DIR / "pgn" / mapping[0] / (mapping[1] or f"{mapping[0]}.pgn")


def append_fen_position(board: chess.Board, name: str, collection_path=None) -> Path:
    """Appends a position as a PGN record in the dedicated FEN collection."""
    if not isinstance(board, chess.Board):
        raise TypeError("board must be a chess.Board")
    if not board.is_valid():
        raise ValueError("position is not a valid chess position")

    path = Path(collection_path) if collection_path is not None else _fen_collection_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    game = create_fen_game(board, name)
    exporter = chess.pgn.StringExporter(headers=True, variations=True, comments=True)
    with path.open("a", encoding="utf-8") as output:
        output.write(game.accept(exporter) + "\n\n")
    return path