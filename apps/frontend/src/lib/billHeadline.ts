// The headline every bill card prints, and whether the bill has a current summary.
//
// Every bill is listed, summarized or not (#2761). When a bill has no current
// plain-language summary, its card does not hide, does not reuse an old summary,
// and does not push the statutory title ("A bill for an act relating to …; amending
// Minnesota Statutes 2024, section …") as its headline, which grounded-answers rule
// 10 forbids. It prints the Legislature's own one-line short description instead,
// word for word: official, short (82 characters at the median across the 6,463
// unsummarized bills in production), and plain enough to say what the bill does
// ("Limited home distillation permitted."). The card then says "Summary
// unavailable" and links the official bill page. Bill pages use that same
// description for the heading when there is no current short title.
//
// The statutory title is the last resort, for a bill whose record carries no
// description at all (0 bills in production when this was written), and it is
// clamped by the caller.

export const SUMMARY_UNAVAILABLE_LABEL = 'Summary unavailable';

export interface BillHeadlineSource {
  title: string;
  officialDescription?: string;
  aiAnalysis?: { shortTitle?: string | null; summary?: string | null } | null;
}

/** True when the bill carries a current, non-empty AI summary. */
export function hasCurrentSummary(bill: Partial<BillHeadlineSource>): boolean {
  return Boolean(bill.aiAnalysis?.summary?.trim());
}

export interface BillHeadline {
  text: string;
  /** True only when nothing better than the long statutory title exists. */
  isStatutoryTitle: boolean;
}

export function billHeadline(bill: BillHeadlineSource): BillHeadline {
  const shortTitle = bill.aiAnalysis?.shortTitle?.trim();
  if (shortTitle) return { text: shortTitle, isStatutoryTitle: false };
  const description = bill.officialDescription?.trim();
  if (description) return { text: description, isStatutoryTitle: false };
  return { text: bill.title, isStatutoryTitle: true };
}

/** The bill page keeps its heading concise even when no description is available. */
export function billDetailHeading(
  bill: Pick<BillHeadlineSource, 'aiAnalysis' | 'officialDescription'> & { identifier: string },
): string {
  return billHeadline({
    title: bill.identifier,
    officialDescription: bill.officialDescription,
    aiAnalysis: hasCurrentSummary(bill) ? bill.aiAnalysis : null,
  }).text;
}
