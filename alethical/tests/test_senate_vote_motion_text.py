"""What a Senate roll call decided, read from the journal text before it.

The fixtures copy the Senate journal's own wording and page layout as
pdftotext prints it, including the page number, day header, title and date
that land in the middle of the running text at every page break.
"""

from __future__ import annotations

from alethical.pipeline.votes import (
    parse_senate_vote_from_pdf,
    parse_senate_votes_scoped,
    senate_motion_text,
)

ROLL_CALL_TAIL = (
    "Those who voted in the affirmative were:\n"
    "Abeler\n"
    "Those who voted in the negative were:\n"
    "Bahr\n"
    "The motion prevailed.\n"
)

# Senate Journal, 78th day, May 17, 2026, pages 10926-10927 (H.F. No. 4102).
HF_4102_JOURNAL = (
    "CALL OF THE SENATE​\n"
    "Senator Frentz imposed a call of the Senate. The Sergeant at Arms was instructed to bring in​\n"
    "the absent members.​\n"
    "MOTIONS AND RESOLUTIONS - CONTINUED​\n"
    "SUSPENSION OF RULES​\n"
    "Senator Howe moved to suspend Rule 26.1 for the purpose of designating H.F. No. 4102 a​\n"
    "Special Order for immediate consideration, pursuant to Rule 26.​\n"
    "The question was taken on the adoption of the motion.​\n"
    "\n"
    "\f78TH DAY]​\n"
    "\n"
    "SUNDAY, MAY 17, 2026​\n"
    "\n"
    "10927​\n"
    "\n"
    "The roll was called, and there were yeas 35 and nays 32, as follows:​\n"
) + ROLL_CALL_TAIL


def test_hf_4102_reads_the_motion_across_the_page_break():
    parsed = parse_senate_vote_from_pdf(
        HF_4102_JOURNAL, 35, 32, "10926", "https://example/j.pdf"
    )

    assert parsed is not None
    assert parsed.motion_text == (
        "Senator Howe moved to suspend Rule 26.1 for the purpose of designating "
        "H.F. No. 4102 a Special Order for immediate consideration, pursuant to "
        "Rule 26."
    )


def test_question_wrapped_across_a_page_break_is_read_whole():
    prefix = (
        "H.F. No. 1141 was read the third time, as amended by the Conference Committee, and\n"
        "placed on its repassage.\n"
        "The question was taken on the repassage of the bill, as amended by the Conference\n"
        "\f10588\n"
        "JOURNAL OF THE SENATE\n"
        "[74TH DAY\n"
        "Committee.\n"
    )

    assert senate_motion_text(prefix) == (
        "Repassage of the bill, as amended by the Conference Committee"
    )


def test_page_furniture_alone_is_never_a_motion():
    # Before: the last line, "[65TH DAY" or "10927", was saved as the motion.
    text = (
        "9204\n"
        "JOURNAL OF THE SENATE\n"
        "[65TH DAY\n"
        "The roll was called, and there were yeas 54 and nays 11, as follows:\n"
    ) + ROLL_CALL_TAIL

    parsed = parse_senate_vote_from_pdf(text, 54, 11, "9203", "https://example/j")

    assert parsed is not None
    assert parsed.motion_text is None


def test_named_motion_question_takes_that_senators_motion():
    prefix = (
        "Senator Hoffman moved that the name of Senator Lucero be added as a co-author to S.F. No.\n"
        "3193. The motion prevailed.\n"
        "Senator Seeberger moved that S.F. No. 2300 be withdrawn from the Committee on Labor and\n"
        "re-referred to the Committee on Rules and Administration.\n"
        "CALL OF THE SENATE\n"
        "Senator Rasmusson imposed a call of the Senate for the balance of the proceedings on S.F. No.\n"
        "2300. The Sergeant at Arms was instructed to bring in the absent members.\n"
        "The question was taken on the adoption of the Seeberger motion.\n"
    )

    assert senate_motion_text(prefix) == (
        "Senator Seeberger moved that S.F. No. 2300 be withdrawn from the Committee "
        "on Labor and re-referred to the Committee on Rules and Administration."
    )


def test_motion_settled_by_voice_is_not_the_roll_calls_motion():
    # No question sentence, and the only motion was decided before the roll call.
    prefix = (
        "Senator Boldon moved that S.F. No. 832 be withdrawn from the Committee on State and Local\n"
        "Government and re-referred to the Committee on Health and Human Services. The motion prevailed.\n"
        "S.F. No. 2062 was read the second time.\n"
    )

    assert senate_motion_text(prefix) is None


def test_moved_sentence_without_a_question_names_the_motion():
    prefix = "Senator Murphy moved that S.F. No. 1750 be laid on the table.\n1234\n"

    assert senate_motion_text(prefix) == (
        "Senator Murphy moved that S.F. No. 1750 be laid on the table."
    )


def test_amendment_motion_text_is_not_cut_at_its_first_period():
    prefix = (
        "Senator Housley moved to amend S.F. No. 1832 as follows (A86):\n"
        'Page 85, after line 10, insert: "Sec. 16. EFFECTIVE DATE.\n'
        'This section is effective the day following final enactment."\n'
    )

    assert senate_motion_text(prefix) is None


def test_quoted_appeal_question_and_recurred_question():
    appeal = (
        "Senator Rasmusson appealed the decision of the President.\n"
        'The question was taken on "Shall the decision of the President be the\n'
        'judgment of the Senate?"\n'
    )
    recurred = (
        "The motion did not prevail.\n"
        "The question recurred on the adoption of the Kunesh motion that the foregoing recommendations\n"
        "and Conference Committee report on H.F. No. 3900 be now adopted, and that the bill be repassed\n"
        "as amended by the Conference Committee.\n"
    )

    assert senate_motion_text(appeal) == (
        "Shall the decision of the President be the judgment of the Senate?"
    )
    assert senate_motion_text(recurred) == (
        "Adoption of the Kunesh motion that the foregoing recommendations and "
        "Conference Committee report on H.F. No. 3900 be now adopted, and that "
        "the bill be repassed as amended by the Conference Committee"
    )


def test_previous_roll_calls_question_is_not_reused():
    prefix = (
        "The question was taken on the passage of the bill.\n"
        "The roll was called, and there were yeas 60 and nays 7, as follows:\n"
        "Those who voted in the affirmative were:\n"
        "Abeler\n"
        "So the bill passed and its title was agreed to.\n"
        "S.F. No. 9 was read the third time and placed on its final passage.\n"
    )

    assert senate_motion_text(prefix) is None


def test_scoped_parse_reads_a_motion_moved_before_the_bill_slice():
    # Senate Journal, 1st special session day, June 9, 2025: the urgency motion
    # names H.F. No. 3 twice, so the bill's last slice starts mid-sentence.
    journal = (
        "SUSPENSION OF RULES\n"
        "Senator Murphy moved that an urgency be declared within the meaning of Article IV, Section\n"
        "19, of the Constitution of Minnesota, with respect to H.F. No. 3 and that the rules of the Senate be\n"
        "so far suspended as to give H.F. No. 3 its second and third reading and place it on its final passage.\n"
        "The question was taken on the adoption of the motion.\n"
        "1ST DAY]\n"
        "MONDAY, JUNE 9, 2025\n"
        "55\n"
        "The roll was called, and there were yeas 45 and nays 20, as follows:\n"
    ) + ROLL_CALL_TAIL

    parsed = parse_senate_votes_scoped(journal, "HF", 3, "https://example/j.pdf")

    assert [(vote.yes_count, vote.no_count) for vote in parsed] == [(45, 20)]
    assert parsed[0].motion_text.startswith(
        "Senator Murphy moved that an urgency be declared"
    )
    assert parsed[0].motion_text.endswith("and place it on its final passage.")


def test_repair_tie_break_pairs_a_conference_report_like_the_journal():
    # SF 4612, Senate Journal p. 11363: 2 roll calls, both 35-32. The Revisor's
    # "adopted CC report" action carries the Wiklund motion's tally and "Third
    # Reading Repassed" the repassage's, the pairing every conference report
    # with distinct tallies shows (HF 1141: 39-27 motion, 42-25 repassage).
    from types import SimpleNamespace

    from alethical.pipeline.votes import ParsedVote
    from scripts.repair_senate_vote_motion_text import _pick

    def vote(motion: str) -> ParsedVote:
        return ParsedVote(motion, None, "11363", 35, 32, [], [], "https://example")

    motion = vote("Senator Wiklund moved that the foregoing recommendations ...")
    repassage = vote("Repassage of the bill, as amended by the Conference Committee")
    both = [motion, repassage]

    adopted = SimpleNamespace(action_text="Senate adopted CC report and repassed bill")
    repassed = SimpleNamespace(action_text="Third Reading Repassed")

    assert _pick(both, adopted)[0] is motion
    assert _pick(both, repassed)[0] is repassage
    assert _pick([repassage, vote("Passage of the bill")], repassed)[0] is None
