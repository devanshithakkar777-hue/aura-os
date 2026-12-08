import os
import sys

# The packaged backend is built with console=False: Windows gives it no stdout/stderr, and uvicorn's
# logging calls isatty() on them. Point missing streams at the null device before anything imports.
for _name in ("stdout", "stderr"):
    if getattr(sys, _name) is None:
        setattr(sys, _name, open(os.devnull, "w", encoding="utf-8"))

from backend.api.main import run  # noqa: E402

run()
