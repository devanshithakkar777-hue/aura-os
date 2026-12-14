import os
import sys

# The packaged backend is built with console=False: Windows gives it no stdout/stderr, and uvicorn's
# logging calls isatty() on them. Point missing streams at the null device before anything imports.
for _name in ("stdout", "stderr"):
    if getattr(sys, _name) is None:
        setattr(sys, _name, open(os.devnull, "w", encoding="utf-8"))

from backend.frozen_env import fix_playwright_path  # noqa: E402

fix_playwright_path()  # packaged build: find Chromium in %LOCALAPPDATA%\ms-playwright, not inside the bundle

if "--verify" in sys.argv:  # Windows self-check (docs/WINDOWS_VERIFICATION_PLAN.md)
    from backend.verify import main as verify_main  # noqa: E402

    sys.exit(verify_main(sys.argv[1:]))

if "--bench" in sys.argv:  # local model speed and energy benchmark (docs/MASTER_ROADMAP.md P1-BENCH)
    from backend.evals.bench import main as bench_main  # noqa: E402

    sys.exit(bench_main(sys.argv[1:]))

from backend.api.main import run  # noqa: E402

run()
