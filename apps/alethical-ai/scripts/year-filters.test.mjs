// @vitest-environment node
import { readdirSync, readFileSync } from 'node:fs';
import { resolve, relative, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import ts from 'typescript';
import { expect, it } from 'vitest';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '../../..');
const read = (path) => readFileSync(resolve(root, path), 'utf8');
const allLabel = /\ball (?:filing |reporting |program |election |spending )?years\b/i;
const mentionsYear = /year|\byr\b/i;

// Check each control separately. A label in another filter or a comment
// elsewhere on the page cannot satisfy this control.
function missingChoices(code) {
  const file = ts.createSourceFile(
    'source.tsx',
    code,
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TSX,
  );
  const missing = [];
  function visit(node) {
    if (ts.isJsxElement(node) || ts.isJsxSelfClosingElement(node)) {
      const opening = node.openingElement ?? node;
      const tag = opening.tagName.getText(file);
      const attrs = opening.attributes.getText(file);
      const getAttr = (name) =>
        opening.attributes.properties
          .find((p) => p.name?.getText(file) === name)
          ?.initializer?.getText(file) ?? '';
      const text = node.getText(file);
      const title = ['name', 'label', 'aria-label', 'accessibilityLabel'].map(getAttr).join(' ');
      const parent = node.parent;
      const labeled =
        ts.isJsxElement(parent) && parent.openingElement.tagName.getText(file) === 'label';
      const label = labeled ? parent.getText(file) : '';
      const menu =
        /^(select|Dropdown|Select|Picker|FilterSelect|YearPicker|YearSelect|FilterDropdown|FieldMenu|Chips|FilterChips|ChipGroup|SegmentedControl|ChoiceGroup)$/i.test(
          tag,
        );
      const group =
        /role=["'](?:group|radiogroup|listbox)["']/.test(attrs) &&
        /(?:^|[\s"'`])years?\b/i.test(title) &&
        /<(?:button|Pressable|input)\b/.test(text);
      const input =
        /^(input|TextInput)$/i.test(tag) &&
        mentionsYear.test(
          title +
            getAttr('value') +
            getAttr('onChange') +
            (labeled
              ? parent.children
                  .filter(ts.isJsxText)
                  .map((t) => t.text)
                  .join(' ')
              : ''),
        );
      const menuYear =
        mentionsYear.test(
          title + getAttr('value') + getAttr('selectedValue') + getAttr('options') + label,
        ) && !/sort/i.test(title);
      if ((menu && menuYear) || group || input) {
        let scope = getAttr('options') || text;
        if (input) {
          const holder = labeled ? parent.parent : parent;
          scope = (holder.children ?? [])
            .filter(
              (child) =>
                ts.isJsxElement(child) &&
                /^(button|Pressable)$/.test(child.openingElement.tagName.getText(file)),
            )
            .map((child) => child.getText(file))
            .join(' ');
        }
        const optionName =
          /^\{(\w+)\}$/.exec(getAttr('options'))?.[1] ??
          (group && /\{(\w+)\.map\(/.exec(text)?.[1]);
        if (optionName) {
          let container = node.parent;
          while (container && !ts.isBlock(container)) container = container.parent;
          for (const stmt of container?.statements ?? []) {
            if (ts.isVariableStatement(stmt)) {
              for (const d of stmt.declarationList.declarations)
                if (d.name.getText(file) === optionName) scope += d.initializer?.getText(file);
            }
            if (
              ts.isExpressionStatement(stmt) &&
              stmt.getText(file).startsWith(optionName + '.unshift(')
            )
              scope += stmt.getText(file);
          }
        }
        scope = scope.replace(/\{\/\*[\s\S]*?\*\/\}/g, '');
        if (!allLabel.test(scope) && !/\bALL_YEARS\b/.test(scope)) {
          const line = file.getLineAndCharacterOfPosition(node.getStart(file)).line + 1;
          missing.push({ line, tag, attrs: attrs.replace(/\s+/g, ' ').slice(0, 88) });
        }
      }
    }
    ts.forEachChild(node, visit);
  }
  visit(file);
  return missing;
}

it('detects missing year choices even beside a working filter', () => {
  expect(
    missingChoices(
      '<form><label>Year<input value={year} placeholder="All years" /></label></form>',
    ),
  ).toHaveLength(1);
  const sample =
    '<><select value={year}><option>All years</option></select><label>Filing year<select><option>2025</option></select></label><Dropdown name="Year" options={years}/><div role="group" aria-label="Year"><button>2025</button></div></>';
  expect(missingChoices(sample).map((issue) => issue.tag)).toEqual(['select', 'Dropdown', 'div']);
});

it('checks year filters across both apps', () => {
  const issues = [];
  for (const app of ['alethical-ai', 'frontend']) {
    const dir = resolve(root, 'apps', app, 'src');
    for (const name of readdirSync(dir, { recursive: true })) {
      if (!/\.tsx$/.test(name) || /__tests__|\.(test|spec)\./.test(name)) continue;
      const path = relative(root, resolve(dir, name));
      const code = read(path);
      if (!mentionsYear.test(code)) continue;
      for (const issue of missingChoices(code))
        issues.push(path + ':' + issue.line + ' ' + issue.tag + ' ' + issue.attrs);
    }
  }
  expect(issues).toEqual([]);
});

it('keeps All years in the brief, design review, build and independent audit', () => {
  const rule = 'docs/design/design-principles.md';
  expect(read(rule)).toContain(
    'Every year filter on Alethical.com and Alethical.ai must offer a working All years option.',
  );
  for (const file of [
    'AGENTS.md',
    'CLAUDE.md',
    'docs/design/web-interface-audit.md',
    ...['design-intake', 'design-review', 'design-build'].map(
      (name) => '.claude/skills/' + name + '/SKILL.md',
    ),
  ]) {
    expect(read(file), file).toContain('design-principles.md#year-filters');
    expect(read(file), file).toMatch(allLabel);
  }
});
