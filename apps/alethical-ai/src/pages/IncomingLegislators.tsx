import {
  filterIncomingLegislators,
  incomingDeparture,
  INCOMING_LEGISLATOR_SEARCH_LABEL,
  PENDING_ROSTER_MESSAGE,
  rosterDate,
  rosterSeat,
  type IncomingLegislatorRoster,
} from '@alethical/shared/legislatorRosterViews';

export function IncomingLegislators({
  roster,
  search,
  onSearch,
}: {
  roster: IncomingLegislatorRoster;
  search: string;
  onSearch: (query: string) => void;
}) {
  const departure = incomingDeparture(roster);
  const members = filterIncomingLegislators(roster.members, search);
  return (
    <section aria-label="Incoming Legislators" className="pp-results">
      <p>
        {roster.status === 'pending'
          ? PENDING_ROSTER_MESSAGE
          : `Scheduled to take office ${rosterDate(roster.term_start)}. Check Current Legislators for who is serving.`}
      </p>
      <p>
        <a href={roster.source_url}>Minnesota Legislative Reference Library</a>
        {' · Checked on '}
        {rosterDate(roster.checked_on)}
      </p>
      {departure && (
        <p>
          <a href={departure.href}>{departure.text}</a>
        </p>
      )}
      <form
        className="pp-search"
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          onSearch(search);
        }}
      >
        <input
          className="f-field pp-field"
          maxLength={200}
          type="search"
          aria-label="Search incoming legislators by name or district"
          placeholder={INCOMING_LEGISLATOR_SEARCH_LABEL}
          value={search}
          onChange={(event) => onSearch(event.target.value)}
        />
        <button className="f-btn" type="submit">
          Search
        </button>
      </form>
      <p role="status">{members.length === 1 ? '1 legislator' : `${members.length} legislators`}</p>
      <ul className="pp-roster-list">
        {members.map((member) => (
          <li key={member.member_id}>
            <a href={member.record_url}>{member.name}</a>
            <span>
              {rosterSeat(member.chamber, member.district_code)}
              {member.party ? ` · ${member.party}` : ''}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
