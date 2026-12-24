import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


SYNC_REMOTE_NAME = "totten-sync"


class GitSyncError(RuntimeError):
    pass


@dataclass(frozen=True)
class GitSyncStatus:
    repo_root: Path
    branch: str
    remote_url: str | None
    changes: tuple[str, ...]
    ahead: int | None
    behind: int | None


def _safe_output(text: str) -> str:
    return re.sub(r"(?i)(https?://)[^/@\s]+@", r"\1", text.strip())


def _run_git(cwd: Path, *args: str, check: bool = True, timeout: int = 30):
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            env=env,
        )
    except FileNotFoundError as error:
        raise GitSyncError("Git was not found. Install Git and try again.") from error
    except subprocess.TimeoutExpired as error:
        raise GitSyncError("GitHub sync timed out. Check your connection and try again.") from error

    if check and result.returncode:
        detail = _safe_output(result.stderr or result.stdout)
        raise GitSyncError(detail or "Git could not complete the requested operation.")
    return result


def _repository_root(path: Path | str) -> Path:
    location = Path(path).resolve()
    result = _run_git(location, "rev-parse", "--show-toplevel", check=False)
    if result.returncode:
        raise GitSyncError("This folder is not inside a Git repository.")
    return Path(result.stdout.strip()).resolve()


def _display_remote_url(url: str) -> str:
    try:
        parsed = urlsplit(url)
    except ValueError as error:
        raise GitSyncError("Enter a valid GitHub repository URL.") from error
    if parsed.scheme and parsed.netloc:
        host = parsed.hostname or ""
        if parsed.port:
            host = f"{host}:{parsed.port}"
        return urlunsplit((parsed.scheme, host, parsed.path, "", ""))
    if "@" in url and ":" in url:
        return url.split("@", 1)[1]
    return url


def _remote_url(repo_root: Path) -> str | None:
    result = _run_git(
        repo_root,
        "remote",
        "get-url",
        SYNC_REMOTE_NAME,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def inspect_repository(path: Path | str) -> GitSyncStatus:
    repo_root = _repository_root(path)
    branch = _run_git(repo_root, "branch", "--show-current").stdout.strip()
    if not branch:
        raise GitSyncError("Check out a branch before syncing; this repository is in detached HEAD state.")

    remote_url = _remote_url(repo_root)
    changes_output = _run_git(
        repo_root,
        "status",
        "--short",
        "--untracked-files=all",
    ).stdout
    changes = tuple(line[3:] for line in changes_output.splitlines() if line)

    ahead = behind = None
    if remote_url:
        remote_ref = f"refs/remotes/{SYNC_REMOTE_NAME}/{branch}"
        ref_exists = _run_git(
            repo_root,
            "show-ref",
            "--verify",
            "--quiet",
            remote_ref,
            check=False,
        ).returncode == 0
        if ref_exists:
            counts = _run_git(
                repo_root,
                "rev-list",
                "--left-right",
                "--count",
                f"HEAD...{remote_ref}",
            ).stdout.split()
            ahead, behind = (int(counts[0]), int(counts[1]))

    return GitSyncStatus(
        repo_root=repo_root,
        branch=branch,
        remote_url=_display_remote_url(remote_url) if remote_url else None,
        changes=changes,
        ahead=ahead,
        behind=behind,
    )


def configure_sync_remote(path: Path | str, url: str) -> None:
    repo_root = _repository_root(path)
    url = url.strip()
    if not url or "\n" in url or "\r" in url:
        raise GitSyncError("Enter a valid GitHub repository URL.")

    try:
        parsed = urlsplit(url)
    except ValueError as error:
        raise GitSyncError("Enter a valid GitHub repository URL.") from error
    if parsed.scheme in ("http", "https") and parsed.username:
        raise GitSyncError(
            "Do not put a password or access token in the URL. Use Git's credential manager or an SSH key."
        )

    existing_url = _remote_url(repo_root)
    if existing_url:
        _run_git(repo_root, "remote", "set-url", SYNC_REMOTE_NAME, url)
    else:
        _run_git(repo_root, "remote", "add", SYNC_REMOTE_NAME, url)


def _operation_in_progress(repo_root: Path) -> bool:
    for git_path in ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD"):
        path_output = _run_git(repo_root, "rev-parse", "--git-path", git_path).stdout.strip()
        operation_path = Path(path_output)
        if not operation_path.is_absolute():
            operation_path = repo_root / operation_path
        if operation_path.exists():
            return True
    return False


def _remote_has_branch(repo_root: Path, branch: str) -> bool:
    result = _run_git(
        repo_root,
        "ls-remote",
        "--exit-code",
        "--heads",
        SYNC_REMOTE_NAME,
        f"refs/heads/{branch}",
        check=False,
        timeout=120,
    )
    if result.returncode == 2 and not result.stdout.strip():
        return False
    if result.returncode:
        detail = _safe_output(result.stderr or result.stdout)
        raise GitSyncError(detail or "Could not reach the configured GitHub repository.")
    return bool(result.stdout.strip())


def sync_repository(
    path: Path | str,
    commit_message: str,
    expected_changes: tuple[str, ...] | None = None,
) -> str:
    status = inspect_repository(path)
    if not status.remote_url:
        raise GitSyncError("Set your GitHub repository URL before syncing.")
    if _operation_in_progress(status.repo_root):
        raise GitSyncError("Finish the Git operation already in progress before syncing again.")
    if expected_changes is not None and status.changes != tuple(expected_changes):
        raise GitSyncError("Files changed after the preview. Review the updated list and try again.")

    remote_branch_exists = _remote_has_branch(status.repo_root, status.branch)

    if status.changes:
        if not commit_message.strip():
            raise GitSyncError("Enter a commit message before syncing local changes.")
        _run_git(status.repo_root, "add", "--all")
        staged = _run_git(status.repo_root, "diff", "--cached", "--quiet", check=False)
        if staged.returncode == 1:
            _run_git(status.repo_root, "commit", "-m", commit_message.strip())
        elif staged.returncode != 0:
            detail = _safe_output(staged.stderr or staged.stdout)
            raise GitSyncError(detail or "Git could not prepare the changes for sync.")

    if remote_branch_exists:
        try:
            _run_git(
                status.repo_root,
                "pull",
                "--rebase",
                SYNC_REMOTE_NAME,
                status.branch,
                timeout=120,
            )
        except GitSyncError as error:
            if _operation_in_progress(status.repo_root):
                raise GitSyncError(
                    "Git stopped during rebase, usually because of conflicting edits. Resolve the conflict "
                    "in a Git client, then sync again.\n\n" + str(error)
                ) from error
            raise

    _run_git(
        status.repo_root,
        "push",
        SYNC_REMOTE_NAME,
        f"HEAD:refs/heads/{status.branch}",
        timeout=120,
    )
    return f"Synced branch '{status.branch}' to GitHub."