"""Fail-closed, local provenance guard for CPA's sealed final test.

The registry contains resource identifiers and task digests only, never task text
or labels.  Callers must explicitly initialize it before using curation paths.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path
from threading import local
from typing import Any

PREFIX = "cpa-final-test-v2-"
REGISTRY_PATH = (
    Path(__file__).resolve().parents[4]
    / "modules"
    / "evals"
    / "runs"
    / "cpa-final-test-v2-denylist"
    / "registry.jsonl"
)

_KINDS = frozenset({"eval", "run", "dataset", "response-batch"})
_ALIASES = (PREFIX, "contract-policy-analyst-final-test-v2", "final-test-v2")
_LONG_ID_LENGTH = 12
_ACTIVE_CURATION = local()


class FinalTestGuardError(ValueError):
    """The registry or an input cannot safely be used for curation."""


@dataclass
class _Intent:
    kind: str
    name: str
    resource_id: str | None = None
    terminal: str | None = None
    status: int | None = None
    request_id: str | None = None


@dataclass
class _State:
    seq: int = 0
    intents: dict[str, _Intent] = field(default_factory=dict)
    names: set[str] = field(default_factory=set)
    resource_owners: dict[str, str] = field(default_factory=dict)
    identifiers: set[str] = field(default_factory=set)
    task_sha256s: set[str] = field(default_factory=set)


def _identifier(value: Any) -> str:
    # Callers supply resource IDs or names, never prompts or labels.
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 2048
        or any(ord(c) < 32 or ord(c) == 127 for c in value)
    ):
        raise FinalTestGuardError("Expected a nonempty resource identifier or name.")
    return value


def _task_digest(value: Any) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(c not in "0123456789abcdefABCDEF" for c in value)
    ):
        raise FinalTestGuardError("Expected a SHA256 hexadecimal digest.")
    return value.lower()


def _intent_uuid(value: Any) -> str:
    if not isinstance(value, str):
        raise FinalTestGuardError("Invalid holdout intent ID.")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise FinalTestGuardError("Invalid holdout intent ID.") from exc
    if parsed.version != 4 or str(parsed) != value:
        raise FinalTestGuardError("Invalid holdout intent ID.")
    return value


def _rejection(status: Any, request_id: Any) -> tuple[int, str | None]:
    if type(status) is not int or not 400 <= status < 500 or status in {408, 409, 429}:
        raise FinalTestGuardError("Abandonment requires an authoritative, non-retryable HTTP 4xx.")
    if request_id is not None:
        request_id = _identifier(request_id)
    return status, request_id


@contextmanager
def _locked_registry(*, create_parent: bool = False) -> Iterator[None]:
    """An orphaned lock intentionally blocks all operations until investigated."""
    path = REGISTRY_PATH
    if create_parent:
        path.parent.mkdir(parents=True, exist_ok=True)
    elif not path.parent.is_dir():
        raise FinalTestGuardError("Final-test registry is missing; curation is blocked.")
    lock_path = path.with_name(path.name + ".lock")
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise FinalTestGuardError("Final-test registry is locked; curation is blocked.") from exc
    except OSError as exc:
        raise FinalTestGuardError("Cannot lock the final-test registry.") from exc
    try:
        os.write(lock_fd, b"locked\n")
        os.fsync(lock_fd)
        yield
    finally:
        os.close(lock_fd)
        try:
            lock_path.unlink()
        except OSError as exc:
            raise FinalTestGuardError("Cannot release the final-test registry lock.") from exc


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _invalid_constant(_: str) -> None:
    raise ValueError("invalid JSON constant")


def _shape(record: dict[str, Any], *keys: str) -> None:
    if set(record) != {"event", "seq", *keys}:
        raise ValueError("invalid event shape")


def _apply_event(state: _State, record: dict[str, Any]) -> None:
    event = record.get("event")
    if type(record.get("seq")) is not int or record["seq"] != state.seq + 1:
        raise ValueError("invalid event sequence")
    if event == "intent":
        _shape(record, "intent_id", "kind", "name")
        intent_id = _intent_uuid(record["intent_id"])
        name = _identifier(record["name"])
        kind = record["kind"]
        if (
            kind not in _KINDS
            or not name.startswith(PREFIX)
            or len(name) == len(PREFIX)
            or intent_id in state.intents
            or name.casefold() in state.names
            or name.casefold() in {item.casefold() for item in state.identifiers}
        ):
            raise ValueError("invalid or duplicate intent")
        state.intents[intent_id] = _Intent(kind=kind, name=name)
        state.names.add(name.casefold())
        state.identifiers.add(name)
    elif event == "resource":
        _shape(record, "intent_id", "resource_id")
        intent_id = _intent_uuid(record["intent_id"])
        resource_id = _identifier(record["resource_id"])
        intent = state.intents.get(intent_id)
        if (
            intent is None
            or intent.terminal is not None
            or intent.resource_id is not None
            or resource_id.casefold() in state.resource_owners
        ):
            raise ValueError("invalid or duplicate resource")
        intent.resource_id = resource_id
        state.resource_owners[resource_id.casefold()] = intent_id
        state.identifiers.add(resource_id)
    elif event == "complete":
        _shape(record, "intent_id")
        intent = state.intents.get(_intent_uuid(record["intent_id"]))
        if intent is None or intent.terminal is not None or intent.resource_id is None:
            raise ValueError("invalid completion")
        intent.terminal = "complete"
    elif event == "abandon":
        _shape(record, "intent_id", "status", "request_id")
        intent = state.intents.get(_intent_uuid(record["intent_id"]))
        status, request_id = _rejection(record["status"], record["request_id"])
        if intent is None or intent.terminal is not None or intent.resource_id is not None:
            raise ValueError("invalid abandonment")
        intent.terminal, intent.status, intent.request_id = "abandon", status, request_id
    elif event == "artifacts":
        _shape(record, "identifiers", "task_sha256s")
        identifiers, digests = record["identifiers"], record["task_sha256s"]
        if not isinstance(identifiers, list) or not isinstance(digests, list):
            raise ValueError("invalid artifacts")
        if not identifiers and not digests:
            raise ValueError("empty artifacts event")
        validated_ids = [_identifier(value) for value in identifiers]
        validated_hashes = [_task_digest(value) for value in digests]
        if (
            len(set(validated_ids)) != len(validated_ids)
            or len(set(validated_hashes)) != len(validated_hashes)
            or state.identifiers.intersection(validated_ids)
            or state.task_sha256s.intersection(validated_hashes)
        ):
            raise ValueError("duplicate artifacts")
        state.identifiers.update(validated_ids)
        state.task_sha256s.update(validated_hashes)
    else:
        raise ValueError("unknown event")
    state.seq = record["seq"]


def _read_registry() -> _State:
    try:
        mode = REGISTRY_PATH.lstat().st_mode
        if not stat.S_ISREG(mode):
            raise FinalTestGuardError("Final-test registry is corrupt; curation is blocked.")
        data = REGISTRY_PATH.read_bytes()
    except FileNotFoundError as exc:
        raise FinalTestGuardError("Final-test registry is missing; curation is blocked.") from exc
    except OSError as exc:
        raise FinalTestGuardError("Cannot read the final-test registry.") from exc
    try:
        if not data or not data.endswith(b"\n"):
            raise ValueError("incomplete registry")
        lines = data.decode("utf-8").splitlines()
        records = [
            json.loads(line, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
            for line in lines
        ]
        if not records or records[0] != {"event": "genesis", "seq": 0, "version": 1}:
            raise ValueError("invalid genesis")
        if type(records[0]["seq"]) is not int or type(records[0]["version"]) is not int:
            raise ValueError("invalid genesis types")
        state = _State()
        for record in records[1:]:
            if not isinstance(record, dict):
                raise ValueError("invalid event")
            _apply_event(state, record)
        head_path = REGISTRY_PATH.with_name(REGISTRY_PATH.name + ".head")
        if not stat.S_ISREG(head_path.lstat().st_mode):
            raise ValueError("invalid checkpoint")
        head = json.loads(
            head_path.read_text(encoding="utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_invalid_constant,
        )
        if (
            not isinstance(head, dict)
            or set(head) != {"seq", "registry_sha256"}
            or type(head["seq"]) is not int
            or head["seq"] != state.seq
            or head["registry_sha256"] != hashlib.sha256(data).hexdigest()
        ):
            raise ValueError("registry checkpoint mismatch")
        return state
    except (OSError, ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise FinalTestGuardError("Final-test registry is corrupt; curation is blocked.") from exc


def _sync_directory(path: Path) -> None:
    if os.name == "nt":
        return
    directory = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def _write_record(record: dict[str, Any], *, create: bool = False) -> None:
    flags = os.O_WRONLY | os.O_APPEND | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    if create:
        flags |= os.O_CREAT | os.O_EXCL
    data = (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    try:
        fd = os.open(REGISTRY_PATH, flags, 0o600)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise OSError("registry is not a regular file")
            remaining = memoryview(data)
            while remaining:
                written = os.write(fd, remaining)
                if written <= 0:
                    raise OSError("registry append failed")
                remaining = remaining[written:]
            os.fsync(fd)
        finally:
            os.close(fd)
        if create:
            _sync_directory(REGISTRY_PATH.parent)
    except OSError as exc:
        raise FinalTestGuardError("Cannot durably write the final-test registry.") from exc


def _write_checkpoint(seq: int, *, create: bool = False) -> None:
    """Detect even a clean-line truncation of the append-only registry."""
    head_path = REGISTRY_PATH.with_name(REGISTRY_PATH.name + ".head")
    temporary = (
        head_path if create else head_path.with_name(head_path.name + "." + uuid.uuid4().hex)
    )
    try:
        data = {
            "seq": seq,
            "registry_sha256": hashlib.sha256(REGISTRY_PATH.read_bytes()).hexdigest(),
        }
        content = (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        fd = os.open(temporary, flags, 0o600)
        try:
            remaining = memoryview(content)
            while remaining:
                written = os.write(fd, remaining)
                if written <= 0:
                    raise OSError("checkpoint write failed")
                remaining = remaining[written:]
            os.fsync(fd)
        finally:
            os.close(fd)
        if not create:
            os.replace(temporary, head_path)
        _sync_directory(head_path.parent)
    except OSError as exc:
        raise FinalTestGuardError("Cannot durably checkpoint the final-test registry.") from exc
    finally:
        if not create:
            try:
                temporary.unlink(missing_ok=True)
            except OSError as exc:
                raise FinalTestGuardError("Cannot remove a temporary registry checkpoint.") from exc


def _append(state: _State, event: str, **fields: Any) -> None:
    record = {"event": event, "seq": state.seq + 1, **fields}
    _apply_event(state, record)
    _write_record(record)
    _write_checkpoint(state.seq)


def initialize_registry() -> Path:
    """Create the genesis record only if missing; never reset an existing registry."""
    with _locked_registry(create_parent=True):
        if REGISTRY_PATH.exists() or REGISTRY_PATH.is_symlink():
            _read_registry()
        else:
            head_path = REGISTRY_PATH.with_name(REGISTRY_PATH.name + ".head")
            if head_path.exists() or head_path.is_symlink():
                raise FinalTestGuardError(
                    "Final-test registry is missing but its checkpoint remains; "
                    "curation is blocked."
                )
            _write_record({"event": "genesis", "seq": 0, "version": 1}, create=True)
            _write_checkpoint(0, create=True)
    return REGISTRY_PATH


def begin_holdout_resource(kind: str, name: str) -> str:
    """Persist an unresolved intent before a provider resource may be created."""
    if kind not in _KINDS:
        raise FinalTestGuardError("Unsupported holdout resource kind.")
    _identifier(name)
    if not name.startswith(PREFIX) or len(name) == len(PREFIX):
        raise FinalTestGuardError("Holdout resource names must use the required prefix.")
    with _locked_registry():
        state = _read_registry()
        if name.casefold() in {identifier.casefold() for identifier in state.identifiers}:
            raise FinalTestGuardError("Holdout resource name has already been used.")
        intent_id = str(uuid.uuid4())
        _append(state, "intent", intent_id=intent_id, kind=kind, name=name)
        return intent_id


def record_holdout_resource(intent_id: str, resource_id: str) -> None:
    """Record a real provider ID without resolving the intent."""
    _intent_uuid(intent_id)
    _identifier(resource_id)
    with _locked_registry():
        state = _read_registry()
        intent = state.intents.get(intent_id)
        if intent is None:
            raise FinalTestGuardError("Unknown holdout intent.")
        if intent.resource_id is not None:
            if intent.resource_id == resource_id:
                return
            raise FinalTestGuardError("Conflicting provider ID for holdout intent.")
        if intent.terminal is not None:
            raise FinalTestGuardError("A resolved holdout intent cannot record a provider ID.")
        if resource_id.casefold() in state.resource_owners:
            raise FinalTestGuardError("Provider ID belongs to another holdout intent.")
        _append(state, "resource", intent_id=intent_id, resource_id=resource_id)


def complete_holdout_resource(intent_id: str) -> None:
    """Resolve an intent only after its real provider ID has been recorded."""
    _intent_uuid(intent_id)
    with _locked_registry():
        state = _read_registry()
        intent = state.intents.get(intent_id)
        if intent is None:
            raise FinalTestGuardError("Unknown holdout intent.")
        if intent.terminal == "complete":
            return
        if intent.terminal is not None or intent.resource_id is None:
            raise FinalTestGuardError("Holdout intent has no recorded provider ID.")
        _append(state, "complete", intent_id=intent_id)


def abandon_holdout_resource(
    intent_id: str, *, status: int, request_id: str | None = None,
) -> None:
    """Resolve a known-not-created intent after an authoritative HTTP rejection."""
    _intent_uuid(intent_id)
    status, request_id = _rejection(status, request_id)
    with _locked_registry():
        state = _read_registry()
        intent = state.intents.get(intent_id)
        if intent is None:
            raise FinalTestGuardError("Unknown holdout intent.")
        if intent.terminal == "abandon" and (intent.status, intent.request_id) == (
            status, request_id,
        ):
            return
        if intent.terminal is not None or intent.resource_id is not None:
            raise FinalTestGuardError("Holdout intent cannot be abandoned.")
        _append(state, "abandon", intent_id=intent_id, status=status, request_id=request_id)


def register_holdout_artifacts(*, identifiers: Any = (), task_sha256s: Any = ()) -> None:
    """Register resource identifiers/names and task digests, never prompt or label text."""
    if isinstance(identifiers, (str, bytes)) or isinstance(task_sha256s, (str, bytes)):
        raise FinalTestGuardError("Artifact evidence must be supplied as collections.")
    try:
        ids = {_identifier(value) for value in identifiers}
        digests = {_task_digest(value) for value in task_sha256s}
    except TypeError as exc:
        raise FinalTestGuardError("Artifact evidence must be supplied as collections.") from exc
    with _locked_registry():
        state = _read_registry()
        new_ids = sorted(ids - state.identifiers)
        new_hashes = sorted(digests - state.task_sha256s)
        if new_ids or new_hashes:
            _append(state, "artifacts", identifiers=new_ids, task_sha256s=new_hashes)


def _inspect_sources(state: _State, sources: tuple[Any, ...]) -> None:
    identifiers = {value.casefold() for value in state.identifiers}
    stack = list(sources)
    seen: set[int] = set()
    retained: list[Any] = []
    while stack:
        value = stack.pop()
        if value is None or isinstance(value, (bool, int, float)):
            continue
        if isinstance(value, Path):
            try:
                stack.append(str(value.resolve()))
            except (OSError, RuntimeError) as exc:
                raise FinalTestGuardError("Cannot resolve a curation source path.") from exc
        if isinstance(value, os.PathLike):
            value = os.fspath(value)
        if isinstance(value, (bytes, bytearray)):
            try:
                value = bytes(value).decode("utf-8")
            except UnicodeError as exc:
                raise FinalTestGuardError("Cannot inspect a non-UTF-8 curation source.") from exc
        if isinstance(value, str):
            folded = value.casefold()
            if any(alias in folded for alias in _ALIASES):
                raise FinalTestGuardError("Curation source refers to the held-out final test.")
            if any(
                folded == identifier
                or (len(identifier) >= _LONG_ID_LENGTH and identifier in folded)
                for identifier in identifiers
            ):
                raise FinalTestGuardError("Curation source contains a held-out identifier.")
            try:
                digest = (
                    hashlib.sha256(value.encode("utf-8")).hexdigest() if state.task_sha256s else ""
                )
            except UnicodeError as exc:
                raise FinalTestGuardError("Cannot inspect a curation source string.") from exc
            if digest in state.task_sha256s or folded in state.task_sha256s:
                raise FinalTestGuardError("Curation source contains a held-out task.")
            text = value.lstrip()
            if text.startswith(("{", "[", '"')):
                try:
                    decoded = json.loads(
                        text, object_pairs_hook=_unique_object, parse_constant=_invalid_constant,
                    )
                except json.JSONDecodeError:
                    pass
                except (ValueError, TypeError) as exc:
                    raise FinalTestGuardError(
                        "Cannot safely inspect a JSON curation source."
                    ) from exc
                except RecursionError as exc:
                    raise FinalTestGuardError("Cannot inspect deeply nested JSON.") from exc
                else:
                    if decoded != value:
                        stack.append(decoded)
            continue
        if id(value) in seen:
            continue
        seen.add(id(value))
        retained.append(value)
        if isinstance(value, Mapping):
            stack.extend(value.keys())
            stack.extend(value.values())
        elif isinstance(value, (list, tuple, set, frozenset)):
            stack.extend(value)
        elif is_dataclass(value) and not isinstance(value, type):
            stack.extend(getattr(value, item.name) for item in fields(value))
        elif hasattr(value, "__dict__"):
            stack.append(vars(value))
        else:
            raise FinalTestGuardError("Cannot inspect a curation source object.")


@contextmanager
def curation_session() -> Iterator[None]:
    """Keep resource creation excluded until a curation operation has finished."""
    if getattr(_ACTIVE_CURATION, "state", None) is not None:
        yield
        return
    with _locked_registry():
        state = _read_registry()
        if any(intent.terminal is None for intent in state.intents.values()):
            raise FinalTestGuardError(
                "A final-test resource intent is unresolved; curation is blocked."
            )
        _ACTIVE_CURATION.state = state
        try:
            yield
        finally:
            del _ACTIVE_CURATION.state


def assert_curation_allowed(*sources: Any) -> None:
    """Block curation on missing/corrupt state, unresolved intents, or held-out evidence."""
    with curation_session():
        _inspect_sources(_ACTIVE_CURATION.state, sources)
