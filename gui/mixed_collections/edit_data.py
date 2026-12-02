import json
import threading
import urllib.request
import urllib.error
import io
import chess
import chess.pgn
import gui.app_state as state


class EditDataMixin:
    """Handles network requests, background workers, filter states, and table updates."""

    def _toggle_shared_filter(self, mode):
        is_checked = bool(self.filter_vars[mode].get())

        if mode == "All":
            if is_checked:
                for m in ("Blitz", "Rapid", "Standard"):
                    self.filter_vars[m].set(False)
            else:
                # Ensure at least one option stays active if All is unchecked with no specifics
                if not any(self.filter_vars[m].get() for m in ("Blitz", "Rapid", "Standard")):
                    self.filter_vars["All"].set(True)
        else:
            if is_checked:
                self.filter_vars["All"].set(False)
            elif not any(self.filter_vars[m].get() for m in ("Blitz", "Rapid", "Standard")):
                # Revert to All if user unchecks the last specific time control
                self.filter_vars["All"].set(True)

        synced = {m: bool(self.filter_vars[m].get()) for m in ("Blitz", "Rapid", "Standard", "All")}
        self.cc_filters = dict(synced)
        self.lich_filters = dict(synced)

    def _toggle_cc_filter(self, mode):
        if hasattr(self, "filter_vars") and mode in self.filter_vars:
            self.filter_vars[mode].set(not self.filter_vars[mode].get())
            self._toggle_shared_filter(mode)
        else:
            self.cc_filters[mode] = not self.cc_filters.get(mode, False)

    def _toggle_lich_filter(self, mode):
        if hasattr(self, "filter_vars") and mode in self.filter_vars:
            self.filter_vars[mode].set(not self.filter_vars[mode].get())
            self._toggle_shared_filter(mode)
        else:
            self.lich_filters[mode] = not self.lich_filters.get(mode, False)

    def _quick_fetch_cc_last(self):
        if self.cc_saved_username:
            print(f"[DEBUG CHESS.COM] Fetching last game for quick button: {self.cc_saved_username}")
            all_filters = {"Blitz": True, "Rapid": True, "Standard": True, "All": True}
            threading.Thread(
                target=self._worker_fetch_chess_com_batch,
                args=(self.cc_saved_username, all_filters, 1),
                daemon=True
            ).start()

    def _batch_cc_download(self):
        if self.cc_saved_username:
            print(f"[DEBUG CHESS.COM] Batch download (last 100) for {self.cc_saved_username} with filters: {self.cc_filters}")
            threading.Thread(
                target=self._worker_fetch_chess_com_batch,
                args=(self.cc_saved_username, dict(self.cc_filters), 100),
                daemon=True
            ).start()

    def _quick_fetch_lich_last(self):
        if self.lich_saved_username:
            print(f"[DEBUG LICHESS] Fetching last game for quick button: {self.lich_saved_username}")
            all_filters = {"Blitz": True, "Rapid": True, "Standard": True, "All": True}
            threading.Thread(
                target=self._worker_fetch_lichess_batch,
                args=(self.lich_saved_username, all_filters, 1),
                daemon=True
            ).start()

    def _batch_lich_download(self):
        if self.lich_saved_username:
            print(f"[DEBUG LICHESS] Batch download (last 100) for {self.lich_saved_username} with filters: {self.lich_filters}")
            threading.Thread(
                target=self._worker_fetch_lichess_batch,
                args=(self.lich_saved_username, dict(self.lich_filters), 100),
                daemon=True
            ).start()

    def _update_tree_with_games(self, fetched_games):
        for item in self.col_tree.get_children():
            self.col_tree.delete(item)
        self.tree_map.clear()

        self.games_list = fetched_games
        for idx, g in enumerate(fetched_games, start=1):
            if hasattr(g, "headers"):
                w = g.headers.get("White", "Unknown")
                b = g.headers.get("Black", "Unknown")
                r = g.headers.get("Result", "*")
            else:
                w = g.get("white", "Unknown")
                b = g.get("black", "Unknown")
                r = g.get("result", "*")

            item_id = self.col_tree.insert("", "end", values=(idx, w, b, r))
            self.tree_map[item_id] = (g, "online_stream")

    def _worker_fetch_chess_com_batch(self, username, filters, max_count):
        try:
            headers = {"User-Agent": "ChessAppTool/1.0"}
            url = f"https://api.chess.com/pub/player/{username.lower()}/games/archives"
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=10) as resp:
                archives = json.loads(resp.read().decode("utf-8")).get("archives", [])
                if archives:
                    raw_games = []
                    for arch_url in reversed(archives):
                        if len(raw_games) >= max_count * 2:
                            break
                        try:
                            req_month = urllib.request.Request(arch_url, headers=headers)
                            with urllib.request.urlopen(req_month, timeout=10) as month_resp:
                                month_games = json.loads(month_resp.read().decode("utf-8")).get("games", [])
                                raw_games = month_games + raw_games
                        except Exception:
                            continue

                    raw_games = list(reversed(raw_games))
                    parsed = []
                    for g_data in raw_games:
                        if len(parsed) >= max_count:
                            break
                        pgn_text = g_data.get("pgn", "")
                        game_obj = chess.pgn.read_game(io.StringIO(pgn_text)) if pgn_text else chess.pgn.Game()
                        if not pgn_text:
                            game_obj.headers["White"] = g_data.get("white", {}).get("username", username)
                            game_obj.headers["Black"] = g_data.get("black", {}).get("username", username)
                            game_obj.headers["Result"] = "*"

                        if not filters.get("All", True):
                            tc_class = str(g_data.get("time_class", "")).lower()
                            tc_header = game_obj.headers.get("TimeControl", "").lower()
                            tc = f"{tc_class} {tc_header}"
                            match_mode = False
                            if filters.get("Blitz") and ("blitz" in tc or "bullet" in tc):
                                match_mode = True
                            if filters.get("Rapid") and "rapid" in tc:
                                match_mode = True
                            if filters.get("Standard") and ("classical" in tc or "standard" in tc or "daily" in tc):
                                match_mode = True
                            if not match_mode:
                                continue

                        parsed.append(game_obj)

                    final_games = list(parsed)
                    self.after(0, lambda games=final_games: self._update_tree_with_games(games))
        except Exception as e:
            print(f"[DEBUG CHESS.COM ERROR] {e}")

    def _worker_fetch_lichess_batch(self, username, filters, max_count):
        try:
            url = (
                f"https://lichess.org/api/games/user/{username.lower()}"
                f"?max={max_count * 2}&pgnInJson=true&moves=true"
            )
            headers = {
                "Accept": "application/x-ndjson",
                "User-Agent": "ChessAppTool/1.0"
            }
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                parsed = []
                for line in resp:
                    if len(parsed) >= max_count:
                        break
                    decoded = line.decode("utf-8").strip()
                    if not decoded:
                        continue

                    g = json.loads(decoded)
                    speed = g.get("speed", "").lower()

                    if not filters.get("All", False):
                        match_mode = False
                        if filters.get("Blitz") and speed in ("blitz", "bullet"):
                            match_mode = True
                        if filters.get("Rapid") and speed == "rapid":
                            match_mode = True
                        if filters.get("Standard") and speed in ("classical", "correspondence"):
                            match_mode = True
                        if not match_mode:
                            continue

                    pgn_text = g.get("pgn", "")
                    game_obj = chess.pgn.read_game(io.StringIO(pgn_text)) if pgn_text else None
                    if game_obj is None:
                        game_obj = chess.pgn.Game()
                        w_name = g.get("players", {}).get("white", {}).get("user", {}).get("name", "Unknown")
                        b_name = g.get("players", {}).get("black", {}).get("user", {}).get("name", "Unknown")
                        winner = g.get("winner")
                        res = "1-0" if winner == "white" else ("0-1" if winner == "black" else "1/2-1/2")
                        game_obj.headers["White"] = w_name
                        game_obj.headers["Black"] = b_name
                        game_obj.headers["Result"] = res

                    moves_str = g.get("moves", "")
                    if moves_str:
                        board = game_obj.board()
                        node = game_obj
                        for uci_move in moves_str.split():
                            try:
                                move = chess.Move.from_uci(uci_move)
                                if move in board.legal_moves:
                                    board.push(move)
                                    node = node.add_variation(move)
                            except Exception:
                                break

                    parsed.append(game_obj)

                final_games = list(parsed)
                self.after(0, lambda games=final_games: self._update_tree_with_games(games))
        except Exception as e:
            print(f"[DEBUG LICHESS ERROR] {e}")
