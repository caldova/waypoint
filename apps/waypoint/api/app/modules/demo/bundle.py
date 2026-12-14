"""Load and verify the offline demo bundle (``demo/annterra``).

The bundle is produced by ``demo/annterra/tools/build_bundle.py``. At startup the API re-checks
the hashes it depends on, so a hand-edited fixture or a drifted corpus seed fails loudly instead
of putting inconsistent numbers on screen.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

STATE_SCHEMA = "caldova.demo.annterra/demo-state"


class DemoBundleError(RuntimeError):
    """Raised when the demo bundle is missing, malformed or out of date."""


def default_bundle_path() -> Path:
    # app/modules/demo/bundle.py -> parents[6] is the repo root.
    return Path(__file__).resolve().parents[6] / "demo" / "annterra"


def _sha256_text(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


@dataclass(frozen=True)
class DemoBundle:
    root: Path
    repo_root: Path
    state: dict[str, Any]
    seed: dict[str, Any]
    manifest_sha256: str

    @property
    def anchor(self) -> datetime:
        return datetime.fromisoformat(self.state["clock"]["anchor"].replace("Z", "+00:00"))

    @property
    def identity(self) -> dict[str, str]:
        return dict(self.state["identity"])

    @property
    def orchestrator_agent(self) -> str:
        return str(self.state["orchestrator_agent"])

    @property
    def documents(self) -> dict[str, dict[str, str]]:
        return self.state["documents"]

    @property
    def history(self) -> list[dict[str, Any]]:
        return self.state["history"]

    @property
    def live(self) -> dict[str, dict[str, Any]]:
        return self.state["live"]

    def execution_for(self, invoice_id: str) -> dict[str, Any] | None:
        """Return the replayable execution for an invoice (live first, then history)."""

        if invoice_id in self.live:
            return self.live[invoice_id]
        return next(
            (
                item
                for item in self.history
                if invoice_id in (item["invoice_id"], item["invoice_number"])
            ),
            None,
        )


def load_bundle(path: str | Path | None = None) -> DemoBundle:
    root = (Path(path) if path else default_bundle_path()).resolve()
    state_path = root / "generated" / "demo-state.json"
    manifest_hash_path = root / "manifest.sha256"
    if not state_path.is_file() or not manifest_hash_path.is_file():
        raise DemoBundleError(
            f"Demo bundle not found at {root}. Build it with "
            "'uv run --with openpyxl python demo/annterra/tools/build_bundle.py'."
        )
    state = json.loads(state_path.read_text(encoding="utf-8"))
    if state.get("schema") != STATE_SCHEMA:
        raise DemoBundleError(f"Unsupported demo state schema: {state.get('schema')!r}")

    manifest_sha = manifest_hash_path.read_text(encoding="utf-8").split()[0].strip()
    if (
        _sha256_text(root / "manifest.json") != manifest_sha
        or state.get("manifest_sha256") != manifest_sha
    ):
        raise DemoBundleError("Demo bundle manifest hash mismatch; rebuild the bundle.")

    repo_root = root.parents[1]
    seed_path = repo_root / state["seed"]["path"]
    if not seed_path.is_file():
        raise DemoBundleError(f"Demo seed not found: {seed_path}")
    if _sha256_text(seed_path) != state["seed"]["sha256"]:
        raise DemoBundleError(
            f"Corpus seed {seed_path} changed since the bundle was built; rebuild the bundle."
        )
    for ref, entry in state["documents"].items():
        if not (repo_root / entry["path"]).is_file():
            raise DemoBundleError(f"Demo document for {ref!r} is missing: {entry['path']}")

    seed = json.loads(seed_path.read_text(encoding="utf-8"))
    return DemoBundle(
        root=root,
        repo_root=repo_root,
        state=state,
        seed=seed,
        manifest_sha256=manifest_sha,
    )
