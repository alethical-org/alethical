"""Open a signed-in investigator's retained primary document at its original page."""

from fastapi import APIRouter, Depends, Query, Response

from alethical.api.finance_access import require_finance_access
from alethical.api.problems import problem_exception
from alethical.api.services import investigation_documents as documents

router = APIRouter(
    prefix="/finance/investigations/documents",
    dependencies=[Depends(require_finance_access)],
)


@router.get(
    "/{document_id}",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def original(
    document_id: str, version: str | None = Query(None, pattern="^[0-9a-f]{64}$")
):
    try:
        doc = documents.document_original(document_id)
    except documents.OriginalUnavailable as exc:
        raise problem_exception(
            503, "Service Unavailable", "This original could not be opened."
        ) from exc
    if doc is None or (version is not None and doc.sha256 != version):
        raise problem_exception(404, "Not Found", "This original is unavailable.")
    return Response(
        doc.body,
        media_type="application/pdf",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'inline; filename="{doc.filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
