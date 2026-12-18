"""Station records for signed-in readers, with shared checks and originals for editors."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field
from uuid import UUID

from alethical.api.finance_source_routes import FinanceSourceRoute
from fastapi import (
    APIRouter,
    Body,
    Depends,
    HTTPException,
    Path,
    Query,
    Request,
    Response,
)
from starlette.background import BackgroundTask
from starlette.responses import StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from alethical.api import finance_media_buys_schemas as schema
from alethical.api.finance_access import (
    require_finance_access,
    require_finance_editor,
    require_finance_read,
)
from alethical.api.problems import problem_exception
from alethical.api.services import finance_advertising, finance_advertising_findings
from alethical.api.services import finance_media_buys as media
from alethical.api.services import finance_national_files as national
from alethical.api.services import finance_national_search as search
from alethical.api.services import finance_station_checks as checks
from alethical.api.services import finance_station_queue as station_queue
from alethical.api.services import tv_ad_review as review
from alethical.api.services import tv_ads as reader
from alethical.api.services import finance_versions
from alethical.api.services.finance_access import FinanceAccount
from alethical.db import models as m
from alethical.db.session import get_db

router = APIRouter(
    route_class=FinanceSourceRoute,
    prefix="/finance/media-buys",
    dependencies=[Depends(require_finance_read)],
)

CONNECTION_KINDS = {
    "committee",
    "candidate",
    "principal",
    "election",
    "race",
    "name",
    "person",
    "legislator",
    "organization",
}


def records(db: Session = Depends(get_db)):
    try:
        yield db
    except LookupError:
        db.rollback()
        raise problem_exception(404, "Not Found", "Not found.") from None
    except ValueError:
        db.rollback()
        raise problem_exception(
            422, "Unprocessable Entity", "That request does not name a held record."
        ) from None
    except SQLAlchemyError:
        db.rollback()
        raise problem_exception(
            503,
            "Records unavailable",
            "Records are temporarily unavailable. Try again.",
            type_slug="service-unavailable",
        ) from None


def checking(db: Session = Depends(get_db)):
    """A check's database session: a check that breaks a rule is refused whole,
    with that rule's fixed sentence as the detail, so a person can fix it."""
    try:
        yield db
    except LookupError:
        db.rollback()
        raise problem_exception(404, "Not Found", "Not found.") from None
    except checks.CorrectionRace:
        db.rollback()
        raise problem_exception(
            409,
            "Conflict",
            "This fact was corrected a moment ago. Reload and check.",
        ) from None
    except ValueError as refusal:
        db.rollback()
        raise problem_exception(422, "Check not saved", str(refusal)) from None
    except SQLAlchemyError:
        db.rollback()
        raise problem_exception(
            503,
            "Records unavailable",
            "Records are temporarily unavailable. Try again.",
            type_slug="service-unavailable",
        ) from None


VERSION = Path(pattern=r"^[a-f0-9]{64}$")


def saved(row) -> dict:
    return {
        "data": {
            "id": str(row.id),
            "status": "withdrawn" if row.withdrawn_at else "checked",
        }
    }


def answer(model):
    """The route's answer, with only the fields its model names."""
    return {
        "response_model": schema.FinanceAnswer[model],
        "response_model_exclude_unset": True,
    }


@router.get("/counts", **answer(schema.FinanceCounts))
def counts(
    account: FinanceAccount = Depends(require_finance_access),
    db: Session = Depends(records),
) -> dict:
    return {"data": reader.counts(db, originals=account.can_edit)}


@router.get("/sources", **answer(schema.FinanceSources))
def sources(db: Session = Depends(records)) -> dict:
    return {"data": media.sources(db)}


@router.get("/recent", **answer(schema.FinanceRecent))
def recent(
    account: FinanceAccount = Depends(require_finance_access),
    db: Session = Depends(records),
) -> dict:
    return {"data": reader.recent(db, originals=account.can_edit)}


@router.get("/browse", **answer(schema.FinanceBrowse))
def browse(
    tab: str = "folders",
    q: str = Query("", max_length=200),
    station: str = "",
    year: int | None = Query(None, ge=1900, le=2200),
    category: str = Query("", max_length=200),
    page: int = Query(1, ge=1, le=42),
    default_year: bool = False,
    version: str | None = Query(
        None,
        pattern=r"^[0-9a-f]{16}$",
        description="The version an earlier page returned; 409 when its sources changed.",
    ),
    search_scope: Literal["files", "tab"] = "files",
    account: FinanceAccount = Depends(require_finance_access),
    db: Session = Depends(records),
) -> dict:
    token = finance_versions.check(db, version, "station")
    return {
        "data": {
            "version": token,
            **media.browse(
                db,
                originals=account.can_edit,
                tab=tab,
                q=q,
                station=station,
                year=year,
                category=category,
                page=page,
                default_year=default_year,
                search_scope=search_scope,
            ),
        }
    }


@router.get("/advertising")
def advertising(
    registration: str = Query(min_length=1, max_length=20, pattern=r"^[^\x00]+$"),
    year: int | None = Query(None, ge=1900, le=2200),
    all_years: bool = False,
    direction: Literal["committee", "independent", "about"] = "committee",
    offset: int = Query(0, ge=0, le=2147483647),
    limit: int = Query(25, ge=1, le=100),
    version: str | None = Query(None, pattern=r"^[0-9a-f]{16}$"),
    account: FinanceAccount = Depends(require_finance_access),
    db: Session = Depends(records),
):
    if all_years and year is not None:
        raise HTTPException(422, "Choose a single filing year or all years")
    return {
        "data": finance_advertising.advertising(
            db,
            registration=registration,
            year=year,
            all_years=all_years,
            direction=direction,
            offset=offset,
            limit=limit,
            version=version,
            originals=account.can_edit,
        )
    }


@router.get("/advertising/documents")
def advertising_documents(
    registration: str = Query(min_length=1, max_length=20, pattern=r"^[^\x00]+$"),
    year: int = Query(ge=1900, le=2200),
    account: FinanceAccount = Depends(require_finance_access),
):
    return {
        "data": {
            group: finance_advertising_findings.documents_for(registration, year, group)
            for group in ("orders", "gifts")
        }
    }


@router.get("/advertising/candidate-registration")
def advertising_candidacy(candidate_id: str = Query(pattern=r"^[a-f0-9]{64}$")):
    from alethical.api.services import investigation_documents

    return {"data": investigation_documents.advertising_candidacy(candidate_id)}


@router.get("/vendor-mentions")
def vendor_mentions(
    vendor: str = Query(min_length=1, max_length=200, pattern=r"^[^\x00]+$"),
    year: int | None = Query(None, ge=1900, le=2200),
    all_years: bool = False,
    offset: int = Query(0, ge=0, le=2147483647),
    limit: int = Query(25, ge=1, le=100),
    version: str | None = Query(None, pattern=r"^[0-9a-f]{16}$"),
    db: Session = Depends(records),
):
    if all_years and year is not None:
        raise HTTPException(422, "Choose a single filing year or all years")
    return {
        "data": finance_advertising.mentions(
            db,
            vendor=vendor,
            year=year,
            all_years=all_years,
            offset=offset,
            limit=limit,
            version=version,
        )
    }


@router.get("/connections", **answer(schema.FinanceConnected))
def connections(
    kind: str,
    target: str = Query(max_length=200),
    account: FinanceAccount = Depends(require_finance_access),
    db: Session = Depends(records),
) -> dict:
    if kind not in CONNECTION_KINDS:
        raise ValueError("Unsupported connection kind")
    return {"data": media.connected(db, kind, target, originals=account.can_edit)}


@router.get(
    "/queue",
    dependencies=[Depends(require_finance_editor)],
    **answer(schema.FinanceQueue),
)
def queue(
    q: str = Query("", max_length=200),
    station: str = Query("", max_length=40),
    sort: Literal["suggested", "newest"] = "suggested",
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    version: str | None = Query(
        None,
        pattern=r"^[0-9a-f]{16}$",
        description="The version an earlier page returned; 409 when its sources changed.",
    ),
    db: Session = Depends(records),
) -> dict:
    token = finance_versions.check(db, version, "station")
    return {
        "data": {
            "version": token,
            **station_queue.queue(
                db, q=q, station=station, sort=sort, limit=limit, offset=offset
            ),
        }
    }


@router.get(
    "/files/{key}/suggestions",
    dependencies=[Depends(require_finance_editor)],
    **answer(schema.FinanceSuggestions),
)
def suggestions(
    key: str,
    version: str = Query(pattern=r"^[a-f0-9]{64}$"),
    db: Session = Depends(records),
) -> dict:
    return {"data": station_queue.suggestions(db, key, version)}


@router.get(
    "/files/{key}",
    dependencies=[Depends(require_finance_editor)],
    **answer(schema.FinanceFileDetail),
)
def file_detail(
    key: str,
    version: str | None = Query(None, pattern=r"^[a-f0-9]{64}$"),
    db: Session = Depends(records),
) -> dict:
    return {"data": media.file_detail(db, key, version)}


@router.get("/public-copies/{copy_id}")
def public_copy(copy_id: UUID, db: Session = Depends(records)) -> Response:
    publication = db.get(m.TVAdPublication, copy_id)
    if (
        publication is None
        or publication.facility_id not in reader.STATIONS
        or publication.status != "approved"
    ):
        raise problem_exception(404, "Not Found", "This public copy is unavailable.")
    return Response(
        review.read_artifact(publication),
        media_type="application/pdf",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/files/{key}/pages/{page}", dependencies=[Depends(require_finance_editor)])
def page_image(
    key: str,
    page: int,
    version: str = Query(pattern=r"^[a-f0-9]{64}$"),
    db: Session = Depends(records),
) -> Response:
    """The original page as the station filed it, never a public copy."""
    facility, file_id = reader.identity(key)
    return Response(
        review.render_original_page(db, facility, file_id, version, page),
        media_type="image/png",
        headers={"Cache-Control": "private, no-store"},
    )


@router.get("/folders/{key}", **answer(schema.FinanceFolder))
def folder(
    key: str,
    account: FinanceAccount = Depends(require_finance_access),
    db: Session = Depends(records),
) -> dict:
    return {
        "data": media.folder(db, key)
        if account.can_edit
        else reader.folder_detail(db, key)
    }


@router.get("/agencies/{key}", **answer(schema.FinanceAgency))
def agency(
    key: str,
    account: FinanceAccount = Depends(require_finance_access),
    db: Session = Depends(records),
) -> dict:
    token = finance_versions.check(db, None, "station")
    return {
        "data": {
            "version": token,
            **reader.agency_detail(db, key, originals=account.can_edit),
        }
    }


@router.get("/stations/{key}", **answer(schema.FinanceStation))
def station(
    key: str,
    account: FinanceAccount = Depends(require_finance_access),
    db: Session = Depends(records),
) -> dict:
    return {
        "data": media.station(db, key)
        if account.can_edit
        else reader.station_detail(db, key)
    }


@router.get(
    "/files/{key}/versions/{version}/target-preview",
    dependencies=[Depends(require_finance_editor)],
    **answer(schema.FinanceTargetPreview),
)
def target_preview(
    key: str,
    version: str = VERSION,
    kind: str = Query(max_length=40),
    target_id: str = Query(max_length=2000),
    election_stage: str | None = Query(None, max_length=40),
    money_office: str | None = Query(None, max_length=60),
    money_district: str | None = Query(None, max_length=60),
    role: str | None = Query(None, max_length=500),
    db: Session = Depends(checking),
) -> dict:
    return {
        "data": checks.target_preview(
            db,
            key,
            version,
            kind,
            target_id,
            election_stage=election_stage,
            money_office=money_office,
            money_district=money_district,
            role=role,
        )
    }


@router.post(
    "/files/{key}/versions/{version}/facts",
    status_code=201,
    **answer(schema.FinanceCheckSaved),
)
def add_fact(
    key: str,
    version: str = VERSION,
    payload: dict = Body(),
    account: FinanceAccount = Depends(require_finance_access),
    db: Session = Depends(checking),
) -> dict:
    row = checks.add_fact(db, account, key, version, payload)
    db.commit()
    return saved(row)


@router.post(
    "/files/{key}/versions/{version}/connections",
    status_code=201,
    **answer(schema.FinanceCheckSaved),
)
def add_connection(
    key: str,
    version: str = VERSION,
    payload: dict = Body(),
    account: FinanceAccount = Depends(require_finance_access),
    db: Session = Depends(checking),
) -> dict:
    row = checks.add_connection(db, account, key, version, payload)
    db.commit()
    return saved(row)


def _withdraw(db, model, check_id, payload):
    if not isinstance(payload, dict) or set(payload) != {"reason"}:
        raise ValueError("A withdrawal takes its reason and nothing else")
    row = checks.withdraw(db, model, check_id, payload["reason"])
    db.commit()
    return saved(row)


@router.post("/facts/{check_id}/withdraw", **answer(schema.FinanceCheckSaved))
def withdraw_fact(
    check_id: UUID, payload: dict = Body(), db: Session = Depends(checking)
) -> dict:
    return _withdraw(db, m.FinanceTVFact, check_id, payload)


@router.post("/connections/{check_id}/withdraw", **answer(schema.FinanceCheckSaved))
def withdraw_connection(
    check_id: UUID, payload: dict = Body(), db: Session = Depends(checking)
) -> dict:
    return _withdraw(db, m.FinanceTVConnection, check_id, payload)


@router.get("/national-files", **answer(schema.FinanceBrowse))
def national_files(
    request: Request,
    q: str = Query("", max_length=200),
    page: int = Query(1, ge=1, le=100000),
    preview: bool = False,
    version: str | None = Query(None, pattern=r"^[a-f0-9]{16}$"),
    db: Session = Depends(records),
) -> dict:
    result = national.browse(db, q, page, version, preview)
    sources = getattr(request.state, "finance_reader_sources", None)
    if sources:
        sources.link_public_copies(result["rows"], "version_id")
    return {"data": result}


@router.get(
    "/national-files/{key}",
    dependencies=[Depends(require_finance_editor)],
    **answer(schema.FinanceNationalFile),
)
def national_detail(
    key: str,
    version: str | None = Query(None, pattern=r"^[a-f0-9]{64}$"),
    db: Session = Depends(records),
) -> dict:
    return {"data": national.detail(national.original(db, key, version))}


@router.get(
    "/national-files/{key}/original",
    dependencies=[Depends(require_finance_editor)],
    response_class=StreamingResponse,
    responses={200: {"content": {"application/pdf": {}}}},
)
def national_original(
    key: str,
    version: str = Query(pattern=r"^[a-f0-9]{64}$"),
    db: Session = Depends(records),
) -> StreamingResponse:
    row, store = national.held_source(db, key, version)
    body = national.open_original(row, store)

    def chunks():
        try:
            while chunk := body.read(256 * 1024):
                yield chunk
        finally:
            body.close()

    return StreamingResponse(
        chunks(),
        media_type="application/pdf",
        background=BackgroundTask(body.close),
        headers={
            "Cache-Control": "private, no-store",
            "Content-Length": str(row.byte_size),
            "Content-Disposition": f'inline; filename="fcc-{version[:16]}.pdf"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/national-files/{key}/text",
    dependencies=[Depends(require_finance_editor)],
    **answer(schema.FinanceOriginalText),
)
def national_text(
    key: str,
    version: str = Query(pattern=r"^[a-f0-9]{64}$"),
    db: Session = Depends(records),
) -> dict:
    row, store = national.held_source(db, key, version)
    return {"data": national.document_text(row, store)}


def _ready(db: Session):
    try:
        ready = search.FILES.current(db)
    except LookupError:
        raise problem_exception(
            503, "Search unavailable", "Filings could not be loaded. Try again."
        ) from None
    # The search reads local disk only. Return the connection first.
    db.close()
    return ready


FileYear = Annotated[int, Field(ge=1990, le=2100)] | Literal["all"]


@router.get("/filings", **answer(schema.FinanceFilings))
def all_filings(
    request: Request,
    q: str = Query("", max_length=200),
    year: FileYear = Query(2026),
    doctype: Literal["all", "orders"] = "all",
    pdf: Literal["", "yes"] = "",
    sort: Literal["date", "name"] = "date",
    page: int = Query(1, ge=1, le=search.MAX_PAGE),
    preview: bool = False,
    db: Session = Depends(records),
) -> dict:
    ready = _ready(db)
    sources = getattr(request.state, "finance_reader_sources", None)
    result = search.filings(
        ready,
        include_hash=sources is not None,
        q=q.strip(),
        year=year,
        doctype=doctype,
        pdf_only=pdf == "yes",
        sort=sort,
        page=page,
        preview=preview,
    )
    if sources:
        sources.link_public_copies(result["rows"], "_content_hash")
    return {"data": result}


@router.get("/filing-advertisers", **answer(schema.FinanceFilingFolders))
def filing_advertisers(
    q: str = Query("", max_length=200),
    year: FileYear = Query(2026),
    page: int = Query(1, ge=1, le=search.MAX_PAGE),
    db: Session = Depends(records),
) -> dict:
    ready = _ready(db)
    return {"data": search.advertisers(ready, q=q.strip(), year=year, page=page)}


@router.get("/filing-outlets", **answer(schema.FinanceFilingOutlets))
def filing_outlets(
    q: str = Query("", max_length=200),
    year: FileYear = Query(2026),
    page: int = Query(1, ge=1, le=search.MAX_PAGE),
    db: Session = Depends(records),
) -> dict:
    ready = _ready(db)
    return {"data": search.outlets(ready, q=q.strip(), year=year, page=page)}


@router.get("/filings/{key}", **answer(schema.FinanceFilingDetail))
def filing_detail(
    key: str = Path(max_length=200), db: Session = Depends(records)
) -> dict:
    ready = _ready(db)
    try:
        return {"data": search.filing(ready, key)}
    except LookupError:
        raise problem_exception(
            404, "Not found", "This filing is not in the index."
        ) from None
