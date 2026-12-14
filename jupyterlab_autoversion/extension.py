from jupyter_server.utils import url_path_join

from .storage import initialize


def load_jupyter_server_extension(nb_server_app):
    """
    Called when the extension is loaded.

    Args:
        nb_server_app (NotebookWebApplication): handle to the Notebook webserver instance.
    """
    web_app = nb_server_app.web_app
    base_url = web_app.settings["base_url"]
    host_pattern = ".*$"

    hook, handlers = initialize(nb_server_app)

    print(f"Installing jupyterlab_autoversion handler on path {url_path_join(base_url, 'autoversion')}")

    web_app.add_handlers(host_pattern, handlers)
    nb_server_app.contents_manager.register_pre_save_hook(hook)
