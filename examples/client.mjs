// Node.js example. Never place an integration key in a public frontend.
const response = await fetch(`${process.env.BM_BASE_URL.replace(/\/$/, '')}/api/v1/products/search`, {
  method: 'POST',
  headers: {'Content-Type': 'application/json', Authorization: `Bearer ${process.env.BM_API_KEY}`},
  body: JSON.stringify({name: 'Champú de ejemplo', profile: 'belleza', brand: 'Marca de ejemplo', attributes: {volume: '1000 ml'}}),
  signal: AbortSignal.timeout(60000),
});
if (!response.ok) throw new Error(`API request failed (${response.status})`);
console.log(await response.json());
