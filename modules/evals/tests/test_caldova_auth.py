import base64
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from caliber import caldova_auth, contract_evidence_rft
from caliber import contract_policy_analyst_rft as rft


@pytest.fixture(autouse=True)
def isolate_cli_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("CALDOVA_AZURE_CONFIG_DIR", str(tmp_path / "caldova"))
    monkeypatch.setenv("AZURE_CONFIG_DIR", str(tmp_path / "global"))


def _jwt(**claims):
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"h.{body}.s"


class _FakeCli:
    def __init__(self, token, **kwargs):
        self.kwargs, self.token = kwargs, token

    def get_token(self, *scopes, **kwargs):
        return SimpleNamespace(token=self.token, expires_on=10**10)


def _patch_cli(monkeypatch, token):
    import azure.identity

    made = []

    def factory(**kwargs):
        made.append(_FakeCli(token, **kwargs))
        return made[-1]

    monkeypatch.setattr(azure.identity, "AzureCliCredential", factory)
    return made


def test_pinned_credential_uses_subscription_and_accepts_caldova_tenant(monkeypatch):
    made = _patch_cli(monkeypatch, _jwt(tid=caldova_auth.TENANT_ID, oid="me"))
    assert caldova_auth.token("https://ai.azure.com/.default").startswith("h.")
    assert made[0].kwargs["subscription"] == caldova_auth.SUBSCRIPTION_ID
    assert caldova_auth.signed_in_object_id() == "me"


OTHER_TENANT = "72f988bf-86f1-41af-91ab-2d7cd011db47"


@pytest.mark.parametrize("token", [_jwt(tid=OTHER_TENANT), _jwt(), "not-a-jwt"])
def test_wrong_or_missing_tenant_fails_closed(monkeypatch, token):
    _patch_cli(monkeypatch, token)
    with pytest.raises(caldova_auth.WrongTenantError):
        caldova_auth.token("https://ai.azure.com/.default")


def test_rft_calls_use_pinned_factory(monkeypatch):
    seen = []
    monkeypatch.setattr(contract_evidence_rft, "_call", lambda *a, **k: seen.append(
        contract_evidence_rft.CREDENTIAL_FACTORY) or {})
    monkeypatch.setattr(
        contract_evidence_rft, "CREDENTIAL_FACTORY", contract_evidence_rft._default_credential)
    rft._call("GET", "/fine_tuning/jobs/x")
    assert seen == [caldova_auth.credential]


def test_watch_raises_on_http_error_instead_of_logging(monkeypatch, tmp_path):
    monkeypatch.setattr(rft, "_call", lambda *a, **k: {"_http_status": 403, "_error": "denied"})
    with pytest.raises(RuntimeError, match="HTTP 403"):
        rft.watch("ftjob-x", out=tmp_path)
    assert not list(tmp_path.iterdir())


def test_pin_az_appends_subscription_and_blocks_default_identity_lookup():
    assert caldova_auth.pin_az(["az", "storage", "account", "show"])[-2:] == [
        "--subscription", caldova_auth.SUBSCRIPTION_ID]
    assert caldova_auth.pin_az(["azd", "env", "get-values"]) == ["azd", "env", "get-values"]
    with pytest.raises(caldova_auth.WrongTenantError):
        caldova_auth.pin_az(["az", "ad", "signed-in-user", "show"])


def test_default_profile_replaces_inherited_global_directory(monkeypatch, tmp_path):
    monkeypatch.delenv("CALDOVA_AZURE_CONFIG_DIR")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert caldova_auth.configure_process() == str(tmp_path / ".azure-caldova")
    assert os.environ["AZURE_CONFIG_DIR"] == str(tmp_path / ".azure-caldova")


def test_profile_override_is_inherited_by_children_and_cannot_be_bypassed(tmp_path):
    expected = str(tmp_path / "caldova")
    env = caldova_auth.process_env({"AZURE_CONFIG_DIR": "global", "OTHER": "retained"})
    assert env["AZURE_CONFIG_DIR"] == os.environ["AZURE_CONFIG_DIR"] == expected
    assert env["OTHER"] == "retained"


@pytest.mark.parametrize("returncode,tenant", [
    (0, caldova_auth.TENANT_ID), (0, OTHER_TENANT), (1, ""),
])
def test_azd_tenant_check_uses_pinned_profile(monkeypatch, tmp_path, returncode, tenant):
    calls = []

    def run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return SimpleNamespace(returncode=returncode, stdout=tenant)

    monkeypatch.setattr(caldova_auth.subprocess, "run", run)
    if returncode == 0 and tenant == caldova_auth.TENANT_ID:
        caldova_auth.assert_profile_tenant()
    else:
        with pytest.raises(caldova_auth.WrongTenantError, match="Stop and coordinate"):
            caldova_auth.assert_profile_tenant()
    assert len(calls) == 1
    assert calls[0][0][1:3] == ["account", "show"]
    assert calls[0][1]["env"]["AZURE_CONFIG_DIR"] == str(tmp_path / "caldova")


def test_expired_auth_stops_with_profile_specific_login_instruction(monkeypatch, tmp_path):
    from azure.core.exceptions import ClientAuthenticationError

    _patch_cli(monkeypatch, _jwt(tid=caldova_auth.TENANT_ID))

    def expired(*args, **kwargs):
        raise ClientAuthenticationError("Refresh token expired")

    monkeypatch.setattr(_FakeCli, "get_token", expired)
    with pytest.raises(RuntimeError) as error:
        caldova_auth.token("https://ai.azure.com/.default")
    assert f"$env:AZURE_CONFIG_DIR='{tmp_path / 'caldova'}'" in str(error.value)
    assert f"az login --tenant {caldova_auth.TENANT_ID}" in str(error.value)
