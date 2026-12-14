"""Store notebook revisions as objects in any fsspec filesystem."""

import hashlib
import json
import time
from dataclasses import dataclass

VERSION_SUFFIX = ".json"


@dataclass(frozen=True)
class Version:
    """A single stored revision of a notebook."""

    id: str
    version: int
    timestamp: int  # milliseconds since the epoch
    key: str
    token: str  # short content hash, shown where a commit id would otherwise be
    ref: str | None = None  # git ref of a revision stored by an earlier release

    def as_record(self):
        """Return the record consumed by the frontend: token, timestamp, id, version."""
        return [self.token, self.timestamp, self.id, self.version]


def content_id(path):
    """Derive the revision id for a notebook path."""
    return hashlib.sha256(path.encode()).hexdigest()


class VersionedStore:
    """Store notebook revisions as immutable objects in an fsspec filesystem.

    Revisions are written to ``<root>/<id>/versions/<version>-<timestamp>-<hash>.json``
    so every backend only needs ``pipe_file``, ``ls`` and ``cat``: no rewriting of an
    index, no locking and no reliance on backend specific versioning.
    """

    def __init__(self, fs, root=""):
        self.fs = fs
        self.root = root.rstrip("/")

    def _key(self, *parts):
        return "/".join(part for part in (self.root, *parts) if part)

    def _versions_dir(self, id):
        return self._key(id, "versions")

    def _version_key(self, id, version, timestamp, token):
        return self._key(id, "versions", f"{version}-{timestamp}-{token}{VERSION_SUFFIX}")

    def _list(self, id):
        try:
            entries = self.fs.ls(self._versions_dir(id), detail=True)
        except FileNotFoundError:
            return []

        versions = []
        for entry in entries:
            if entry.get("type", "file") != "file":
                continue
            name = entry["name"].rsplit("/", 1)[-1]
            if not name.endswith(VERSION_SUFFIX):
                continue
            try:
                version, timestamp, token = name[: -len(VERSION_SUFFIX)].split("-")
                version, timestamp = int(version), int(timestamp)
            except ValueError:
                continue
            versions.append(
                Version(
                    id=id,
                    version=version,
                    timestamp=timestamp,
                    key=self._version_key(id, version, timestamp, token),
                    token=token,
                )
            )
        return versions

    def versions(self, id):
        """Return every stored revision of ``id``, newest first."""
        return sorted(self._list(id), key=lambda version: version.version, reverse=True)

    def save(self, id, path, notebook):
        """Store ``notebook`` as the next revision of ``id``."""
        version = max((candidate.version for candidate in self.versions(id)), default=-1) + 1
        timestamp = int(time.time() * 1000)
        record = {
            "id": id,
            "path": path,
            "version": version,
            "timestamp": timestamp,
            "notebook": notebook,
        }
        data = json.dumps(record).encode()
        token = hashlib.sha256(data).hexdigest()[:12]
        key = self._version_key(id, version, timestamp, token)
        self._write(key, data, f"{id}-{version}")
        return Version(id=id, version=version, timestamp=timestamp, key=key, token=token)

    def load(self, id, version):
        """Return the stored record for a revision, or ``None`` if it is missing."""
        for candidate in self.versions(id):
            if candidate.version == version:
                return self._read(candidate)
        return None

    def latest(self, id):
        """Return the most recent stored record, or ``None`` if there is none."""
        versions = self.versions(id)
        return self._read(versions[0]) if versions else None

    def _write(self, key, data, message):
        self.fs.makedirs(key.rsplit("/", 1)[0], exist_ok=True)
        self.fs.pipe_file(key, data)

    def _read(self, version):
        data = self.fs.cat(version.key)
        if isinstance(data, str):
            data = data.encode()
        return json.loads(data)
