import {
  LOBBYING_PAGE_SIZE,
  lobbyingDonationSort,
  lobbyingDonationYear,
  lobbyingListOptions,
  lobbyingSpendingSort,
  lobbyingSpendingYear,
  type LobbyingListOptions,
  type LobbyingLobbyistsPage,
  type LobbyingPrincipalsPage,
} from './lobbyingTypes';

// Both the HTML response and the app cache pages by the requested filters.
// Reject a mismatched read before it can populate that cache or label a subtotal.
export function matchesLobbyingPage(
  kind: 'lobbyists' | 'principals',
  data: LobbyingLobbyistsPage | LobbyingPrincipalsPage,
  options: LobbyingListOptions,
): boolean {
  const { q, page } = lobbyingListOptions(options);
  if (
    data.q !== q ||
    data.limit !== LOBBYING_PAGE_SIZE ||
    data.offset !== (page - 1) * LOBBYING_PAGE_SIZE
  )
    return false;
  if (kind === 'lobbyists') {
    const year = lobbyingDonationYear(options.year) ?? null;
    return (
      'lobbyists' in data &&
      data.scope === 'filing' &&
      data.sort === lobbyingDonationSort(options.sort) &&
      (data.requested_year ?? null) === year &&
      (!data.donations || data.donations.year === year)
    );
  }
  const year = lobbyingSpendingYear(options.year) ?? null;
  return (
    'principals' in data &&
    (year === null ? data.scope === 'all' : data.scope === undefined) &&
    (data.year ?? null) === year &&
    data.sort === lobbyingSpendingSort(options.sort)
  );
}
