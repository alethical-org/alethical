/** Install an ordinary account for isolated browser fixtures that stub the API. */
export async function installBrowserAccount(page, origin) {
  const id = '00000000-0000-0000-0000-000000000001';
  const exp = Math.floor(Date.now() / 1000) + 3600;
  const payload = Buffer.from(JSON.stringify({ exp, sub: id, role: 'authenticated' })).toString(
    'base64url',
  );
  const session = {
    access_token: 'eyJhbGciOiJIUzI1NiJ9.' + payload + '.dGVzdA',
    refresh_token: 'local-browser-fixture',
    token_type: 'bearer',
    expires_at: exp,
    expires_in: 3600,
    user: {
      id,
      email: 'reader@example.test',
      aud: 'authenticated',
      role: 'authenticated',
      app_metadata: {},
      user_metadata: {},
    },
  };
  await page.addInitScript(
    ({ origin, session }) => {
      if (window === window.top && location.origin === origin)
        localStorage.setItem('alethical-finance-auth', JSON.stringify(session));
    },
    { origin, session },
  );
  return session.access_token;
}
