import json
from pathlib import Path
import threading
import chess.pgn
from core.db_backend import USE_DUCKDB, connect_db, ensure_catalog_schema, get_db_path
from gui.statusbar import set_status_message


class CatalogGameBuilder(chess.pgn.GameBuilder):
    def handle_error(self, error):
        if str(error).startswith("unsupported variant:"):
            self.game.errors.append(error)
        else:
            super().handle_error(error)


CATALOG_ROOT = Path(__file__).resolve().parent.parent
DB_Path = get_db_path(CATALOG_ROOT)
PGN_Path = CATALOG_ROOT / "personal_catalog.pgn"


def read_pgn_game(pgn_file):
    return chess.pgn.read_game(pgn_file, Visitor=CatalogGameBuilder)


def get_header(headers, key, default="Unknown"):
    if not headers:
        return default
    if key in headers:
        return headers[key]
    lower_key = key.lower()
    for k, v in headers.items():
        if k.lower() == lower_key:
            return v
    return default


def is_supported_game(game):
    try:
        game.board()
    except ValueError as error:
        print(f"[Catalog Builder] Skipping unsupported game: {error}")
        return False
    return True


def catalog_pgns(filename, progress_callback=None):
    """
    Parses a PGN file and appends its games directly into the database (DuckDB or SQLite3)
    and personal_catalog.pgn with live progress updates.
    """
    path_to_import = Path(filename)
    if not path_to_import.exists():
        return 0

    file_size = path_to_import.stat().st_size
    if file_size == 0:
        file_size = 1

    ensure_catalog_schema(DB_Path)
    con = connect_db(DB_Path)

    # Get current max index to append properly
    max_idx_res = con.execute("SELECT MAX(game_index) FROM catalog_headers").fetchone()
    start_idx = (max_idx_res[0] + 1) if max_idx_res and max_idx_res[0] is not None else 0

    added_count = 0
    games_to_insert = []

    set_status_message("Building catalog database...")

    with open(path_to_import, "r", encoding="utf-8", errors="replace") as f_in, \
            open(PGN_Path, "a", encoding="utf-8") as f_out:

        while True:
            game = read_pgn_game(f_in)
            if game is None:
                break

            if not is_supported_game(game):
                continue

            if not any(True for _ in game.mainline_moves()):
                continue

            # Export game string back to permanent pgn file for lazy-loading boards later if needed
            exporter = chess.pgn.StringExporter(headers=True, variations=True, comments=True)
            pgn_string = game.accept(exporter)
            f_out.write(pgn_string + "\n\n")

            headers = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in game.headers.items()}
            eco = get_header(headers, "ECO", "A00")
            opening = get_header(headers, "Opening", "Unknown")
            variation = get_header(headers, "Variation", "")
            white = get_header(headers, "White", "Unknown")
            black = get_header(headers, "Black", "Unknown")

            current_idx = start_idx + added_count
            games_to_insert.append((
                current_idx,
                eco,
                opening,
                variation,
                white,
                black,
                json.dumps(headers),
                pgn_string
            ))
            added_count += 1

    # Signal Phase 1 is done, moving to DB save
    if progress_callback:
        progress_callback("phase_1_complete")

    # Batch insert into database
    if games_to_insert:
        set_status_message("Saving to database...")
        con.executemany("""
                INSERT INTO catalog_headers (game_index, eco, opening, variation, white, black, headers_json, pgn_text)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, games_to_insert)

    con.close()

    if progress_callback:
        progress_callback("phase_2_complete")

    backend_name = "DuckDB" if USE_DUCKDB else "SQLite3"
    print(f"[Catalog Builder] Successfully ingested {added_count} games into {backend_name}.")
    return added_count


def run_import_in_background(filename, tk_root=None, on_complete_callback=None, progress_callback=None,
                             on_error_callback=None):
    """
    Runs catalog_pgns in a background daemon thread with smooth progress callbacks
    after shifting the active view to the search catalog workspace.
    """
    try:
        from gui.catalog_workspace import show_workspace
        show_workspace("search_catalog")
    except ImportError as e:
        print(f"[Workspace router] Could not switch view before import: {e}")

    def worker():
        try:
            count = catalog_pgns(filename, progress_callback=progress_callback)
            if on_complete_callback:
                if tk_root and hasattr(tk_root, "after"):
                    tk_root.after(0, lambda: on_complete_callback(count))
                else:
                    on_complete_callback(count)
        except Exception as e:
            print(f"[Error] Cataloging failed in background: {e}")
            if on_error_callback:
                if tk_root and hasattr(tk_root, "after"):
                    tk_root.after(0, lambda error=e: on_error_callback(error))
                else:
                    on_error_callback(e)
            else:
                set_status_message("Import failed.")

    import_thread = threading.Thread(target=worker, daemon=True)
    import_thread.start()
