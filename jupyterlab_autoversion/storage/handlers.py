"""Tornado handlers serving notebook revisions from any fsspec backend."""

import tornado.web
from jupyter_server.base.handlers import JupyterHandler
from nbdime import diff_notebooks

from .core import VersionedStore, content_id


class AutoversionHandler(JupyterHandler):
    """Base handler for endpoints backed by a revision store."""

    store: VersionedStore

    def initialize(self, store: VersionedStore | None = None, **kwargs):
        if store is None:
            raise ValueError("autoversion handlers require a revision store")
        self.store = store

    def revision_id(self):
        id = self.get_argument("id", "")
        if id:
            return id
        path = self.get_argument("path", "")
        return content_id(path) if path else ""


class AutoversionGetHandler(AutoversionHandler):
    @tornado.web.authenticated
    def get(self):
        id = self.revision_id()
        if not id:
            self.finish({"id": "", "versions": []})
            return
        self.finish({"id": id, "versions": [version.as_record() for version in self.store.versions(id)]})


class AutoversionRestoreHandler(AutoversionHandler):
    @tornado.web.authenticated
    def get(self):
        id = self.revision_id()
        version = int(self.get_argument("version", "0"))
        record = self.store.load(id, version) if id else None

        if record is None:
            self.finish({"id": "", "version": -1, "contents": {}})
            return
        self.finish({"id": id, "version": version, "nb": record["notebook"]})


class AutoversionDiffHandler(AutoversionHandler):
    @tornado.web.authenticated
    def get(self):
        id = self.revision_id()
        version = int(self.get_argument("version", "0"))
        base = self.store.load(id, version) if id else None
        current = self.store.latest(id) if id else None

        if base is None or current is None:
            self.finish({"id": "", "version": -1, "base": {}, "remote": {}, "diff": {}})
            return

        diff = diff_notebooks(base["notebook"], current["notebook"])
        self.finish(
            {
                "id": id,
                "version": version,
                "base": base["notebook"],
                "remote": current["notebook"],
                "diff": diff,
            }
        )
