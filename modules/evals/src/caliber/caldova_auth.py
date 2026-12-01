"""Pinned, tenant-guarded Azure CLI credentials for the Caldova MAI-2 finish line.

Another session may switch the global `az` default account. This process and its
children use a dedicated CLI profile. Every token is subscription-pinned and is
rejected unless its `tid` claim is the Caldova tenant, so work cannot be silently
attributed to another account. Nothing here logs in, logs out or runs `az account set`.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

SUBSCRIPTION_ID = "e25e09c9-14a3-431e-9b72-1916344294d3"
TENANT_ID = "edef9257-76cc-4e7f-a39c-d909c4122a9e"


class WrongTenantError(RuntimeError):
    pass


def configure_process() -> str:
    """Ignore inherited global CLI settings; allow an explicit Caldova profile override."""
    profile = os.environ.get("CALDOVA_AZURE_CONFIG_DIR") or str(Path.home() / ".azure-caldova")
    os.environ["AZURE_CONFIG_DIR"] = profile
    return profile


def process_env(overrides: dict[str, str] | None = None) -> dict[str, str]:
    return {**os.environ, **(overrides or {}), "AZURE_CONFIG_DIR": configure_process()}


def _reauthentication_instruction() -> str:
    profile = configure_process().replace("'", "''")
    return (
        "Stop and coordinate with Seth; do not log in automatically. "
        f"If the profile's authentication expired, Seth needs to run: "
        f"$env:AZURE_CONFIG_DIR='{profile}'; az login --tenant {TENANT_ID}"
    )


def assert_profile_tenant() -> None:
    """Check azd's CLI-backed identity inside the pinned profile, not the global profile."""
    result = subprocess.run(
        [shutil.which("az") or "az", "account", "show", "--query", "tenantId", "-o", "tsv"],
        env=process_env(), capture_output=True, text=True, encoding="utf-8",
        timeout=120, check=False,
    )
    if result.returncode or result.stdout.strip().casefold() != TENANT_ID:
        raise WrongTenantError(
            "Pinned Azure CLI profile is unavailable or not the Caldova tenant; refusing azd. "
            + _reauthentication_instruction())


def claims(token: str) -> dict[str, Any]:
    try:
        payload = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError) as err:
        raise WrongTenantError("Token is not a decodable JWT; refusing to use it.") from err


def check_tenant(token: str) -> dict[str, Any]:
    found = claims(token)
    if str(found.get("tid", "")).casefold() != TENANT_ID:
        raise WrongTenantError(
            f"Token tenant {found.get('tid')!r} is not the Caldova tenant {TENANT_ID}; "
            "stopping (fail closed).")
    return found


class PinnedCredential:
    """A TokenCredential that pins the subscription and fails closed on any other tenant."""

    def __init__(self, process_timeout: int = 120) -> None:
        configure_process()
        from azure.identity import AzureCliCredential

        self._inner = AzureCliCredential(
            subscription=SUBSCRIPTION_ID, process_timeout=process_timeout)

    def get_token(self, *scopes: str, **kwargs: Any):
        configure_process()
        from azure.core.exceptions import ClientAuthenticationError

        try:
            access = self._inner.get_token(*scopes, **kwargs)
        except ClientAuthenticationError as err:
            raise RuntimeError(_reauthentication_instruction()) from err
        check_tenant(access.token)
        return access

    def get_token_info(self, *scopes: str, options: Any = None):
        configure_process()
        from azure.core.exceptions import ClientAuthenticationError

        try:
            access = self._inner.get_token_info(*scopes, options=options)
        except ClientAuthenticationError as err:
            raise RuntimeError(_reauthentication_instruction()) from err
        check_tenant(access.token)
        return access

    def close(self) -> None:
        self._inner.close()

    def __enter__(self) -> PinnedCredential:
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


def credential(process_timeout: int = 120) -> PinnedCredential:
    return PinnedCredential(process_timeout=process_timeout)


def token(scope: str, process_timeout: int = 120) -> str:
    return credential(process_timeout).get_token(scope).token


def signed_in_object_id() -> str:
    """Object ID of the pinned Caldova identity.

    Replaces `az ad signed-in-user show`, which follows the global default account.
    """
    return str(check_tenant(token("https://management.azure.com/.default"))["oid"])


def pin_az(cmd: list[str]) -> list[str]:
    """Append --subscription to subscription-scoped `az` commands (never the global default)."""
    configure_process()
    if not cmd or cmd[0] != "az" or "--subscription" in cmd:
        return cmd
    if cmd[1:3] == ["ad", "signed-in-user"]:
        raise WrongTenantError(
            "Use caldova_auth.signed_in_object_id(); `az ad signed-in-user` follows the default.")
    if cmd[1:2] in (["ad"], ["account"], ["config"], ["login"], ["logout"]):
        return cmd
    return [*cmd, "--subscription", SUBSCRIPTION_ID]
