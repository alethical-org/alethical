import { defineConfig } from 'vitest/config';

import { GROUPS } from './src/landing/connections';
import { usSpelling } from './scripts/usSpelling.mjs';

// The Alethical.AI web app. No framework plugin: Vite compiles TSX itself, and the
// shell needs nothing more than that. Alethical.AI prints US spelling, including in
// the wording it imports from @alethical/shared (scripts/usSpelling.mjs).
// Real-data checks before a release: with FINANCE_QA_PROXY set, the dev server
// forwards GET and HEAD requests under /api to the shared API as the same origin,
// with a desktop browser's identity, and refuses every other method with 405, so
// a local build can read records but never write them. Nothing here ships in the
// build.
const qaProxy = process.env.FINANCE_QA_PROXY
  ? {
      '/api': {
        target: 'https://api.alethical.com',
        changeOrigin: true,
        bypass(req: { method?: string }, res: { statusCode: number; end: () => void } | undefined) {
          if (req.method === 'GET' || req.method === 'HEAD') return undefined;
          if (res) {
            res.statusCode = 405;
            res.end();
          }
          return false;
        },
        headers: {
          accept: 'application/json',
          'accept-language': 'en-US,en;q=0.9',
          'user-agent':
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36',
        },
      },
    }
  : undefined;

export default defineConfig({
  plugins: [
    usSpelling(),
    {
      // The same diagram coordinates must work in first-response HTML and in
      // the interactive page. The site's CSP permits our CSS files, not style attributes.
      name: 'landing-diagram-grid',
      resolveId(id) {
        if (id === 'virtual:landing-diagram-grid.css') return '\0' + id;
      },
      load(id) {
        if (id !== '\0virtual:landing-diagram-grid.css') return;
        return GROUPS.flatMap(({ runs }) =>
          runs.flatMap(({ id: run, columns, nodes }) => {
            const selector = `.lp-run-drawing--${run}`;
            const rows = 1 + Math.max(...nodes.map(([, , row]) => row));
            return [
              `${selector} { --run-columns: ${columns}; --run-fixed-rows: ${rows}; }`,
              ...nodes.map(
                ([name, column, row]) =>
                  `${selector} [data-node="${name}"] { grid-column: ${column + 1}; grid-row: ${row + 1} / span 2; }`,
              ),
            ];
          }),
        ).join('\n');
      },
    },
  ],
  server: { port: 5174, strictPort: true, proxy: qaProxy },
  preview: { port: 5174, strictPort: true },
  build: { outDir: 'dist', sourcemap: true },
  // Use the simulated browser's per-window storage. Node 22's experimental
  // localStorage can shadow it and has no backing file in test workers.
  test: { environment: 'jsdom', execArgv: ['--no-experimental-webstorage'] },
});
