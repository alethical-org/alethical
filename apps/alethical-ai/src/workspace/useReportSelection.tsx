import { useCallback, useId, useLayoutEffect, useRef, useState } from 'react';
import { useResearchSession } from '../auth/session';
import { Link, navigate, useLocation } from '../router';
import { withFrom } from '../returnContext';
import { hrefFor } from '../routes';
import { readDraft, saveDraft } from '../ui/drafts';
import type { FindingChoice } from './api';

export function useReportPicks(scope: string) {
  const { userId } = useResearchSession();
  const key = JSON.stringify(['report-picks', userId, scope]);
  const [draft, setDraft] = useState<{ key: string; rows: FindingChoice[] } | null>(null);
  const rows = draft?.key === key ? draft.rows : (readDraft<FindingChoice[]>(key) ?? []);
  function replace(next: FindingChoice[]) {
    saveDraft(key, next);
    setDraft({ key, rows: next });
  }
  function toggle(choice: FindingChoice, checked: boolean) {
    const next = rows.filter((row) => row.id !== choice.id);
    if (checked) next.push({ id: choice.id, title: choice.title });
    replace(next);
  }
  return { rows, replace, toggle };
}

export function useReportSelection(scope: string, clearPicks: () => void, list = '1') {
  const { canUseWorkspace, userId } = useResearchSession();
  const location = useLocation();
  const choiceId = useId();
  const key = JSON.stringify([userId, scope]);
  const [saved, setSaved] = useState<{ key: string; id: string; title: string } | null>(null);
  const active = canUseWorkspace && location.searchParams.getAll('select').includes(list);
  function setActive(selecting: boolean) {
    const url = new URL(window.location.href);
    url.searchParams.delete('select', list);
    if (selecting) url.searchParams.append('select', list);
    navigate(url.pathname + url.search + url.hash, { replace: true, preserveFocus: true });
  }
  const button = useRef<HTMLButtonElement>(null);
  const focusChoice = useRef(false);
  const clear = useRef(clearPicks);
  clear.current = clearPicks;

  const historyWrite = useRef(setActive);
  historyWrite.current = setActive;
  const cancel = useCallback(() => {
    historyWrite.current(false);
    clear.current();
    button.current?.focus();
  }, []);
  function onSaved(report: { id: string; title: string }) {
    setSaved({ key, id: report.id, title: report.title });
    cancel();
  }
  useLayoutEffect(() => {
    if (!active) return;
    const inputs = () =>
      [...document.querySelectorAll<HTMLInputElement>('input[data-report-choice]')].filter(
        (input) => input.dataset.reportChoice === choiceId,
      );
    if (focusChoice.current) {
      focusChoice.current = false;
      inputs()[0]?.focus();
    }
    function escape(event: KeyboardEvent) {
      if (
        event.key !== 'Escape' ||
        event.defaultPrevented ||
        document.querySelector('[role="dialog"], dialog[open]')
      )
        return;
      const target = document.activeElement;
      const section = button.current?.closest('section, main');
      if (
        target instanceof HTMLInputElement &&
        target.dataset.reportChoice &&
        target.dataset.reportChoice !== choiceId
      )
        return;
      if (
        target !== button.current &&
        !inputs().some((input) => input === target) &&
        (!section?.contains(target) ||
          section.querySelectorAll('button[data-selecting-report]').length !== 1)
      )
        return;
      event.preventDefault();
      cancel();
    }
    document.addEventListener('keydown', escape);
    return () => document.removeEventListener('keydown', escape);
  }, [active, choiceId, cancel]);
  const control = canUseWorkspace ? (
    <>
      <button
        ref={button}
        type="button"
        data-selecting-report={active ? '' : undefined}
        className="f-btn f-btn-secondary"
        onClick={() => {
          if (active) cancel();
          else {
            setSaved(null);
            focusChoice.current = true;
            historyWrite.current(true);
          }
        }}
      >
        {active ? 'Cancel' : 'Select for Report'}
      </button>
      {saved?.key === key && (
        <span className="wk-notice" role="status">
          Saved to {saved.title}{' '}
          <Link
            to={withFrom(hrefFor('report', { id: saved.id }), location.pathname + location.search)}
          >
            Open draft
          </Link>
        </span>
      )}
    </>
  ) : null;
  return { active, control, choiceId, cancel, onSaved };
}
