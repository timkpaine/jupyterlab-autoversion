import uuid
from unittest.mock import MagicMock

import fsspec
import tornado.web

from jupyterlab_autoversion.storage.core import VersionedStore, content_id
from jupyterlab_autoversion.storage.handlers import (
    AutoversionDiffHandler,
    AutoversionGetHandler,
    AutoversionRestoreHandler,
)

NOTEBOOK = {"cells": [], "metadata": {}, "nbformat": 4, "nbformat_minor": 5}
UPDATED = {
    "cells": [
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": "x = 1",
        }
    ],
    "metadata": {},
    "nbformat": 4,
    "nbformat_minor": 5,
}


def memory_store():
    return VersionedStore(fsspec.filesystem("memory", skip_instance_cache=True), root=uuid.uuid4().hex)


def call(handler_class, store, **arguments):
    handler = handler_class(tornado.web.Application(), MagicMock(), store=store)
    handler._transforms = []
    handler.current_user = handler._jupyter_current_user = "test"
    handler.get_argument = MagicMock(side_effect=lambda name, default=None: arguments.get(name, default))
    handler.finish = MagicMock()

    handler.get()

    handler.finish.assert_called_once()
    return handler.finish.call_args[0][0]


class TestGetHandler:
    def test_without_arguments(self):
        assert call(AutoversionGetHandler, memory_store()) == {"id": "", "versions": []}

    def test_derives_id_from_path(self):
        store = memory_store()
        id = content_id("notebook.ipynb")
        store.save(id, "notebook.ipynb", NOTEBOOK)

        response = call(AutoversionGetHandler, store, path="notebook.ipynb")

        assert response["id"] == id
        token, timestamp, version_id, version = response["versions"][0]
        assert token == store.versions(id)[0].token
        assert timestamp == store.versions(id)[0].timestamp
        assert (version_id, version) == (id, 0)

    def test_accepts_id(self):
        store = memory_store()
        store.save("custom", "notebook.ipynb", NOTEBOOK)

        response = call(AutoversionGetHandler, store, id="custom")

        assert [version[3] for version in response["versions"]] == [0]


class TestRestoreHandler:
    def test_without_arguments(self):
        assert call(AutoversionRestoreHandler, memory_store()) == {"id": "", "version": -1, "contents": {}}

    def test_restores_revision(self):
        store = memory_store()
        id = content_id("notebook.ipynb")
        store.save(id, "notebook.ipynb", NOTEBOOK)
        store.save(id, "notebook.ipynb", UPDATED)

        response = call(AutoversionRestoreHandler, store, path="notebook.ipynb", version="0")

        assert response == {"id": id, "version": 0, "nb": NOTEBOOK}

    def test_missing_revision(self):
        store = memory_store()
        id = content_id("notebook.ipynb")
        store.save(id, "notebook.ipynb", NOTEBOOK)

        response = call(AutoversionRestoreHandler, store, path="notebook.ipynb", version="4")

        assert response == {"id": "", "version": -1, "contents": {}}


class TestDiffHandler:
    def test_without_arguments(self):
        assert call(AutoversionDiffHandler, memory_store()) == {
            "id": "",
            "version": -1,
            "base": {},
            "remote": {},
            "diff": {},
        }

    def test_diffs_against_latest(self):
        store = memory_store()
        id = content_id("notebook.ipynb")
        store.save(id, "notebook.ipynb", NOTEBOOK)
        store.save(id, "notebook.ipynb", UPDATED)

        response = call(AutoversionDiffHandler, store, path="notebook.ipynb", version="0")

        assert response["id"] == id
        assert response["version"] == 0
        assert response["base"] == NOTEBOOK
        assert response["remote"] == UPDATED
        assert response["diff"]

    def test_missing_revision(self):
        store = memory_store()
        store.save(content_id("notebook.ipynb"), "notebook.ipynb", NOTEBOOK)

        response = call(AutoversionDiffHandler, store, path="notebook.ipynb", version="4")

        assert response == {"id": "", "version": -1, "base": {}, "remote": {}, "diff": {}}
