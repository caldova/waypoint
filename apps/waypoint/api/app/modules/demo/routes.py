"""Routes registered only when demo mode is on."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from ...common.auth import UserContext, require_admin, require_reader
from .runtime import DemoRuntime, get_demo_runtime

router = APIRouter(tags=["demo"])


def require_runtime() -> DemoRuntime:
    runtime = get_demo_runtime()
    if runtime is None:
        raise HTTPException(status_code=404, detail="Not found.")
    return runtime


@router.get("/demo/status")
async def demo_status(
    _user: Annotated[UserContext, Depends(require_reader)],
    runtime: Annotated[DemoRuntime, Depends(require_runtime)],
) -> dict[str, Any]:
    return runtime.status()


@router.post("/demo/reset")
async def demo_reset(
    _user: Annotated[UserContext, Depends(require_admin)],
    runtime: Annotated[DemoRuntime, Depends(require_runtime)],
) -> dict[str, Any]:
    return await runtime.reset()


@router.get("/clock")
async def business_clock(
    runtime: Annotated[DemoRuntime, Depends(require_runtime)],
) -> dict[str, str]:
    """Business 'now' so pages can show elapsed and relative times against pinned dates."""

    return {
        "now": runtime.clock.now().isoformat(),
        "time_zone": runtime.bundle.state["clock"]["timezone"],
    }


@router.get("/source-documents/index")
async def source_document_index(
    _user: Annotated[UserContext, Depends(require_reader)],
    runtime: Annotated[DemoRuntime, Depends(require_runtime)],
) -> list[dict[str, str]]:
    return [
        {"ref": doc.ref, "title": doc.title, "media_type": doc.media_type}
        for doc in runtime.documents.index()
    ]


@router.get("/source-documents/raw")
async def source_document_raw(
    _user: Annotated[UserContext, Depends(require_reader)],
    runtime: Annotated[DemoRuntime, Depends(require_runtime)],
    ref: Annotated[str, Query(min_length=1)],
) -> Response:
    document = runtime.documents.lookup(ref)
    if document is None:
        raise HTTPException(status_code=404, detail=f"Source document '{ref}' not found.")
    return Response(
        content=runtime.documents.resolve_document_bytes(ref, "source").data or b"",
        media_type=document.media_type,
        headers={"Cache-Control": "no-store"},
    )


@router.get("/source-documents")
async def source_document(
    _user: Annotated[UserContext, Depends(require_reader)],
    runtime: Annotated[DemoRuntime, Depends(require_runtime)],
    ref: Annotated[str, Query(min_length=1)],
) -> dict[str, str]:
    document = runtime.documents.lookup(ref)
    if document is None:
        raise HTTPException(status_code=404, detail=f"Source document '{ref}' not found.")
    text = runtime.documents.read_text(ref) or ""
    return {
        "ref": document.ref,
        "title": document.title,
        "media_type": document.media_type,
        "text": text,
    }
