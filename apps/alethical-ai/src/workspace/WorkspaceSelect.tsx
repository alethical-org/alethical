import { Chevron } from '../ui/parts';
import './workspaceSelect.css';

export function WorkspaceSelect({
  value,
  onChange,
  options,
}: {
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
}) {
  return (
    <span className="wk-select">
      <span aria-hidden="true">{options.find((option) => option.value === value)?.label}</span>
      <Chevron direction="down" />
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </span>
  );
}
