const base = process.env.APP_URL || 'https://careerpilot-sage-ten.vercel.app';
const api = process.env.API_URL || 'https://careerpilot-api-rosy.vercel.app';

async function check(name, url, opts={}) {
  const r = await fetch(url, { redirect: 'follow', ...opts });
  const ok = opts.expect ? opts.expect(r) : r.status < 500;
  console.log(`${ok ? 'OK' : 'FAIL'} ${name} ${r.status} ${url}`);
  if (!ok) process.exitCode = 1;
}

await check('frontend home', `${base}/`);
await check('frontend login', `${base}/login`);
await check('frontend dashboard redirect/page', `${base}/dashboard`);
await check('api health', `${api}/api/health`, { expect: r => r.status === 200 });
await check('api roles unauthorized', `${api}/api/gap/roles`, { expect: r => r.status === 401 || r.status === 403 });
await check('api bad login handled', `${api}/api/auth/login`, {
  method: 'POST', headers: { 'content-type': 'application/json' },
  body: JSON.stringify({ email: 'nouser@example.com', password: 'badpassword123' }),
  expect: r => r.status === 401 || r.status === 429
});
