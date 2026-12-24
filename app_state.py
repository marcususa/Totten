# gui/app_state.py

# ==========================================
# Centralized State Hub & Routing Dispatcher
# ==========================================

catalog_state = {
    "active_games": None,
    "active_focus": None,
    "active_index": 0,
    "current_filename": "PolgarJ.pgn",
    "source_origin": "search_catalog_workspace"
}

mixed_state = {
    "active_games": None,
    "active_focus": None,
    "active_index": 0,
    "current_filename": "mixed_analysis.pgn",
    "source_origin": "edit_workspace"
}

patterns_state = {
    "active_games": None,
    "active_focus": None,
    "active_index": 0,
    "target_piece": "N",
    "current_filename": None,
    "source_origin": "patterns_workspace"
}


def _resolve_game_reference(game):
    if isinstance(game, dict):
        for key in ("game_object", "game", "game_obj", "node", "pgn", "item", "target_game"):
            if game.get(key) is not None:
                return _resolve_game_reference(game[key])

    root = getattr(game, "root", None)
    if callable(root):
        try:
            return root()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass
    return game


def _same_game(first, second):
    first = _resolve_game_reference(first)
    second = _resolve_game_reference(second)
    if first is second:
        return True
    try:
        return first == second
    except Exception:
        return False


def resolve_active_selection(games, focused_game=None, active_index=None):
    """Returns a game's list entry and index, preferring focus over a saved index."""
    games = list(games or [])
    if not games:
        return None, None

    if focused_game is not None:
        for index, game in enumerate(games):
            if _same_game(game, focused_game):
                return game, index

    try:
        index = int(active_index)
    except (TypeError, ValueError):
        index = 0
    if not 0 <= index < len(games):
        index = 0
    return games[index], index


def record_active_selection(workspace_state, game):
    """Stores the focused game and its matching index in a workspace state bucket."""
    if not isinstance(workspace_state, dict):
        return None

    games = workspace_state.get("active_games") or []
    workspace_state["active_focus"] = game
    if game is None:
        return workspace_state.get("active_index")

    for index, active_game in enumerate(games):
        if _same_game(active_game, game):
            workspace_state["active_focus"] = active_game
            workspace_state["active_index"] = index
            return index
    return workspace_state.get("active_index")


def _set_workspace_games(workspace_state, games_list, focused_game, source_origin):
    cleaned = list(games_list)
    selected_game, selected_index = resolve_active_selection(cleaned, focused_game, 0)
    workspace_state["active_games"] = cleaned
    workspace_state["active_focus"] = selected_game
    workspace_state["active_index"] = selected_index
    workspace_state["source_origin"] = source_origin


# Active route tracking so theme refresh rebuilds ONLY the active workspace
current_workspace_key = "analysis"
current_workspace_kwargs = {}

# Global active workspace and window references
app_root = None
app_master = None
left_frame = None
status = None
progress_container = None
progress_bar = None
sidebar_visible = True
show_workspace = None
refresh_sidebar_fn = None
refresh_active_ui_fn = None

workspace = None
mixed_workspace = None
catalog_workspace = None
search_catalog_workspace = None
edit_workspace = None
calendar_workspace = None
patterns_workspace = None
patterns_analysis_workspace = None
transient_workspace = None

# Navigation and event callbacks registry
_navigation_listeners = []


def set_current_workspace(workspace_key, kwargs=None):
    """Records the active workspace key and kwargs for targeted theme refresh."""
    global current_workspace_key, current_workspace_kwargs
    current_workspace_key = workspace_key
    current_workspace_kwargs = dict(kwargs) if isinstance(kwargs, dict) else {}


def refresh_active_ui():
    """Refreshes THEME, the sidebar, and only the active workspace without restarting."""
    if callable(refresh_active_ui_fn):
        return refresh_active_ui_fn()
    return False


def register_nav_listener(callback):
    """Registers a UI router/main window listener to handle view switching requests."""
    if callback not in _navigation_listeners:
        _navigation_listeners.append(callback)


def _trigger_navigation(target_view):
    """Internal dispatcher notifying all registered layout routers to swap views."""
    for listener in _navigation_listeners:
        try:
            listener(target_view)
        except Exception as e:
            print(f"[APP STATE ERROR] Navigation listener failed for target '{target_view}': {e}")


def dispatch_to_catalog_analysis(games_list, focused_game=None):
    """Catches payload from search_catalog_workspace.py and routes to catalog_analysis.py."""
    if not games_list:
        print("[APP STATE WARNING] Catalog analysis requested with empty games list.")
        return False

    cleaned = list(games_list)
    _set_workspace_games(catalog_state, cleaned, focused_game, "search_catalog_workspace")

    print(f"[APP STATE] Routed {len(cleaned)} games from search/catalog to Catalog Analysis.")
    _trigger_navigation("catalog_analysis")
    return True


def dispatch_to_mixed_analysis(games_list, focused_game=None):
    """Catches payload from edit_workspace.py and routes to mixed_analysis.py."""
    if not games_list:
        print("[APP STATE WARNING] Mixed analysis requested with empty games list.")
        return False

    cleaned = list(games_list)
    _set_workspace_games(mixed_state, cleaned, focused_game, "edit_workspace")

    print(f"[APP STATE] Routed {len(cleaned)} games from edit workspace to Mixed Analysis.")
    _trigger_navigation("mixed_analysis")
    return True


def dispatch_to_patterns_analysis(games_list, focused_game=None):
    """Catches payload from patterns_workspace.py and routes to patterns_analysis.py."""
    if not games_list:
        print("[APP STATE WARNING] Patterns analysis requested with empty games list.")
        return False

    cleaned = list(games_list)
    _set_workspace_games(patterns_state, cleaned, focused_game, "patterns_workspace")

    print(f"[APP STATE] Routed {len(cleaned)} games from patterns workspace to Patterns Analysis.")
    _trigger_navigation("patterns_analysis")
    return True


# Legacy helper aliases for backwards compatibility
def set_active_mixed_collection(games_list, focused_game=None):
    dispatch_to_mixed_analysis(games_list, focused_game)


def set_active_patterns_collection(games_list, focused_game=None):
    dispatch_to_patterns_analysis(games_list, focused_game)