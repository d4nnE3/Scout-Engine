"""Get newer match data from the organizers' repository. Only ever moves their copy forward, never changes or deletes ours."""

import os
import subprocess
from pathlib import Path


class CannotUpdate(Exception):
    """Why the data could not be updated, in words the person can act on."""


def git(folder: Path, *words: str) -> str:
    try:
        ran = subprocess.run(["git", "-C", str(folder), *words], capture_output=True, text=True, env=os.environ | {"GIT_TERMINAL_PROMPT": "0"})
    except FileNotFoundError as error:
        raise CannotUpdate("git is not installed, so the data cannot be updated from here.") from error
    if ran.returncode:
        raise CannotUpdate(f"git {words[0]} did not work in {folder}:\n  {ran.stderr.strip() or ran.stdout.strip()}")
    return ran.stdout.strip()


def look(data: Path) -> list[str]:
    """Ask the organizers' repository what is new. Returns the VALORANT files and sheets that would change; downloads none."""
    if not (data / ".git").exists():
        raise CannotUpdate(f"{data} was not copied with git, so it cannot be updated from here.\nDownload the organizers' data again instead.")
    git(data, "fetch", "--quiet")
    ahead, behind = map(int, git(data, "rev-list", "--left-right", "--count", "HEAD...@{upstream}").split())
    if not behind:
        return []
    if ahead:
        raise CannotUpdate(f"{data} has its own commits, so the new data cannot simply be added.\nUpdate that folder yourself, then run: uv run c9hack build")
    changed = git(data, "diff", "--name-only", "--no-renames", "HEAD", "@{upstream}").splitlines()
    return [name for name in changed if name.split("/")[0] in ("val", "val-ability-supplements", "meta")]


def size(data: Path, files: list[str]) -> int:
    """About how many bytes the new match files are, judging by the size of the ones already here."""
    total = 0
    for folder in ("val", "val-ability-supplements"):
        here = [f.stat().st_size for f in (data / folder).glob("*.zst")]
        total += sum(name.startswith(f"{folder}/") and name.endswith(".zst") for name in files) * (sum(here) // len(here) if here else 0)
    return total


def take(data: Path) -> None:
    """Download what `look` found. Stops without changing anything if a file here was edited and would be overwritten."""
    git(data, "merge", "--ff-only", "--quiet", "@{upstream}")
