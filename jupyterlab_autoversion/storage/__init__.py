"""Backend selection for jupyterlab_autoversion."""

import os
import os.path
from functools import partial

import fsspec
from jupyter_server.utils import url_path_join

from .core import VersionedStore
from .git import DEFAULT_PATH, git_store
from .handlers import AutoversionDiffHandler, AutoversionGetHandler, AutoversionRestoreHandler
from .hook import save_notebook

DEFAULT_BACKEND = "git"


def initialize(nb_server_app):
    """Register the autoversion handlers and the notebook save hook."""
    web_app = nb_server_app.web_app
    base_url = web_app.settings["base_url"]
    store = create_store(nb_server_app.config.get("JupyterLabAutoversion", {}) or {})

    handlers = [
        (url_path_join(base_url, "autoversion/get"), AutoversionGetHandler, {"store": store}),
        (url_path_join(base_url, "autoversion/restore"), AutoversionRestoreHandler, {"store": store}),
        (url_path_join(base_url, "autoversion/diff"), AutoversionDiffHandler, {"store": store}),
    ]

    return partial(save_notebook, store=store), handlers


def create_store(config):
    """Create the revision store described by the ``JupyterLabAutoversion`` config.

    ``backend`` is either ``git`` or the protocol of any fsspec filesystem. ``url``
    locates the store (a directory for git) and ``storage_options`` is passed to fsspec.
    """
    backend = config.get("backend") or DEFAULT_BACKEND
    url = config.get("url") or config.get("path")
    storage_options = dict(config.get("storage_options") or {})

    if backend == "git":
        path = os.path.abspath(url or DEFAULT_PATH)
        _gitignore(path)
        return git_store(path)

    if "://" in backend:
        url = url or backend
    elif url is None:
        url = f"{backend}://"

    try:
        fs, root = fsspec.core.url_to_fs(url, **storage_options)
    except ImportError as e:
        raise ValueError(f"jupyterlab_autoversion backend {backend} is missing its fsspec implementation") from e
    except ValueError as e:
        raise ValueError(f"jupyterlab_autoversion backend not recognized: {backend}") from e
    return VersionedStore(fs, root)


def _gitignore(path):
    """Keep a store inside the current project out of its git repository."""
    cwd = os.path.abspath(os.curdir)
    relative = os.path.relpath(path, cwd)
    if relative.startswith(".."):
        return

    entry = relative.replace(os.sep, "/")
    ignore = os.path.join(cwd, ".gitignore")
    if not os.path.exists(ignore):
        with open(ignore, "w") as fp:
            fp.write(f"{entry}\n")
        return

    with open(ignore) as fp:
        content = fp.read()
    if entry in content:
        return

    prefix = "" if not content or content.endswith("\n") else "\n"
    with open(ignore, "a") as fp:
        fp.write(f"{prefix}{entry}\n")
