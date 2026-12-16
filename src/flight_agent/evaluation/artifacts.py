import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from flight_agent.configuration.storage import write_json


@contextmanager
def runner_lock(directory: Path) -> Iterator[None]:
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "runner.lock").open("a+b") as stream:
        stream.seek(0)
        if os.name == "nt":
            from importlib import import_module

            windows_lock = import_module("msvcrt")
            windows_lock.locking(stream.fileno(), windows_lock.LK_NBLCK, 1)
        else:
            from importlib import import_module

            locking = import_module("fcntl")
            locking.flock(stream.fileno(), locking.LOCK_EX | locking.LOCK_NB)
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                windows_lock.locking(stream.fileno(), windows_lock.LK_UNLCK, 1)


def next_attempt(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    ids = [
        int(item.name[8:])
        for item in directory.iterdir()
        if item.is_dir()
        and item.name.startswith("attempt-")
        and item.name[8:].isdigit()
    ]
    target = directory / f"attempt-{max(ids, default=0) + 1:03}"
    target.mkdir()
    return target


def mark_complete(directory: Path, verdict: str, reason: str | None = None) -> None:
    write_json(
        directory / "complete.json", {"verdict": verdict, "infrastructure": reason}
    )
