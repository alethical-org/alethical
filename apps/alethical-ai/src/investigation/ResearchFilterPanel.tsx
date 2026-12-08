import { FilterIcon } from '../ui/FilterIcon';
import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import './researchFilterPanel.css';

/** In-place filters remain beside the search, with space to reach every control. */
export function ResearchFilterPanel({
  children,
  clear,
}: {
  children: ReactNode | ((open: boolean) => ReactNode);
  clear?: () => void;
}) {
  const [open, setOpen] = useState(false),
    [position, setPosition] = useState({ left: 0, width: 300 });
  const button = useRef<HTMLButtonElement>(null),
    panel = useRef<HTMLDivElement>(null),
    id = useId();
  function close() {
    setOpen(false);
    button.current?.focus();
  }
  function measure() {
    const bounds = button.current?.getBoundingClientRect();
    if (!bounds) return;
    const width = Math.min(320, window.innerWidth - 32);
    setPosition({
      left: Math.max(16, Math.min(bounds.left, window.innerWidth - width - 16)) - bounds.left,
      width,
    });
  }
  useEffect(() => {
    if (!open) return;
    function outside(e: PointerEvent) {
      const target = e.target as Node;
      if (!panel.current?.contains(target) && !button.current?.contains(target)) setOpen(false);
    }
    function key(e: KeyboardEvent) {
      if (
        e.key === 'Escape' &&
        !panel.current?.querySelector('[aria-haspopup="listbox"][aria-expanded="true"]')
      )
        close();
    }
    document.addEventListener('pointerdown', outside);
    document.addEventListener('keydown', key);
    window.addEventListener('resize', measure);
    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('keydown', key);
      window.removeEventListener('resize', measure);
    };
  }, [open]);
  return (
    <div className="rf-wrap" data-open={open || undefined}>
      <button
        className="rf-trigger"
        ref={button}
        type="button"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => {
          measure();
          setOpen(!open);
        }}
      >
        <FilterIcon />
        Filters
      </button>
      <div
        id={id}
        ref={panel}
        role={open ? 'dialog' : undefined}
        aria-label="Filters"
        className="rf-panel"
        hidden={!open}
        style={position}
      >
        <h3>Filters</h3>
        <div className="rf-fields">
          {typeof children === 'function' ? children(open) : children}
        </div>
        <div className="rf-actions">
          {clear && (
            <button type="button" onClick={clear}>
              Clear filters
            </button>
          )}
          <button type="button" onClick={close}>
            Done
          </button>
        </div>
      </div>
    </div>
  );
}
