"""Dated source references for specific lobbying activity and named firms."""

from alethical.api.services import investigation_documents as docs
from alethical.api.services.finance_name_matching import direct_text


def read(*, firm="", registration="", query="", firms=False):
    catalogue = docs._catalog()
    facts = catalogue["findings"]
    # The Board confirms each profile identity; the legislature dates the particular activity.
    agenda = facts["estenson-taft-trucking-agenda"]
    registered = facts["estenson-trucking-2025-registration"]
    letter = facts["hf5-chamber-position"]
    records = [
        {
            "lobbyist": "Jeremy Estenson",
            "registration": "1772",
            "client": agenda["fields"]["represented_client"],
            "entity_id": registered["fields"]["client_registration"],
            "firm": agenda["fields"]["firm"],
            "date": agenda["fields"]["date"],
            "activity": "Listed on the House agenda for HF 1242",
            "note": agenda["qualifications"][0],
            "citations": [*agenda["citations"], *registered["citations"]],
        },
        {
            "lobbyist": letter["fields"]["second_signer"],
            "registration": "5013",
            "client": letter["fields"]["party"],
            "entity_id": "444",
            "firm": None,
            "date": letter["fields"]["date"],
            "activity": "Signed the Minnesota Chamber’s letter on HF 5",
            "note": letter["fields"]["stance"],
            "citations": letter["citations"],
        },
    ]
    rows = []
    for r in records:
        if (
            (firms and not r["firm"])
            or (firm and r["firm"] != firm)
            or (registration and r["registration"] != registration)
        ):
            continue
        if (
            query
            and not direct_text(query.strip(), r["lobbyist"])
            and query.strip().casefold()
            not in " ".join(
                str(r[k] or "")
                for k in ("lobbyist", "client", "firm", "activity", "registration")
            ).casefold()
        ):
            continue
        sources = []
        seen = set()
        for ref in r.pop("citations"):
            source = catalogue["documents"][ref["document_id"]]
            key = (source["official_url"], ref["pdf_page"])
            if key not in seen:
                seen.add(key)
                sources.append(
                    {
                        "url": key[0],
                        "page": key[1],
                        "label": source["title"],
                        "locator": ref["locator"],
                    }
                )
        rows.append({**r, "sources": sources})
    return {"rows": rows, "total": len(rows)}
