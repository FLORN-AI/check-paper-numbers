// Run with node tests/passages.js, using the same fixtures as the Python tests.
const assert = require('node:assert/strict');
const CPN = require('../web/core.js');
for (const [decimal, text, expected] of require('./passages.json')) {
  const values = CPN.extractNumbers(text, decimal).map(([n]) => n);
  assert.deepEqual(values, expected, text);
  for (const n of values.filter(n => /^[<>≤≥~≈]/.test(n))) {
    assert.throws(() => CPN.parsePublished(n, decimal), { code: 'INEQUALITY' });
  }
}
