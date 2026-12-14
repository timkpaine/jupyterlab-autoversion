from unittest.mock import MagicMock

import pytest

from jupyterlab_autoversion.extension import load_jupyter_server_extension


def app(config):
    server_app = MagicMock()
    server_app.web_app.settings = {"base_url": "/test"}
    server_app.config = {"JupyterLabAutoversion": config}
    return server_app


class TestExtension:
    def test_git_backend(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)

        load_jupyter_server_extension(app({"backend": "git", "url": str(tmp_path / ".autoversion")}))

        assert (tmp_path / ".autoversion" / "HEAD").exists()

    def test_fsspec_backend(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)

        load_jupyter_server_extension(app({"backend": "memory", "url": "memory://autoversion"}))

    def test_unknown_backend(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)

        with pytest.raises(ValueError, match="not-a-backend"):
            load_jupyter_server_extension(app({"backend": "not-a-backend"}))
