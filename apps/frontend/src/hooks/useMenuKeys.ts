import { useEffect, useRef } from 'react';
import type { View } from 'react-native';

/**
 * Keyboard use of a small menu on the web: opening moves to the chosen row, the
 * arrow keys move between rows, Enter or Space picks one, Escape or Tab closes, and
 * closing returns to the button.
 */
export function useMenuKeys(open: boolean, close: () => void) {
  const buttonRef = useRef<View>(null);
  const menuRef = useRef<View>(null);
  const closeRef = useRef(close);
  closeRef.current = close;

  useEffect(() => {
    if (!open || typeof document === 'undefined') return;
    const button = buttonRef.current as unknown as HTMLElement | null;
    const menu = menuRef.current as unknown as HTMLElement | null;
    const rows = () => Array.from(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? []);
    (menu?.querySelector<HTMLElement>('[aria-current="true"]') ?? rows()[0])?.focus({
      preventScroll: true,
    });
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        closeRef.current();
        return;
      }
      const row = rows().find((item) => item === document.activeElement);
      if (event.key === ' ' && row) {
        event.preventDefault();
        row.click();
        return;
      }
      // Tab moves on from the button, so the menu is never left open behind it.
      if (event.key === 'Tab') closeRef.current();
      const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
      if (!step) return;
      event.preventDefault();
      const all = rows();
      const at = all.indexOf(document.activeElement as HTMLElement);
      all[(at + step + all.length) % all.length]?.focus();
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      button?.focus({ preventScroll: true });
    };
  }, [open]);

  return { buttonRef, menuRef };
}
