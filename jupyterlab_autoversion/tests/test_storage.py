import json
import subprocess
import uuid

import fsspec
import pytest
from git import Repo

from jupyterlab_autoversion.storage import create_store
from jupyterlab_autoversion.storage.core import VersionedStore, content_id
from jupyterlab_autoversion.storage.git import GitStore, WorkingTreeStore, git_store
from jupyterlab_autoversion.storage.hook import save_notebook

NOTEBOOK = {"cells": [], "metadata": {}, "nbformat": 4, "nbformat_minor": 5}


def notebook(source):
    return {
        "cells": [
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": source,
            }
        ],
        "metadata": {},
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def memory_store():
    return VersionedStore(fsspec.filesystem("memory", skip_instance_cache=True), root=uuid.uuid4().hex)


def git_commits(path):
    git_dir = path / ".git" if (path / ".git").exists() else path
    return subprocess.run(
        ["git", "--git-dir", str(git_dir), "log", "--format=%s"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split("\n")[:-1]


def init_working_tree(path):
    repo = Repo.init(path)
    with repo.config_writer() as config:
        config.set_value("user", "name", "test")
        config.set_value("user", "email", "test@example.com")
    return repo


class TestVersionedStore:
    def test_saves_every_revision(self):
        store = memory_store()
        id = content_id("notebook.ipynb")

        first = store.save(id, "notebook.ipynb", NOTEBOOK)
        second = store.save(id, "notebook.ipynb", notebook("x = 1"))

        assert (first.version, second.version) == (0, 1)
        assert [version.version for version in store.versions(id)] == [1, 0]
        assert first.token != second.token

    def test_load_and_latest(self):
        store = memory_store()
        id = content_id("notebook.ipynb")
        store.save(id, "notebook.ipynb", NOTEBOOK)
        store.save(id, "notebook.ipynb", notebook("x = 1"))

        assert store.load(id, 0)["notebook"] == NOTEBOOK
        assert store.load(id, 1)["notebook"] == notebook("x = 1")
        assert store.load(id, 2) is None
        assert store.latest(id)["notebook"] == notebook("x = 1")

    def test_unknown_id(self):
        store = memory_store()

        assert store.versions("missing") == []
        assert store.load("missing", 0) is None
        assert store.latest("missing") is None

    def test_ignores_foreign_objects(self):
        fs = fsspec.filesystem("memory", skip_instance_cache=True)
        id = content_id("notebook.ipynb")
        root = uuid.uuid4().hex
        fs.pipe_file(f"{root}/{id}/versions/not-a-version.json", b"{}")
        fs.pipe_file(f"{root}/{id}/versions/0-1700000000000-abcdef123456.json", json.dumps({"notebook": NOTEBOOK}).encode())

        assert [version.version for version in VersionedStore(fs, root).versions(id)] == [0]


class TestCreateStore:
    def test_default_git_backend(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        store = create_store({})

        assert isinstance(store, GitStore)
        assert (tmp_path / ".autoversion" / "HEAD").exists()
        assert ".autoversion" in (tmp_path / ".gitignore").read_text()

    def test_existing_gitignore(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / ".gitignore").write_text(".autoversion\n")

        create_store({"backend": "git"})

        assert (tmp_path / ".gitignore").read_text() == ".autoversion\n"

    @pytest.mark.parametrize("backend", ["memory", "file"])
    def test_fsspec_backends(self, backend, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        if backend == "memory":
            config = {"backend": "memory", "url": "memory://autoversion"}
        else:
            config = {"backend": "file", "url": (tmp_path / "autoversion").as_uri()}
        store = create_store(config)
        id = content_id("notebook.ipynb")

        store.save(id, "notebook.ipynb", NOTEBOOK)

        assert [version.version for version in store.versions(id)] == [0]
        assert not (tmp_path / ".gitignore").exists()

    def test_backend_as_url(self, tmp_path):
        store = create_store({"backend": (tmp_path / "autoversion").as_uri()})

        assert store.root == str(tmp_path / "autoversion")

    def test_unknown_backend(self):
        with pytest.raises(ValueError, match="not-a-backend"):
            create_store({"backend": "not-a-backend"})

    def test_backend_without_implementation(self, monkeypatch):
        import jupyterlab_autoversion.storage as storage_module

        def url_to_fs(*args, **kwargs):
            raise ImportError("Install s3fs for s3 support")

        monkeypatch.setattr(storage_module.fsspec.core, "url_to_fs", url_to_fs)

        with pytest.raises(ValueError, match="missing its fsspec implementation"):
            create_store({"backend": "s3", "url": "s3://bucket/autoversion"})


class TestGitStore:
    def test_commits_every_revision(self, tmp_path):
        path = tmp_path / ".autoversion"
        store = git_store(str(path))
        id = content_id("notebook.ipynb")

        store.save(id, "notebook.ipynb", NOTEBOOK)
        store.save(id, "notebook.ipynb", notebook("x = 1"))

        assert isinstance(store, GitStore)
        assert [version.version for version in store.versions(id)] == [1, 0]
        assert store.load(id, 0)["notebook"] == NOTEBOOK
        assert len(git_commits(path)) == 2

    def test_reuses_existing_repository(self, tmp_path):
        path = tmp_path / ".autoversion"
        id = content_id("notebook.ipynb")
        git_store(str(path)).save(id, "notebook.ipynb", NOTEBOOK)

        store = git_store(str(path))

        assert [version.version for version in store.versions(id)] == [0]

    def test_requires_git_repository(self, tmp_path):
        path = tmp_path / ".autoversion"
        path.mkdir()
        (path / "not-a-repo").write_text("")

        with pytest.raises(ValueError, match="not a git repository"):
            git_store(str(path))

    def test_requires_fsspec_rs_to_write(self, tmp_path, monkeypatch):
        import jupyterlab_autoversion.storage.git as git_module

        fs = fsspec.filesystem("memory", skip_instance_cache=True)
        monkeypatch.setattr(git_module.importlib.util, "find_spec", lambda name: None)
        monkeypatch.setattr(git_module.fsspec, "filesystem", lambda *args, **kwargs: fs)

        store = git_module.git_store(str(tmp_path / ".autoversion"))

        assert isinstance(store, GitStore)
        assert not store.writable
        with pytest.raises(RuntimeError, match="fsspec-rs"):
            store.save(content_id("notebook.ipynb"), "notebook.ipynb", NOTEBOOK)


class TestWorkingTreeStore:
    def test_reads_tagged_revisions(self, tmp_path):
        path = tmp_path / ".autoversion"
        repo = init_working_tree(path)
        id = content_id("notebook.ipynb")
        (path / id).mkdir()
        (path / id / "NOTEBOOK").write_text(json.dumps(NOTEBOOK))
        repo.index.add([str(path / id / "NOTEBOOK")])
        repo.index.commit(f"{id}-0")
        repo.create_tag(f"{id}-0")

        store = git_store(str(path))

        assert isinstance(store, WorkingTreeStore)
        assert [version.version for version in store.versions(id)] == [0]
        assert store.load(id, 0)["notebook"] == NOTEBOOK

    def test_appends_revisions(self, tmp_path):
        path = tmp_path / ".autoversion"
        repo = init_working_tree(path)
        id = content_id("notebook.ipynb")
        (path / id).mkdir()
        (path / id / "NOTEBOOK").write_text(json.dumps(NOTEBOOK))
        repo.index.add([str(path / id / "NOTEBOOK")])
        repo.index.commit(f"{id}-0")
        repo.create_tag(f"{id}-0")

        store = git_store(str(path))
        saved = store.save(id, "notebook.ipynb", notebook("x = 1"))

        assert saved.version == 1
        assert [version.version for version in store.versions(id)] == [1, 0]
        assert store.load(id, 1)["notebook"] == notebook("x = 1")
        assert store.latest(id)["version"] == 1
        assert git_commits(path) == [f"{id}-1", f"{id}-0"]


class TestSaveNotebook:
    def test_saves_notebook_model(self):
        store = memory_store()
        model = {"type": "notebook", "path": "notebook.ipynb", "content": NOTEBOOK}

        save_notebook(store, model)

        assert store.load(content_id("notebook.ipynb"), 0)["notebook"] == NOTEBOOK

    def test_uses_path_argument(self):
        store = memory_store()

        save_notebook(store, {"type": "notebook", "content": NOTEBOOK}, path="notebook.ipynb")

        assert [version.version for version in store.versions(content_id("notebook.ipynb"))] == [0]

    def test_uses_metadata_id(self):
        store = memory_store()
        model = {"type": "notebook", "path": "notebook.ipynb", "content": {**NOTEBOOK, "metadata": {"autoversion": "custom"}}}

        save_notebook(store, model)

        assert [version.version for version in store.versions("custom")] == [0]

    @pytest.mark.parametrize(
        "model",
        [
            {"type": "file", "path": "notes.txt", "content": NOTEBOOK},
            {"type": "notebook", "path": "notebook.ipynb"},
            {"type": "notebook", "content": NOTEBOOK},
        ],
    )
    def test_ignores_other_models(self, model):
        store = memory_store()

        save_notebook(store, model)

        assert store.versions(content_id(model.get("path", ""))) == []


class TestInitialize:
    def test_wires_handlers_and_hook(self, tmp_path, monkeypatch):
        from unittest.mock import MagicMock

        from jupyterlab_autoversion.storage import initialize

        monkeypatch.chdir(tmp_path)
        server_app = MagicMock()
        server_app.web_app.settings = {"base_url": "/"}
        server_app.config = {"JupyterLabAutoversion": {"backend": "memory", "url": "memory://initialize"}}

        hook, handlers = initialize(server_app)
        hook(model={"type": "notebook", "path": "notebook.ipynb", "content": NOTEBOOK})

        store = handlers[0][2]["store"]
        assert [path for path, _, _ in handlers] == [
            "/autoversion/get",
            "/autoversion/restore",
            "/autoversion/diff",
        ]
        assert [version.version for version in store.versions(content_id("notebook.ipynb"))] == [0]
