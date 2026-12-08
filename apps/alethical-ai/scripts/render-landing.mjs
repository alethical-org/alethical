import { readFile, writeFile } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { createElement } from 'react';
import { renderToString } from 'react-dom/server';
import { createServer, loadEnv } from 'vite';

// Only the public root gets rendered at build time. Every private deep link
// starts with the regular empty shell and goes through the usual access check.
export async function landingDocument(shell, env) {
  const server = await createServer({
    mode: 'production',
    appType: 'custom',
    server: { middlewareMode: true, hmr: false, watch: null },
  });
  try {
    const { readConfig } = await server.ssrLoadModule('/src/config.ts');
    const config = readConfig(env);
    if (!config) return shell;
    const { LandingContent } = await server.ssrLoadModule('/src/landing/Landing.tsx');
    const landing = renderToString(
      createElement(LandingContent, { apiBaseUrl: config.apiBaseUrl }),
    );
    const root = '<div id="root"></div>';
    if (!shell.includes(root))
      throw new Error('Alethical.AI build is missing the application root');
    return shell.replace(root, () => `<div id="root">${landing}</div>`);
  } finally {
    await server.close();
  }
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const shell = await readFile('dist/index.html', 'utf8');
  await writeFile('dist/app-shell.html', shell);
  await writeFile(
    'dist/index.html',
    await landingDocument(shell, loadEnv('production', process.cwd(), 'VITE_')),
  );
}
