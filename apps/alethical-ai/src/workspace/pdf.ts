import { citationAction } from '../sourceLinks';
import fontkit from '@pdf-lib/fontkit';
import {
  PDFDocument,
  PDFName,
  PDFString,
  PDFHexString,
  endMarkedContent,
  PDFOperator,
  PDFOperatorNames,
  rgb,
  type PDFFont,
  type PDFPage,
} from 'pdf-lib';
import type { ReportDetail } from './api';
import {
  day,
  external,
  scopeText,
  retrievalLine,
  meaningfulTrail,
  repeatsTitle,
  sourceReaderUrl,
} from './pieces';
import {
  datedVersion,
  displayNote,
  exactSourceAmounts,
  fieldText,
  findingFields,
  label,
  money,
  shareLabel,
} from './outputs';

const ink = rgb(0.055, 0.12, 0.15),
  teal = rgb(0.03, 0.34, 0.41),
  inset = 48,
  lineWidth = 612 - 2 * inset;
type Face = { font: PDFFont; points: Set<number> };
type TextRun = { text: string; face: Face | null };

function runs(text: string, faces: Face[]): TextRun[] {
  const result: TextRun[] = [];
  for (const ch of text) {
    const face = faces.find((f) => f.points.has(ch.codePointAt(0)!)) ?? null;
    const last = result.at(-1);
    if (last && last.face === face) last.text += ch;
    else result.push({ text: ch, face });
  }
  return result;
}
function surface() {
  const ctx = document.createElement('canvas').getContext('2d');
  if (!ctx) throw new Error('Could not render a report character');
  return ctx;
}
export async function reportPdf(r: ReportDetail): Promise<Blob> {
  const doc = await PDFDocument.create();
  doc.registerFontkit(fontkit);
  doc.setTitle(r.title);
  doc.setCreator('Alethical.AI');
  // Static instances of the site's SIL-licensed Inter face, readable by PDF viewers.
  const fonts = [
    new URL('./inter-latin.ttf', import.meta.url),
    new URL('./inter-latin-ext.ttf', import.meta.url),
  ];
  const faces: Face[] = await Promise.all(
    fonts.map(async (url) => {
      const result = await fetch(url);
      if (!result.ok) throw new Error('Report font unavailable');
      const font = await doc.embedFont(await result.arrayBuffer(), {
        subset: true,
      });
      return { font, points: new Set(font.getCharacterSet()) };
    }),
  );
  let page: PDFPage,
    y = 0;
  function newPage() {
    page = doc.addPage([612, 792]);
    page.drawSvgPath('M8,92 L46,10 L46,92 Z M92,92 L54,10 L54,92 Z', {
      x: inset - 2,
      y: 760,
      scale: 0.22,
      color: teal,
    });
    page.drawText('ALETHICAL.AI', {
      font: faces[0].font,
      size: 11,
      x: inset + 24,
      y: 744,
      color: ink,
    });
    page.drawText(String(doc.getPageCount()), {
      font: faces[0].font,
      size: 9,
      x: 548,
      y: 32,
      color: ink,
    });
    y = 713;
  }
  newPage();
  const measurer = surface();
  function width(run: TextRun, size: number) {
    if (run.face) return run.face.font.widthOfTextAtSize(run.text, size);
    measurer.font = size + 'px sans-serif';
    return measurer.measureText(run.text).width;
  }
  function measure(text: string, size: number) {
    return runs(text, faces).reduce((n, run) => n + width(run, size), 0);
  }
  async function line(text: string, size: number, href?: string) {
    if (y < 60 + size) newPage();
    let x = inset;
    for (const run of runs(text, faces)) {
      const w = width(run, size);
      if (run.face)
        page.drawText(run.text, {
          font: run.face.font,
          size,
          x,
          y,
          color: href ? teal : ink,
        });
      else {
        // Use the device's fallback fonts for scripts outside Inter's subsets.
        // PDF ActualText retains the original Unicode for extraction and accessibility.
        const ctx = surface(),
          scale = 3;
        ctx.canvas.width = Math.max(1, Math.ceil(w * scale) + 4);
        ctx.canvas.height = Math.ceil(size * 1.7 * scale);
        ctx.scale(scale, scale);
        ctx.font = size + 'px sans-serif';
        ctx.fillStyle = '#0E1F26';
        ctx.fillText(run.text, 0, size * 1.2);
        const image = await doc.embedPng(ctx.canvas.toDataURL('image/png'));
        const props = doc.context.obj({
          ActualText: PDFHexString.fromText(run.text),
        });
        page.pushOperators(
          PDFOperator.of(PDFOperatorNames.BeginMarkedContentSequence, [
            PDFName.of('Span'),
            props.toString(),
          ]),
        );
        page.drawImage(image, {
          x,
          y: y - size * 0.5,
          width: ctx.canvas.width / scale,
          height: ctx.canvas.height / scale,
        });
        page.pushOperators(endMarkedContent());
      }
      x += w;
    }
    if (href) {
      const annotation = doc.context.obj({
        Type: 'Annot',
        Subtype: 'Link',
        Rect: [inset, y - 2, x, y + size + 1],
        Border: [0, 0, 0],
        A: { Type: 'Action', S: 'URI', URI: PDFString.of(href) },
      });
      page.node.addAnnot(doc.context.register(annotation));
    }
    y -= size * 1.48;
  }
  async function write(text: string, size = 11, href?: string) {
    for (const paragraph of text.split(/\r?\n/)) {
      let current = '';
      for (const word of paragraph.split(/\s+/)) {
        if (!word) continue;
        const joined = current ? current + ' ' + word : word;
        if (measure(joined, size) <= lineWidth) {
          current = joined;
          continue;
        }
        if (current) {
          await line(current, size, href);
          current = '';
        }
        for (const ch of word) {
          if (current && measure(current + ch, size) > lineWidth) {
            await line(current, size, href);
            current = '';
          }
          current += ch;
        }
      }
      if (current) await line(current, size, href);
    }
  }
  async function heading(text: string, size = 15) {
    if (y < 115) newPage();
    y -= 11;
    await write(text, size);
    y -= 3;
  }
  await write(r.title, 22);
  await write(datedVersion(r));
  for (const c of r.contexts) {
    if (!repeatsTitle(r.title, c.question)) await heading(c.question);
    const scope = scopeText(c, r);
    if (scope) await write(scope);
    const trail = meaningfulTrail(c);
    if (trail.length) await write('Started from ' + trail.map((t) => t.label).join(' › '));
  }
  await heading('Selected findings');
  for (const [i, f] of r.findings.entries()) {
    if (y < 125) newPage();
    await write(i + 1 + '. ' + f.title, 13);
    const groups = f.kind === 'filing_flow' ? [] : (f.export_rows.chart ?? []);
    for (const row of groups) {
      const figure = row.amount == null ? 'Amount not reported' : money(String(row.amount));
      const count = row.rows_behind_group;
      await write(
        [
          row.group,
          figure,
          shareLabel(row.share_of_in_scope_dollars),
          count == null ? 'Count not reported' : count + (Number(count) === 1 ? ' row' : ' rows'),
        ].join(' · '),
      );
    }
    if (groups.length && groups[0].denominator != null)
      await write('Share of ' + money(String(groups[0].denominator)) + ' in-scope cash');
    for (const [k, v] of findingFields(f)) {
      if (groups.length && (k === 'in_scope_total' || groups.some((row) => row.group === k)))
        continue;
      await write(label(k) + ': ' + fieldText(k, v));
    }
    const amounts = exactSourceAmounts(f);
    if (amounts && f.citations.length) await write('Citation · ' + amounts, 10);
    for (const c of f.citations) {
      await write(
        [
          c.source,
          c.locator,
          c.pdf_page ? 'Page ' + c.pdf_page : null,
          c.source_version,
          retrievalLine(c),
        ]
          .filter(Boolean)
          .join(' · '),
      );
      const original = sourceReaderUrl(c),
        source = external(c.source_url);
      if (original)
        await write(
          citationAction(c, c.document_id || c.original_url ? 'Open original' : 'View source') +
            (c.pdf_page ? ' · page ' + c.pdf_page : ''),
          10,
          original,
        );
      if (source && source !== original) await write('View source', 10, source);
    }
    for (const q of f.qualifications) await write(displayNote(q));
    y -= 10;
  }
  for (const t of r.totals)
    await write(
      money(t.amount) +
        ' · ' +
        t.count +
        ' payment ' +
        (t.count === 1 ? 'row' : 'rows') +
        ' with a reported amount' +
        (t.missing_count ? ' · ' + t.missing_count + ' without an amount' : ''),
      13,
    );
  if (r.gaps.length) {
    await heading('Missing information');
    for (const gap of r.gaps) await write(displayNote(gap));
  }
  if (r.versions.length > 1) {
    await heading('Versions');
    for (const v of r.versions) await write('Version ' + v.version + ' · ' + day(v.as_of));
  }
  const bytes = await doc.save();
  return new Blob([new Uint8Array(bytes)], { type: 'application/pdf' });
}
