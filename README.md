# jupyterlab autoversion

Automatically version jupyter notebooks in JupyterLab

[![Build Status](https://github.com/timkpaine/jupyterlab-autoversion/actions/workflows/build.yaml/badge.svg?branch=main&event=push)](https://github.com/timkpaine/jupyterlab-autoversion/actions/workflows/build.yaml)
[![codecov](https://codecov.io/gh/timkpaine/jupyterlab-autoversion/branch/main/graph/badge.svg)](https://codecov.io/gh/timkpaine/jupyterlab-autoversion)
[![License](https://img.shields.io/github/license/timkpaine/jupyterlab-autoversion)](https://github.com/timkpaine/jupyterlab-autoversion)
[![PyPI](https://img.shields.io/pypi/v/jupyterlab-autoversion.svg)](https://pypi.python.org/pypi/jupyterlab-autoversion)
[![Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/timkpaine/jupyterlab-autoversion/main?urlpath=lab)

## Save every notebook revision

Enhanced checkpoints, versioned and persistent between restarts on every save

![](https://raw.githubusercontent.com/timkpaine/jupyterlab-autoversion/main/docs/example.gif)

Diff notebooks to previously saved versions:
![](https://raw.githubusercontent.com/timkpaine/jupyterlab-autoversion/main/docs/diff.gif)

## Backends

Revisions are stored through [fsspec](https://filesystem-spec.readthedocs.io), so any fsspec
filesystem can hold them. Configure the backend in your Jupyter server config:

```python
# S3 (install the extra: pip install "jupyterlab-autoversion[s3]")
c.JupyterLabAutoversion.backend = "s3"
c.JupyterLabAutoversion.url = "s3://my-bucket/autoversion"
c.JupyterLabAutoversion.storage_options = {}

# Any other fsspec protocol, for example GCS (pip install gcsfs)
c.JupyterLabAutoversion.backend = "gcs"
c.JupyterLabAutoversion.url = "gs://my-bucket/autoversion"

# The backend may also be given as a URL
c.JupyterLabAutoversion.backend = "memory://autoversion"
```

`backend` defaults to `git`, which commits every save to a git repository in `.autoversion`
next to the notebooks (`url` selects a different directory). Repositories created by this
release are bare and written through [fsspec-rs](https://github.com/1kbgz/fsspec-rs), which
adds write support to fsspec's git filesystem. Repositories created by earlier releases keep
their working tree and continue to be committed with GitPython, and their existing tagged
revisions remain available. Inspect a bare repository's history with
`git --git-dir=.autoversion log`.

Revision objects are immutable, so backends only need write, list and read support:

```text
<url>/<notebook id>/versions/<version>-<timestamp>-<hash>.json
```

## License

This software is licensed under the Apache 2.0 license. See the
[LICENSE](LICENSE) file for details.

> [!NOTE]
> This library was generated using [copier](https://copier.readthedocs.io/en/stable/) from the [Base Python Project Template repository](https://github.com/python-project-templates/base).
