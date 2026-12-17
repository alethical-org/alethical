import { hrefFor } from '../routes';

export const accounts = [
  ['overview', 'Overview'],
  ['candidate-committees', 'Candidate committees'],
  ['pacs', 'PACs'],
  ['party-units', 'Party units'],
  ['contributions', 'Contributions'],
  ['expenditures', 'Expenditures'],
  ['filings', 'Filings'],
];
type Section = { value: string; label: string; path?: string };
export const sections: Record<string, readonly Section[]> = {
  'campaign-finance': accounts.map(([value, label]) => ({ value, label })),
  elections: [
    { value: 'overview', label: 'Overview' },
    { value: 'races-and-candidates', label: 'Races and candidates' },
    { value: 'results', label: 'Results' },
    {
      value: 'money-by-race',
      label: 'Money by race',
      path: hrefFor('money-by-race', { id: 'house' }),
    },
    { value: 'districts', label: 'Districts' },
    { value: 'historical-elections', label: 'Elections' },
  ],
  bills: [
    { value: 'overview', label: 'Overview' },
    { value: 'bills', label: 'Bills' },
    {
      value: 'legislators',
      label: 'Legislators',
      path: hrefFor('legislators', {}, { service: 'current' }),
    },
    { value: 'committees', label: 'Committees' },
    { value: 'votes', label: 'Votes' },
    { value: 'activity', label: 'Recent activity' },
  ],
  lobbying: [
    { value: 'overview', label: 'Overview' },
    { value: 'lobbyists', label: 'Lobbyists' },
    { value: 'lobbying-associations', label: 'Lobbying associations' },
    { value: 'registrations', label: 'Registrations' },
  ],
  vendors: [
    { value: 'overview', label: 'Overview' },
    { value: 'who-received-the-money', label: 'Who received money?' },
    { value: 'payments', label: 'Payments' },
    { value: 'paying-committees', label: 'Paying committees' },
    {
      value: 'compare-vendor-names',
      label: 'Compare vendor names',
      path: hrefFor('vendor-names'),
    },
  ],
  donors: [
    { value: 'overview', label: 'Overview' },
    { value: 'individuals', label: 'Individuals' },
    {
      value: 'donors-by-employer',
      label: 'Donors by employer',
      path: hrefFor('employers'),
    },
  ],
};
