"""Regenerate the shared API contracts.

  python scripts/export_contracts.py

Writes packages/contracts/openapi.json from the FastAPI app and, if Node is available,
apps/desktop/src/lib/contracts.gen.ts via openapi-typescript. tests/integration/test_contracts.py
fails when either is stale, so run this after changing an API model.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OPENAPI = ROOT / "packages" / "contracts" / "openapi.json"
TS_OUT = ROOT / "apps" / "desktop" / "src" / "lib" / "contracts.gen.ts"


def build_schema() -> str:
    from backend.api.deps import build_container
    from backend.api.main import create_app
    from backend.config.secrets import SecretStore
    from backend.config.settings import Settings

    s = Settings()
    s.data_dir = Path(tempfile.mkdtemp(prefix="aura-contracts-"))
    app = create_app(build_container(s, secrets=SecretStore("default", use_keyring=False)))
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


def schema_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def main() -> None:
    text = build_schema()
    OPENAPI.parent.mkdir(parents=True, exist_ok=True)
    OPENAPI.write_text(text, encoding="utf-8")
    print(f"wrote {OPENAPI.relative_to(ROOT)}")
    npx = shutil.which("npx")
    if not npx:
        print("npx not found: TypeScript contracts not regenerated")
        return
    desktop = ROOT / "apps" / "desktop"
    subprocess.run([npx, "openapi-typescript", str(OPENAPI), "-o", str(TS_OUT)], cwd=desktop, check=True)
    body = TS_OUT.read_text(encoding="utf-8")
    TS_OUT.write_text(f"// AUTO-GENERATED from packages/contracts/openapi.json (schema {schema_hash(text)}).\n"
                      f"// Do not edit. Run: python scripts/export_contracts.py\n{body}", encoding="utf-8")
    print(f"wrote {TS_OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
