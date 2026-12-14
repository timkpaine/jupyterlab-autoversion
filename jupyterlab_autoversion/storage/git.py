"""Git revision store implemented with fsspec."""

import importlib.util
import json
import os
import os.path

import fsspec
from git import InvalidGitRepositoryError, NoSuchPathError, Repo

from .core import Version, VersionedStore

DEFAULT_PATH = ".autoversion"
DEFAULT_NAME = "jupyterlab-autoversion"
DEFAULT_EMAIL = "jupyterlab-autoversion@users.noreply.github.com"


def git_store(path=None):
    """Open the git revision store at ``path`` (``.autoversion`` in the current directory by default)."""
    path = os.path.abspath(path or DEFAULT_PATH)
    repo = _open_repository(path)

    if not repo.bare:
        # Repositories created by earlier releases keep their working tree: fsspec's git
        # filesystems either cannot write at all or require a bare repository, so these
        # continue to be written and committed with GitPython.
        return WorkingTreeStore(fsspec.filesystem("file", auto_mkdir=True), repo)

    fs, writable = _open_git_filesystem(path, _head_ref(repo))
    return GitStore(fs, writable=writable)


def _open_repository(path):
    if not os.path.exists(path) or (os.path.isdir(path) and not os.listdir(path)):
        repo = Repo.init(path, bare=True)
        _set_identity(repo)
        return repo
    try:
        return Repo(path)
    except (InvalidGitRepositoryError, NoSuchPathError) as e:
        raise ValueError(f"jupyterlab_autoversion storage is not a git repository: {path}") from e


def _set_identity(repo):
    """Give a new repository an identity so commits work without a global git config."""
    with repo.config_writer() as config:
        if not config.has_option("user", "name"):
            config.set_value("user", "name", DEFAULT_NAME)
        if not config.has_option("user", "email"):
            config.set_value("user", "email", DEFAULT_EMAIL)


def _head_ref(repo):
    try:
        return repo.head.reference.name
    except TypeError:  # detached HEAD
        branches = list(repo.heads)
        return branches[0].name if branches else "main"


def _open_git_filesystem(path, ref):
    """Return an fsspec filesystem over the repository and whether it can be written."""
    if importlib.util.find_spec("fsspec_rs") is not None:
        return fsspec.filesystem("git-rs", path=path, ref=ref, writable=True), True

    try:
        return fsspec.filesystem("git", path=path, ref=ref), False
    except ImportError as e:
        raise RuntimeError("the jupyterlab_autoversion git backend requires fsspec-rs") from e


class GitStore(VersionedStore):
    """Revision store for bare git repositories, written through git-rs."""

    def __init__(self, fs, root="", writable=True):
        super().__init__(fs, root)
        self.writable = writable

    def _write(self, key, data, message):
        if not self.writable:
            raise RuntimeError("writing notebook revisions to git requires fsspec-rs")
        super()._write(key, data, message)


class WorkingTreeStore(GitStore):
    """Revision store for git repositories that predate fsspec support.

    Revisions committed by earlier releases live in ``<id>/NOTEBOOK`` and are tagged
    ``<id>-<version>``; those are still listed and readable. New revisions are written
    to the working tree and committed with GitPython.
    """

    def __init__(self, fs, repo):
        super().__init__(fs, root=repo.working_tree_dir)
        self.repo = repo

    def versions(self, id):
        stored = super().versions(id)
        known = {version.version for version in stored}
        tagged = [version for version in self._tag_versions(id) if version.version not in known]
        return sorted(stored + tagged, key=lambda version: version.version, reverse=True)

    def _tag_versions(self, id):
        versions = []
        for tag in self.repo.tags:
            if not tag.name.startswith(f"{id}-"):
                continue
            suffix = tag.name.rsplit("-", 1)[-1]
            if not suffix.isdigit():
                continue
            versions.append(
                Version(
                    id=id,
                    version=int(suffix),
                    timestamp=tag.commit.committed_date * 1000,
                    key=f"{id}/NOTEBOOK",
                    token=tag.commit.hexsha,
                    ref=tag.name,
                )
            )
        return versions

    def _write(self, key, data, message):
        super()._write(key, data, message)
        self.repo.index.add([key])
        self.repo.index.commit(message)

    def _read(self, version):
        if version.ref is not None:
            notebook = json.loads(self.repo.git.show(f"{version.ref}:{version.key}"))
            return {"id": version.id, "version": version.version, "notebook": notebook}
        return super()._read(version)
