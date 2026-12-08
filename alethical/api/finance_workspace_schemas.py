"""Client intent only. Evidence and ownership always come from the server."""

from typing import Annotated, Literal
from urllib.parse import unquote, urlsplit
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    field_validator,
    model_validator,
)

Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]
Version = Annotated[int, Field(ge=1)]
SubjectKind = Literal[
    "legislator",
    "candidate",
    "committee",
    "lobbyist",
    "principal",
    "bill",
    "payee",
    "donor",
]


def check_text(value):
    if isinstance(value, str):
        if "\0" in value or any(0xD800 <= ord(c) <= 0xDFFF for c in value):
            raise ValueError("Use valid text")
    elif isinstance(value, dict):
        for key, item in value.items():
            check_text(key)
            check_text(item)
    elif isinstance(value, list):
        for item in value:
            check_text(item)
    return value


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    _valid_text = model_validator(mode="before")(check_text)


def local_path(value: str) -> str:
    decoded = unquote(value)
    if (
        not value.startswith("/")
        or decoded.startswith("//")
        or "\\" in decoded
        or any(ord(c) < 32 for c in decoded)
        or len(value) > 4096
    ):
        raise ValueError("Use a local product address")
    parsed = urlsplit(value)
    if (
        parsed.netloc
        or parsed.scheme
        or parsed.path.startswith(("/api/", "/internal/"))
    ):
        raise ValueError("Use a local product address")
    return value


class Trail(Input):
    label: Label
    path: str
    _path = field_validator("path")(local_path)


class Context(Input):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=1000)
    ] = ""
    scope: dict[str, JsonValue] = Field(default_factory=dict)
    trail: list[Trail] = Field(default_factory=list, max_length=64)
    position: str = "/home"
    focus_key: str | None = Field(None, max_length=512)
    _path = field_validator("position")(local_path)


class Selection(Input):
    context: Context
    source_version: Label
    mode: Literal["selected", "all_filtered"]
    evidence_set_id: UUID | None = None
    ids: list[Label] | None = Field(None, max_length=1000)

    @model_validator(mode="after")
    def valid_mode(self):
        if (self.mode == "selected") != (self.ids is not None):
            raise ValueError("Supply selected identifiers only for a selected scope")
        if self.evidence_set_id is not None and self.mode != "all_filtered":
            raise ValueError("A complete saved set requires all filtered results")
        return self


class Mutation(Input):
    request_id: UUID


class SaveSearch(Mutation):
    context: Context
    matter_id: UUID | None = None


class InvestigationPick(Input):
    id: Label
    title: str = Field(min_length=1, max_length=4096)
    detail: str | None = Field(None, max_length=4096)


class SaveInvestigation(Mutation):
    context: Context
    source_version: Label
    picks: list[InvestigationPick] = Field(max_length=1000)
    scroll_y: int = Field(ge=0, le=2_147_483_647)

    @field_validator("picks")
    @classmethod
    def unique_picks(cls, rows):
        if len({row.id for row in rows}) != len(rows):
            raise ValueError("Each selection must occur once")
        return rows


class CreateReport(Mutation):
    title: Label
    contexts: list[Context] = Field(default_factory=list, max_length=64)
    groups: list[Selection] = Field(default_factory=list, max_length=64)
    matter_id: UUID | None = None


class ReportSelection(Input):
    groups: list[Selection] = Field(max_length=64)
    report_id: UUID | None = None
    expected_revision: Version | None = None

    @model_validator(mode="after")
    def validate_target(self):
        if (self.report_id is None) != (self.expected_revision is None):
            raise ValueError("Include the current revision with a saved draft")
        return self


class AssembleReport(ReportSelection):
    request_id: UUID
    title: Label


class EditDraft(Mutation):
    expected_revision: Version
    title: Label | None = None
    matter_id: UUID | None = None
    remove_finding_ids: list[Label] = Field(default_factory=list, max_length=1000)
    add_groups: list[Selection] = Field(default_factory=list, max_length=64)
    contexts: list[Context] = Field(default_factory=list, max_length=64)


class DeleteDraft(Mutation):
    expected_revision: Version


class SaveVersion(Mutation):
    expected_revision: Version
    base_version: Version | None = None
    checked_revision: Label | None = None


class CreateMatter(Mutation):
    name: Label
    type: Literal["client", "engagement", "campaign", "issue"]
    parent_client_id: UUID | None = None


class CreateWatchlist(Mutation):
    name: Label


class Subject(Input):
    kind: SubjectKind
    id: Label


class AddSubject(Mutation):
    expected_revision: Version
    subject: Subject


class StartDraft(Mutation):
    expected_revision: Version
    base_version: Version


class PrepareSet(Mutation):
    context: Context
    source_version: Label
