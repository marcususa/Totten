import subprocess
import tempfile
import unittest
from pathlib import Path

from core.github_sync import (
    GitSyncError,
    configure_sync_remote,
    inspect_repository,
    sync_repository,
)


def run_git(cwd, *args):
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )


class GitHubSyncTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base = Path(self.temp_dir.name)
        self.repo = self.base / "totten"
        self.remote = self.base / "github.git"
        self.repo.mkdir()
        run_git(self.base, "init", "--bare", "--initial-branch=main", str(self.remote))
        run_git(self.repo, "init", "--initial-branch=main")
        run_git(self.repo, "config", "user.name", "Totten Tests")
        run_git(self.repo, "config", "user.email", "totten-tests@example.com")
        (self.repo / "README.md").write_text("initial\n", encoding="utf-8")
        run_git(self.repo, "add", "README.md")
        run_git(self.repo, "commit", "-m", "Initial commit")
        configure_sync_remote(self.repo, str(self.remote))
        run_git(self.repo, "push", "-u", "totten-sync", "main")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_sync_commits_changes_and_pushes_them(self):
        (self.repo / "README.md").write_text("updated\n", encoding="utf-8")
        (self.repo / "new-game.pgn").write_text("[Event \"Test\"]\n", encoding="utf-8")
        preview = inspect_repository(self.repo)

        result = sync_repository(self.repo, "Update catalog", preview.changes)

        self.assertIn("Synced branch 'main'", result)
        self.assertEqual(inspect_repository(self.repo).changes, ())
        remote_file = run_git(self.base, "--git-dir", str(self.remote), "show", "main:new-game.pgn")
        self.assertEqual(remote_file.stdout, '[Event "Test"]\n')

    def test_sync_pushes_a_branch_to_an_empty_remote(self):
        empty_remote = self.base / "empty-github.git"
        run_git(self.base, "init", "--bare", "--initial-branch=main", str(empty_remote))
        configure_sync_remote(self.repo, str(empty_remote))

        sync_repository(self.repo, "Initial Totten sync", expected_changes=())

        remote_file = run_git(self.base, "--git-dir", str(empty_remote), "show", "main:README.md")
        self.assertEqual(remote_file.stdout, "initial\n")

    def test_sync_rebases_on_new_remote_commit_then_pushes_local_changes(self):
        peer = self.base / "peer"
        run_git(self.base, "clone", str(self.remote), str(peer))
        run_git(peer, "config", "user.name", "Remote Editor")
        run_git(peer, "config", "user.email", "remote-editor@example.com")
        (peer / "remote.txt").write_text("from GitHub\n", encoding="utf-8")
        run_git(peer, "add", "remote.txt")
        run_git(peer, "commit", "-m", "Remote change")
        run_git(peer, "push", "origin", "main")

        (self.repo / "local.txt").write_text("from Totten\n", encoding="utf-8")
        preview = inspect_repository(self.repo)
        sync_repository(self.repo, "Local change", preview.changes)

        self.assertTrue((self.repo / "remote.txt").exists())
        self.assertTrue((self.repo / "local.txt").exists())
        final_status = inspect_repository(self.repo)
        self.assertEqual(final_status.ahead, 0)
        self.assertEqual(final_status.behind, 0)

    def test_sync_refuses_changes_after_the_preview(self):
        preview = inspect_repository(self.repo)
        (self.repo / "late.txt").write_text("changed after preview\n", encoding="utf-8")

        with self.assertRaisesRegex(GitSyncError, "changed after the preview"):
            sync_repository(self.repo, "Should not commit", preview.changes)

        self.assertIn("late.txt", run_git(self.repo, "status", "--porcelain").stdout)

    def test_inspect_requires_a_git_repository(self):
        with self.assertRaisesRegex(GitSyncError, "not inside a Git repository"):
            inspect_repository(self.base)

    def test_remote_url_cannot_embed_credentials(self):
        with self.assertRaisesRegex(GitSyncError, "Do not put a password or access token"):
            configure_sync_remote(self.repo, "https://token@github.com/user/repo.git")


if __name__ == "__main__":
    unittest.main()