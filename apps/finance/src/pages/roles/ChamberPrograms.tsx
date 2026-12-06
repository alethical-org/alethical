import { Link } from '../../router';
import { withFrom } from '../../returnContext';
import { hrefFor } from '../../routes';

const programSource = 'https://www.mnchamber.com/your-voice/elections';
const policyQuestion = hrefFor('investigate', {}, { q: 'HF 5' });

export function ChamberPosition({ here, signer = false }: { here: string; signer?: boolean }) {
  return (
    <section className="role-expanded">
      <h2>Bills and positions</h2>
      <p>
        On Jan 21, 2025, the Minnesota Chamber of Commerce supported 2 provisions of HF 5 concerning
        the gas tax inflator and the delivery fee
      </p>
      <Link to={withFrom(policyQuestion, here)}>
        HF 5 · House Transportation Finance and Policy Committee
      </Link>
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
        <Link to={withFrom(hrefFor('source-document', { id: 'hf5-chamber' }, { page: '2' }), here)}>
          Open signed letter, page 2
        </Link>
      </details>
    </section>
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
      <a href={programSource} target="_blank" rel="noreferrer">
        How the Chamber describes its political programs
      </a>
    </section>
  );
}
