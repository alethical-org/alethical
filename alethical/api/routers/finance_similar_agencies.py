"""Spelling suggestions on Alethical.AI's exact printed-agency page."""

from alethical.api.finance_source_routes import FinanceSourceRoute
from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from alethical.api.finance_access import require_finance_read, require_finance_access
from alethical.api.services.finance_access import FinanceAccount
from alethical.api.problems import problem_exception
from alethical.api.services import finance_similar_agencies as similar
from alethical.db.session import get_db

router = APIRouter(
    route_class=FinanceSourceRoute,
    prefix="/finance/media-buys",
    dependencies=[Depends(require_finance_read)],
)


@router.get("/agencies/{key}/similar-names")
def similar_agencies(
    key: str = Path(pattern=r"^[0-9a-f]{64}$"),
    limit: int = Query(default=25, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    version: str | None = Query(default=None, pattern=r"^[0-9a-f]{16}$"),
    exclude_key: list[str] | None = Query(default=None),
    account: FinanceAccount = Depends(require_finance_access),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return {
            "data": similar.read(
                db,
                key=key,
                limit=limit,
                offset=offset,
                version=version,
                originals=account.can_edit,
                excluded_keys=exclude_key or (),
            )
        }
    except LookupError:
        raise problem_exception(404, "Not Found", "Not found.") from None
    except (similar.Unavailable, SQLAlchemyError):
        db.rollback()
        raise problem_exception(
            503,
            "Service Unavailable",
            "Similar agency names are temporarily unavailable. Try again.",
            type_slug="service-unavailable",
        ) from None


@router.get("/agencies/{key}/spellings")
def agency_spellings(
    key: str = Path(pattern=r"^[0-9a-f]{64}$"),
    version: str | None = Query(default=None, pattern=r"^[0-9a-f]{16}$"),
    account: FinanceAccount = Depends(require_finance_access),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return {
            "data": similar.read(
                db,
                key=key,
                limit=50,
                offset=0,
                version=version,
                strong_only=True,
                originals=account.can_edit,
            )
        }
    except LookupError:
        raise problem_exception(404, "Not Found", "Not found.") from None
    except (similar.Unavailable, SQLAlchemyError):
        db.rollback()
        raise problem_exception(
            503,
            "Service Unavailable",
            "Similar agency spellings are temporarily unavailable. Try again.",
            type_slug="service-unavailable",
        ) from None
