from .core import content_id


def save_notebook(store, model, path=None, *args, **kwargs):
    """Store a revision of the notebook every time it is saved."""
    if model.get("type") != "notebook":
        return

    content = model.get("content")
    path = path or model.get("path")
    if not content or not path:
        return

    id = content.get("metadata", {}).get("autoversion") or content_id(path)
    store.save(id=id, path=path, notebook=content)
