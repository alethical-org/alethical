import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

const web = readFileSync(join(__dirname, '..', 'LegislatorProfileWebScreen.tsx'), 'utf8');
const mobile = readFileSync(join(__dirname, '..', 'LegislatorProfileMobileScreen.tsx'), 'utf8');

describe('Legislator Profile roadmap actions', () => {
  it.each([
    ['web', web],
    ['mobile', mobile],
  ])(
    'drops the disabled claim button and plans Claimed profiles after Why the votes? on %s',
    (_name, source) => {
      expect(source).not.toContain('claimPreviewStyle');
      expect(source).not.toContain('Claim this profile');
      expect(source).toContain('{CLAIMED_PROFILES_TITLE}');
      expect(source).toContain('{CLAIMED_PROFILES_BODY}');
      expect(source.indexOf('Why the votes?')).toBeLessThan(
        source.indexOf('{CLAIMED_PROFILES_TITLE}'),
      );
      expect(source).toContain('Features we plan to build<');
      expect(source).toContain('<LegislatorClaimCard');
      expect(source).not.toContain('claimOpen');
      expect(source).not.toContain('Claim profile sheet');
      expect(source).not.toContain('function ClaimModal');
    },
  );

  it.each([
    ['web', web],
    ['mobile', mobile],
  ])('keeps both roadmap cards visually unfinished on %s', (_name, source) => {
    expect(source).toContain('backgroundColor: t.colors.surfaces.s100');
    expect(source).toContain("borderStyle: 'dashed'");
    expect(source).toContain("borderColor: 'rgba(17,21,15,0.22)'");
    expect(source).toContain('borderRadius: 16');
  });

  it.each([
    ['web', web],
    ['mobile', mobile],
  ])('builds the vote specimen from a real member vote on %s', (_name, source) => {
    expect(source).toContain('useLegislatorVotes');
    expect(source).toMatch(/(?:vote|previewVote)\.billCode/);
    expect(source).toMatch(/formatMonoDate\((?:vote|previewVote)\.date\)/);
    expect(source).toMatch(/(?:vote|previewVote)\.chamber\.toUpperCase\(\)/);
    expect(source).not.toContain('voteSkeletonChip');
    expect(source).not.toContain('HF 0000');
    expect(source).not.toContain('MMM 0, 2026');
  });

  it.each([
    ['web', web],
    ['mobile', mobile],
  ])('keeps Ask on preset questions only on %s', (_name, source) => {
    expect(source).toContain('Ask about these issues');
    expect(source).toContain(
      'Topics from this legislator’s bills. Answers cite the public record.',
    );
    expect(source).not.toContain('No account needed — answers cite the public record');
    expect(source).not.toContain('<TextInput');
    expect(source).not.toContain('accessibilityLabel="Ask"');
  });

  it('gives the mobile Ask section the same spoken name as its heading', () => {
    expect(mobile).toContain('accessibilityLabel="Ask about these issues"');
  });

  it.each([
    ['web', web],
    ['mobile', mobile],
  ])('shows committee leadership only when a role exists on %s', (_name, source) => {
    expect(source).toContain('{role ? (');
    expect(source).toContain('{role.toUpperCase()}');
    expect(source).toContain('paddingHorizontal: 10');
    expect(source).toContain('fontSize: 10');
    expect(source).toContain('letterSpacing: 0.9');
  });

  it.each([
    ['web', web],
    ['mobile', mobile],
  ])('asks the vote question directly on %s', (_name, source) => {
    expect(source).toContain('Wonder why {');
    expect(source).not.toContain('See a roll call and wonder why');
  });
});
