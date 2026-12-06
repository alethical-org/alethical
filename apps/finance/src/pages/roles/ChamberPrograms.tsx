import { Link } from '../../router';
import { withFrom } from '../../returnContext';
import { hrefFor } from '../../routes';
import { OriginalFilingRows } from '../committee/OriginalFilingRows';
import { FilingMoneyFlow } from '../committee/FilingMoneyFlow';

const programSource = 'https://www.mnchamber.com/your-voice/elections';
const policyQuestion = hrefFor('investigate', {}, { q: 'HF 5' });

const chamberBill = '94-2025-HF5';
const letter = 'hf5-chamber';
const version = 'e5b5f92bda0704d651b2b016b24b0ba104e7ed07bc1bec539c8ed1ad5bdd3a7b';
export function isChamberPositionBill(id: string) {
  return /^94-2025-HF0*5$/i.test(id);
}
export function ChamberPosition({
  here,
  signer = false,
  bill = false,
}: {
  here: string;
  signer?: boolean;
  bill?: boolean;
}) {
  const original = (page: string) =>
    withFrom(hrefFor('source-document', { id: letter }, { page, version }), here);
  return (
    <section className="role-expanded">
      <h2>{bill ? 'Organizations and positions' : signer ? 'Activity' : 'Bills and positions'}</h2>
      <p>
        On Jan 21, 2025,{' '}
        {bill ? (
          <Link to={withFrom(hrefFor('principal', { id: '444' }), here)}>
            the Minnesota Chamber of Commerce
          </Link>
        ) : (
          'the Minnesota Chamber of Commerce'
        )}{' '}
        supported 2 provisions of{' '}
        {bill ? (
          'HF 5'
        ) : (
          <Link to={withFrom(hrefFor('bill', { id: chamberBill }), here)}>HF 5</Link>
        )}{' '}
        concerning the gas tax inflator and the delivery fee
      </p>
      <p>
        House Transportation Finance and Policy Committee ·{' '}
        <Link to={original('1')}>Read the position, page 1</Link>
      </p>
      <details>
        <summary>Signers and source</summary>
        <ul>
          <li>Bentley Graves · Director, Health Care &amp; Transportation Policy</li>
          <li>
            {signer ? (
              'Brian Cook'
            ) : (
              <Link to={withFrom(hrefFor('lobbyist', { id: '5013' }), here)}>Brian Cook</Link>
            )}{' '}
            · Director, Tax &amp; Fiscal Policy
          </li>
        </ul>
        <p>
          <Link to={original('2')}>Open signed letter, page 2</Link>
        </p>
        <Link to={withFrom(policyQuestion, here)}>Investigate this position</Link>
      </details>
    </section>
  );
}
export function ProJobsFilingLink({ here }: { here: string }) {
  return (
    <Link to={withFrom(hrefFor('investigate', {}, { q: 'Pro Jobs Majority' }), here)}>
      Chamber contributions and Pro Jobs Majority ad spending in 2022
    </Link>
  );
}
export function ChamberPrograms({ here }: { here: string }) {
  return (
    <section className="role-expanded">
      <h2>Campaign money</h2>
      <ul className="role-list">
        <li>
          <Link to={withFrom(hrefFor('committee', { id: '70001' }, { tab: 'made' }), here)}>
            Minnesota Chamber Leadership Fund PAC · Contributions to candidates
          </Link>
        </li>
        <li>
          <Link to={withFrom(hrefFor('committee', { id: '41047' }, { tab: 'independent' }), here)}>
            Pro Jobs Majority · Outside spending
          </Link>
        </li>
      </ul>
      <OriginalFilingRows view="chamber" here={here} />
      <FilingMoneyFlow here={here} />
      <a href={programSource} target="_blank" rel="noreferrer">
        How the Chamber describes its political programs
      </a>
    </section>
  );
}
