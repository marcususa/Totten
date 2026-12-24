import unittest

from gui.app_state import (
    catalog_state,
    dispatch_to_catalog_analysis,
    dispatch_to_mixed_analysis,
    dispatch_to_patterns_analysis,
    mixed_state,
    patterns_state,
    record_active_selection,
    resolve_active_selection,
)


class WorkspaceSelectionTests(unittest.TestCase):
    def test_explicit_focus_takes_precedence_over_index_and_resolves_wrappers(self):
        first_game = object()
        focused_game = object()
        games = [
            {"game_object": first_game},
            {"game_object": focused_game},
        ]

        selected_game, selected_index = resolve_active_selection(
            games,
            focused_game=focused_game,
            active_index=0,
        )

        self.assertIs(selected_game, games[1])
        self.assertEqual(selected_index, 1)

    def test_index_is_used_when_no_focus_is_available(self):
        games = [object(), object()]

        selected_game, selected_index = resolve_active_selection(games, active_index=1)

        self.assertIs(selected_game, games[1])
        self.assertEqual(selected_index, 1)

    def test_recording_selection_updates_focus_and_index(self):
        first_game = object()
        focused_game = object()
        games = [
            {"game_object": first_game},
            {"game_object": focused_game},
        ]
        workspace_state = {"active_games": games, "active_focus": games[0], "active_index": 0}

        record_active_selection(workspace_state, focused_game)

        self.assertIs(workspace_state["active_focus"], games[1])
        self.assertEqual(workspace_state["active_index"], 1)

    def test_all_workspace_routes_keep_focus_when_game_is_wrapped(self):
        routes = (
            (dispatch_to_catalog_analysis, catalog_state),
            (dispatch_to_mixed_analysis, mixed_state),
            (dispatch_to_patterns_analysis, patterns_state),
        )

        for dispatch, workspace_state in routes:
            with self.subTest(dispatch=dispatch.__name__):
                previous_state = workspace_state.copy()
                games = [{"game_object": object()}, {"game_object": object()}]
                focused_game = games[1]["game_object"]

                try:
                    self.assertTrue(dispatch(games, focused_game=focused_game))
                    self.assertIs(workspace_state["active_focus"], games[1])
                    self.assertEqual(workspace_state["active_index"], 1)
                finally:
                    workspace_state.clear()
                    workspace_state.update(previous_state)


if __name__ == "__main__":
    unittest.main()