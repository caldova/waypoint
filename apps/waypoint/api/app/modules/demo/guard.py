"""Safety guard for offline demo mode.

Demo mode is default off. When it is on, startup refuses to continue next to any cloud
configuration, inside a hosted container, or on a non-loopback bind, so it cannot be switched on
in a deployed environment by accident. When it passes, it logs a loud banner.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping

from ...common.settings import Settings

logger = logging.getLogger(__name__)

BIND_HOST_ENV = "APP_DEMO_BIND_HOST"
LOOPBACK_BIND_HOSTS = {"127.0.0.1", "localhost", "::1"}
HOSTED_ENV_PREFIXES = ("WEBSITE_", "CONTAINER_APP_", "KUBERNETES_SERVICE_", "IDENTITY_ENDPOINT")
CLOUD_SETTINGS = (
    "database_connection",
    "database_bootstrap_connection",
    "onelake_workspace",
    "onelake_lakehouse",
    "foundry_endpoint",
    "azure_openai_endpoint",
    "ledgerfield_seed_uri",
    "ledgerfield_seed_path",
    "storage_connection",
)


class DemoModeRefusedError(RuntimeError):
    """Raised when demo mode is requested in an environment that looks deployed."""


def check_demo_mode_allowed(settings: Settings, environ: Mapping[str, str] | None = None) -> None:
    environ = os.environ if environ is None else environ
    problems: list[str] = []
    for name in CLOUD_SETTINGS:
        if getattr(settings, name, ""):
            problems.append(f"APP_{name.upper()} is set")
    if settings.msal_bearer_validation_enabled:
        problems.append("APP_MSAL_BEARER_VALIDATION_ENABLED is on")
    if settings.api_key_auth_enabled:
        problems.append("APP_API_KEY_AUTH_ENABLED is on")
    if not settings.local_auth_enabled:
        problems.append("APP_LOCAL_AUTH_ENABLED must be on (loopback-only sign-in)")
    hosted = sorted(key for key in environ if key.startswith(HOSTED_ENV_PREFIXES))
    if hosted:
        problems.append(f"hosted-environment variables present: {', '.join(hosted)}")
    bind_host = environ.get(BIND_HOST_ENV, "").strip()
    if bind_host not in LOOPBACK_BIND_HOSTS:
        problems.append(
            f"{BIND_HOST_ENV} must be a loopback address (got {bind_host or 'nothing'})"
        )
    if problems:
        raise DemoModeRefusedError(
            "APP_DEMO_MODE is on but this environment is not a local loopback demo: "
            + "; ".join(problems)
        )


def log_demo_banner(manifest_sha256: str, bundle_path: str) -> None:
    line = "!" * 78
    for message in (
        line,
        "!! WAYPOINT OFFLINE DEMO MODE IS ON",
        f"!! bundle   : {bundle_path}",
        f"!! manifest : sha256 {manifest_sha256}",
        "!! in-memory store, pinned business clock, replayed agent runs, no network calls.",
        "!! Never run this in a deployed environment.",
        line,
    ):
        logger.warning(message)
