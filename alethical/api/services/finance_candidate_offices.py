"""Browse recorded candidacies using the filed office title, keeping unmapped titles."""

import re

LEVELS = (
    "Federal",
    "Statewide",
    "State legislature",
    "Local",
    "Courts",
    "Other filed offices",
)
LOCAL_GROUPS = ("City or township", "County", "School district", "Other local district")

# Only explicit office words establish a category. Keep the complete as-filed title on the row.
_RULES = [
    (
        r"(?:U\.?\s?S\.?|United States)\s+(?:Senator|Senate)",
        "Federal",
        "",
        "U.S. Senate",
    ),
    (
        r"(?:U\.?\s?S\.?|United States)\s+(?:Representative|House)",
        "Federal",
        "",
        "U.S. House",
    ),
    (r"(?:Presiden(?:t|tial))\b", "Federal", "", "President"),
    (
        r"(?:State|Minnesota) (?:Senat(?:e|or))\b",
        "State legislature",
        "",
        "State Senate",
    ),
    (
        r"(?:State|Minnesota) (?:House|Representative)\b",
        "State legislature",
        "",
        "State House",
    ),
    (
        r"(?:Governor|Lieutenant Governor)\b",
        "Statewide",
        "",
        "Governor and lieutenant governor",
    ),
    (r"Attorney General\b", "Statewide", "", "Attorney general"),
    (r"Secretary [Oo]f State\b", "Statewide", "", "Secretary of State"),
    (r"State Auditor\b", "Statewide", "", "State auditor"),
    (r"(?:Judge|Justice|Chief Justice|Associate Justice)\b", "Courts", "", None),
    (
        r"(?:City )?Council(?:member| Member| Person|or)?\b",
        "Local",
        "City or township",
        "City council",
    ),
    (r"Mayor\b", "Local", "City or township", "Mayor"),
    (r"(?:Town|Township) Supervisor\b", "Local", "City or township", "Town supervisor"),
    (r"(?:City|Town|Township)\b", "Local", "City or township", None),
    (r"County Commissioner\b", "Local", "County", "County commissioner"),
    (r"County\b", "Local", "County", None),
    (r"School Board\b", "Local", "School district", "School board member"),
    (
        r"(?:Sanitary District|Soil and Water|Watershed District|Hospital District)\b",
        "Local",
        "Other local district",
        None,
    ),
]


def classify(title: str) -> tuple[str, str, str]:
    office = re.split(r"\s+\(", title.strip(), maxsplit=1)[0]
    for pattern, level, group, name in _RULES:
        if re.match(pattern, office, re.I):
            return level, group, name or office
    return "Other filed offices", "", title


def office_options(titles, level, group, choice):
    labels = {title: classify(title) for title in titles if title}
    matching = []
    names = set()
    for title, (family, sub, name) in labels.items():
        if (level and family != level) or (group and sub != group):
            continue
        names.add(name)
        if not choice or choice == name:
            matching.append(title)
    return {
        "office_levels": [f for f in LEVELS if any(v[0] == f for v in labels.values())],
        "office_groups": [
            s for s in LOCAL_GROUPS if any(v[1] == s for v in labels.values())
        ],
        "office_choices": sorted(names),
    }, matching
