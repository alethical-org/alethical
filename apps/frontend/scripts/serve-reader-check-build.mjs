#!/usr/bin/env node
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const port = Number(process.env.ALETHICAL_READER_PORT ?? 4173);
if (!Number.isInteger(port) || port < 1024 || port > 65535) throw new Error('Invalid reader port');
const root = resolve(fileURLToPath(new URL('../dist/', import.meta.url)));
const types = {
  '.html': 'text/html',
  '.js': 'text/javascript',
  '.css': 'text/css',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.woff2': 'font/woff2',
  '.json': 'application/json',
};
const SNAPSHOT_START = '<!--alethical:page-snapshot-->';
const SNAPSHOT_END = '<!--/alethical:page-snapshot-->';
function withoutHomeSnapshot(html) {
  const start = html.indexOf(SNAPSHOT_START);
  const end = html.indexOf(SNAPSHOT_END);
  if (start < 0 || end < start) throw new Error('Shell lost its first-paint slot');
  return html.slice(0, start + SNAPSHOT_START.length) + html.slice(end);
}
createServer(async (request, response) => {
  if (!['GET', 'HEAD'].includes(request.method)) {
    response.writeHead(405).end();
    return;
  }
  try {
    const path = resolve(
      root,
      `.${decodeURIComponent(new URL(request.url, 'http://127.0.0.1').pathname)}`,
    );
    if (path !== root && !path.startsWith(root + sep)) {
      response.writeHead(403).end();
      return;
    }
    let body;
    let extension = extname(path);
    try {
      body = await readFile(path);
    } catch {
      if (extension) {
        response.writeHead(404).end();
        return;
      }
      body = await readFile(resolve(root, 'index.html'));
      extension = '.html';
      // The shell carries Home's first paint. Production clears that slot on
      // every other address (api/page.ts), so a reader never sees Home's links
      // before another page draws; serve the same here.
      if (path !== root) body = Buffer.from(withoutHomeSnapshot(body.toString('utf8')));
    }
    response.writeHead(200, { 'content-type': types[extension] ?? 'application/octet-stream' });
    response.end(request.method === 'HEAD' ? undefined : body);
  } catch {
    response.writeHead(400).end();
  }
}).listen(port, '127.0.0.1', () =>
  console.log(`Reader fixture build available on loopback port ${port}`),
);
