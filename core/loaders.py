"""File loader with transparent local cache.

load_file(filename) -> LoadResult

1. Fresh cache hit if cache age < CACHE_TTL_SECONDS.
2. Otherwise try GitHub. Success -> write cache.
3. On network failure, serve stale cache if it exists.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from core.config import ALL_NOTE_FILES, CACHE_DIR, CACHE_TTL_SECONDS
from utils.github import GitHubFetchError, fetch_file


@dataclass
class LoadResult:
    filename: str
    text: str
    source: str
    fetched_at: float
    error: Optional[str] = None
    # Git blob id of the file as GitHub stores it ("" when unknown). It names
    # one exact version of the file, which is how a Trading brief cites the
    # research it was built on -- see core/freshness.py.
    blob_sha: str = ""


def git_blob_sha(data):
    """Git's blob id for `data` (bytes): sha1 of b"blob <len>\\0" + data.

    The same value GitHub shows as a file's blob SHA. Computed locally, so no
    extra request is needed to know which version of a file is on screen.
    """
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _cache_path(filename):
    safe = filename.replace("/", "__")
    return CACHE_DIR / safe


def _read_cache_entry(filename):
    """(text, mtime, blob_sha) for the cached copy, or None.

    The cache file holds the bytes GitHub served, so the blob id is computed
    from them. The text handed to the app has its line endings normalised to
    "\\n", exactly as before. Copies written by an older version of this
    module on Windows carry "\\r\\r\\n" line endings (text-mode writes turned
    each "\\r\\n" into "\\r\\r\\n"); those are repaired on the way in.
    """
    p = _cache_path(filename)
    if not p.exists():
        return None
    try:
        raw = p.read_bytes()
        mtime = p.stat().st_mtime
    except OSError:
        return None
    if b"\r\r\n" in raw:
        raw = raw.replace(b"\r\r\n", b"\r\n")
    text = raw.decode("utf-8", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text, mtime, git_blob_sha(raw)


def _read_cache(filename):
    entry = _read_cache_entry(filename)
    if entry is None:
        return None
    return entry[0], entry[1]


def _write_cache(filename, text):
    """Store the file byte for byte (no newline translation)."""
    p = _cache_path(filename)
    try:
        p.write_bytes(text.encode("utf-8"))
    except OSError:
        pass


# Refresh bookkeeping. invalidate_cache() bumps _GENERATION; a cached copy is
# served as fresh only if this process downloaded it in the current
# generation (or no refresh has been asked for yet). A counter, not a
# timestamp comparison: file times and time.time() do not tick together on
# Windows. Stale copies stay on disk as the fallback for a failed fetch, so an
# explicit refresh can never leave the app with less than it had.
_GENERATION = 0
_FETCHED_IN = {}    # filename -> generation in which it was last downloaded


def invalidate_cache():
    """Make the next load of every file go to GitHub.

    Called by the sidebar's "Refresh from GitHub". Without it a refresh within
    CACHE_TTL_SECONDS of the last download was answered from the disk cache
    and never reached GitHub.
    """
    global _GENERATION
    _GENERATION += 1


def load_file(filename, *, force_refresh=False):
    now = time.time()
    cache = _read_cache_entry(filename)
    if not force_refresh and cache is not None:
        text, mtime, sha = cache
        current = _FETCHED_IN.get(filename, 0) >= _GENERATION
        if now - mtime < CACHE_TTL_SECONDS and current:
            return LoadResult(filename=filename, text=text, source="cache",
                              fetched_at=mtime, blob_sha=sha)
    try:
        text = fetch_file(filename)
        _write_cache(filename, text)
        _FETCHED_IN[filename] = _GENERATION
        return LoadResult(filename=filename, text=text, source="github", fetched_at=now,
                          blob_sha=git_blob_sha(text.encode("utf-8")))
    except GitHubFetchError as exc:
        if cache is not None:
            text, mtime, sha = cache
            return LoadResult(filename=filename, text=text, source="cache-stale",
                              fetched_at=mtime, error=str(exc), blob_sha=sha)
        return LoadResult(filename=filename, text="", source="cache-stale",
                          fetched_at=0.0, error=str(exc))


def load_many(filenames, *, force_refresh=False):
    out = []
    for name in filenames:
        if not name:
            continue
        out.append(load_file(name, force_refresh=force_refresh))
    return out


def load_all_notes(*, force_refresh=False):
    return load_many(ALL_NOTE_FILES, force_refresh=force_refresh)
