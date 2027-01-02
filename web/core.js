/* check-paper-numbers, browser version. MIT License, H INNOV LLC (FLORN AI). Same rules as the Python package. */
const CPN = (() => {
  'use strict';
  const MATCH = 'match', NO_MATCH = 'no match', CANNOT = 'cannot check';
  const ONE = ['value', 'mean', 'sum', 'median', 'sd', 'sem', 'min', 'max', 'count'], TWO = ['percent', 'percent_change', 'ratio'];
  const MAX_CELLS = 2000000, MAX_PART = 400000000, MAX_EXPONENT = 307;
  class Cannot extends Error { constructor(code, params = {}) { super(code); this.code = code; this.params = params; } }
  class Unreadable extends Error { constructor(code) { super(code); this.code = code; } }
  const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const SP = ' \u00a0\u2009\u202f';

  function parsePublished(text, decimal = '.') {
    const raw = String(text).trim();
    let t = raw.replace(/[\u2212\u2013]/g, '-');
    if (t && '<>≤≥~≈'.includes(t[0])) throw new Cannot('INEQUALITY', { text: raw });
    if (t.endsWith('%')) t = t.slice(0, -1).replace(new RegExp(`[${SP}]+$`), '');
    let exponent = 0, m = /^(.*?)\s*(?:[eE]|[×x*·]\s*10\s*\^?)\s*([-+]?\d{1,3})$/.exec(t);
    if (m) { t = m[1]; exponent = parseInt(m[2], 10); }
    const p = esc(decimal), g = `[${SP}'\u2019${decimal === '.' ? ',' : '.'}]`;
    m = new RegExp(`^([-+]?)(\\d+|\\d{1,3}(?:${g}\\d{3})+)(?:${p}(\\d+))?$`).exec(t) || new RegExp(`^([-+]?)()${p}(\\d+)$`).exec(t);
    if (!m) throw new Cannot('NOT_A_NUMBER', { text: raw, decimal });
    const frac = m[3] || '';
    const value = Number(`${m[1]}${m[2].replace(/\D/g, '') || '0'}.${frac || '0'}e${exponent}`), decimals = frac.length - exponent;
    if (!Number.isFinite(value) || Math.abs(decimals) > MAX_EXPONENT) throw new Cannot('OUT_OF_RANGE');
    return { value, decimals };
  }

  const colNumber = s => [...s.toUpperCase()].reduce((n, ch) => n * 26 + ch.charCodeAt(0) - 64, 0);
  const colLetters = n => { let o = ''; while (n) { const r = (n - 1) % 26; o = String.fromCharCode(65 + r) + o; n = (n - 1 - r) / 26; } return o; };
  const key = (r, c) => r * 16384 + (c - 1);

  function splitRefs(text) {
    const s = String(text).trim(), out = [], re = /\s*(?:(?:'((?:[^']|'')+)'|([^\s,;'!]+))!)?([^\s,;!']+)\s*(?:[,;]|\s|$)/y;
    let pos = 0;
    while (pos < s.length) {
      re.lastIndex = pos; const m = re.exec(s);
      if (!m) throw new Cannot('BAD_CELLS', { cells: s });
      out.push([(m[1] || '').replace(/''/g, "'") || m[2] || '', m[3]]); pos = re.lastIndex;
    }
    if (!out.length) throw new Cannot('BAD_CELLS', { cells: s });
    return out;
  }

  function findSheet(book, name) {
    const w = String(name || '').trim(), names = Object.keys(book);
    if (!w) { if (names.length === 1) return book[names[0]]; throw new Cannot('SHEET_NEEDED', { sheets: names.join(', ') }); }
    const k = names.find(n => n.trim().toLowerCase() === w.toLowerCase());
    if (k === undefined) throw new Cannot('NO_SHEET', { sheet: w });
    return book[k];
  }

  function collect(book, sheet, cells) {
    const numbers = [], ignored = { text: 0, numtext: 0, blank: 0 };
    for (const [own, ref] of splitRefs(cells)) {
      const table = findSheet(book, own || sheet);
      const m = /^\$?([A-Za-z]{1,3})(?:\$?([1-9]\d{0,6}))?(?::\$?([A-Za-z]{1,3})(?:\$?([1-9]\d{0,6}))?)?$/.exec(ref);
      if (!m || (!m[3] && !m[2]) || (m[3] && !m[2] !== !m[4])) throw new Cannot('BAD_CELLS', { cells: ref });
      let a = colNumber(m[1]), b = m[3] ? colNumber(m[3]) : a; if (a > b) [a, b] = [b, a];
      let keys = [];
      if (!m[2]) {
        for (const k of table.keys()) { const c = k % 16384 + 1; if (c >= a && c <= b) keys.push(k); }
        keys.sort((x, y) => x - y);
      } else {
        let t = +m[2], u = +(m[4] || m[2]); if (t > u) [t, u] = [u, t];
        if ((u - t + 1) * (b - a + 1) > MAX_CELLS) throw new Cannot('TOO_LARGE', { cells: ref });
        for (let r = t; r <= u; r++) for (let c = a; c <= b; c++) keys.push(key(r, c));
      }
      for (const k of keys) {
        const cell = table.get(k) || ['blank', ''], where = () => colLetters(k % 16384 + 1) + Math.floor(k / 16384);
        if (cell[0] === 'number') numbers.push(cell[1]);
        else if (cell[0] === 'error') throw new Cannot('ERROR_CELL', { ref: where(), text: cell[1] });
        else if (cell[0] === 'uncached') throw new Cannot('UNCACHED', { ref: where() });
        else ignored[cell[0]]++;
      }
    }
    if (!numbers.length) throw new Cannot('NO_NUMBERS', { cells: String(cells).trim() });
    return { numbers, ignored };
  }

  function fsum(v) { let s = 0, c = 0; for (const x of v) { const t = s + x; c += Math.abs(s) >= Math.abs(x) ? (s - t) + x : (x - t) + s; s = t; } return s + c; }

  function calculate(op, x, y) {
    const n = x.length;
    switch (op) {
      case 'value': if (n !== 1) throw new Cannot('ONE_CELL', { n, cells: '' }); return x[0];
      case 'count': return n;
      case 'sum': return fsum(x);
      case 'mean': return fsum(x) / n;
      case 'min': return x.reduce((a, b) => Math.min(a, b));
      case 'max': return x.reduce((a, b) => Math.max(a, b));
      case 'median': { const s = [...x].sort((a, b) => a - b), h = n >> 1; return n % 2 ? s[h] : (s[h - 1] + s[h]) / 2; }
      case 'sd': case 'sem': {
        if (n < 2) throw new Cannot('TWO_VALUES');
        const mean = fsum(x) / n, far = x.reduce((m, v) => Math.max(m, Math.abs(v - mean)), 0);
        if (far > 0 && far < 1e-150) throw new Cannot('OUT_OF_RANGE');  // its square would vanish
        const sd = Math.sqrt(fsum(x.map(v => (v - mean) ** 2)) / (n - 1));
        return op === 'sd' ? sd : sd / Math.sqrt(n);
      }
    }
    const a = fsum(x), b = fsum(y || []);
    if (b === 0) throw new Cannot('ZERO_BASE');
    return op === 'ratio' ? a / b : op === 'percent' ? 100 * a / b : 100 * (a - b) / b;
  }

  // Scale of the floating-point error in calculate(). It depends on the cells, not on the result.
  function roundingNoise(op, x, y) {
    const n = x.length, abs = v => fsum(v.map(Math.abs)), top = () => x.reduce((m, v) => Math.max(m, Math.abs(v)), 0);
    let size = abs(x);
    if (TWO.includes(op)) { const a = fsum(x), b = fsum(y), other = abs(y); size = (size + other + Math.abs(a / b) * other) / Math.abs(b) * (op === 'ratio' ? 1 : 100); }
    else if (op === 'sd' || op === 'sem') size = top() / (op === 'sem' ? Math.sqrt(n) : 1);
    else if (op === 'mean') size /= n;
    else if (op !== 'sum') size = op === 'count' ? n : top();
    return size * Number.EPSILON;
  }
  function evaluate(op, x, y, scale) {
    const computed = calculate(op, x, y) * scale, noise = roundingNoise(op, x, y) * Math.abs(scale);
    if (!Number.isFinite(computed) || !Number.isFinite(noise)) throw new Cannot('OUT_OF_RANGE');
    return { computed, noise };
  }
  // The printed digits alone set the precision; arithmetic error only serves to recognise a result that falls halfway.
  function compare(c, p, d, noise, exact = false) {
    const unit = 10 ** -d, beyond = Math.abs(c - p) - unit / 2;
    if (16 * noise <= 0.01 * unit) return Math.abs(beyond) <= Math.max(16 * noise, 1e-9 * unit) ? 'tie' : beyond < 0 ? 'yes' : 'no';
    if (Math.abs(beyond) <= (exact ? 1 : 4) * noise) return 'unknown';
    return beyond < 0 ? 'yes' : 'no';
  }
  const agrees = (...a) => ['yes', 'tie'].includes(compare(...a));

  // A tiny value, such as a p-value, with the printed number of digits (15 at most).
  function scientific(v, d) {
    const short = v.toExponential(), digits = Math.min(Number(short.split('e')[1]) + d, 14);
    return digits >= 0 ? v.toExponential(digits) : digits === -1 && short.replace('-', '')[0] >= '5' ? `${v < 0 ? '-' : ''}1e-${d}` : '0';
  }
  function roundLike(v, d) { const s = roundRaw(v, d); return /[1-9]/.test(s) ? s : s.replace('-', ''); }
  function roundRaw(v, d) {
    if (d >= 0) return Math.abs(v) >= 1e20 ? String(v) : d <= 20 ? v.toFixed(d) : v !== 0 && Math.abs(v) < 1e-6 ? scientific(v, d) : v.toFixed(15);
    const u = 10n ** BigInt(-d), neg = v < 0, n = BigInt(Math.trunc(Math.abs(v)));
    const q = (n * 2n + u) / (2n * u) * u;
    return (neg ? '-' : '') + q.toString();
  }

  function numberField(text, column, def) {
    const t = String(text || '').trim(); if (!t) return def;
    const v = /^[-+]?(\d+(\.\d*)?|\.\d+)([eE][-+]?\d+)?$/.test(t) ? Number(t) : NaN;
    if (!Number.isFinite(v) || (column === 'decimals' && (!Number.isInteger(v) || Math.abs(v) > 15)) || (column === 'scale' && v === 0)) throw new Cannot('BAD_NUMBER_FIELD', { text: t, column });
    return v;
  }

  function check(book, claim, decimal = '.') {
    let computed, noise, answer, published, decimals, x, ignored, op, scale;
    try {
      op = (claim.operation || 'value').trim().toLowerCase().replace(/[ -]/g, '_');
      if (!ONE.includes(op) && !TWO.includes(op)) throw new Cannot('BAD_OP', { op });
      ({ value: published, decimals } = parsePublished(claim.published ?? '', decimal));
      decimals = numberField(claim.decimals, 'decimals', decimals);
      scale = numberField(claim.scale, 'scale', 1);
      ({ numbers: x, ignored } = collect(book, claim.sheet, claim.cells ?? ''));
      let y;
      if (TWO.includes(op)) {
        if (!String(claim.of || '').trim()) throw new Cannot('NEED_OF');
        const more = collect(book, claim.sheet, claim.of); y = more.numbers;
        for (const k in ignored) ignored[k] += more.ignored[k];
      }
      if (op === 'value' && x.length !== 1) throw new Cannot('ONE_CELL', { n: x.length, cells: String(claim.cells).trim() });
      ({ computed, noise } = evaluate(op, x, y, scale));
      answer = compare(computed, published, decimals, noise, ['value', 'min', 'max', 'count'].includes(op) && scale === 1);
      if (answer === 'unknown') throw new Cannot('TOO_PRECISE');
    } catch (e) {
      if (!(e instanceof Cannot)) throw e;
      return { claim, status: CANNOT, computed: null, rounded: '', n: 0, notes: [[e.code, e.params]] };
    }
    const notes = [], unit = 10 ** -decimals, gap = Math.abs(computed - published), ok = answer !== 'no';
    if (ok) {
      if (answer === 'tie') notes.push(['TIE', {}]);
    } else {
      const steps = computed / unit, cut = Math.trunc(steps + (steps < 0 || Object.is(steps, -0) ? -1e-9 : 1e-9)) * unit;
      if (Math.abs(cut - published) <= 0.01 * unit) notes.push(['TRUNCATED', {}]);
      else if (gap <= unit + Math.min(16 * noise, 0.01 * unit) + 1e-9 * unit) notes.push(['LAST_DIGIT', {}]);
      if (computed !== 0 && published !== 0) {
        if (agrees(computed * 100, published, decimals, noise * 100)) notes.push(['TIMES_100', {}]);
        if (agrees(computed / 100, published, decimals, noise / 100)) notes.push(['DIV_100', {}]);
        if (agrees(-computed, published, decimals, noise)) notes.push(['SIGN', {}]);
      }
      if (ONE.includes(op) && x.length > 1) for (const o of ['mean', 'median', 'sd', 'sem', 'sum']) {
        if (o === op) continue;
        let other; try { other = evaluate(o, x, null, scale); } catch (e) { if (e instanceof Cannot) continue; throw e; }
        if (agrees(other.computed, published, decimals, other.noise)) notes.push(['OTHER_OP', { op: o }]);
      }
    }
    for (const [k, c] of [['text', 'TEXT_IGNORED'], ['numtext', 'NUMTEXT'], ['blank', 'BLANKS']]) if (ignored[k]) notes.push([c, { n: ignored[k] }]);
    return { claim, status: ok ? MATCH : NO_MATCH, computed, rounded: roundLike(computed, decimals), n: x.length, notes };
  }

  function extractNumbers(passage, decimal = '.') {
    const text = String(passage).replace(/\s+/g, ' ').trim();
    const group = decimal === '.' ? '[, ]' : '[. ]', point = esc(decimal);
    // A bound may touch its label (p<...). Require a caret or sign after ×10 to avoid reading ×100 as ×10^0.
    const start = String.raw`(?:(?:[<>]=?|[≤≥~≈]) ?|(?<![\p{L}\p{N}_.,/]))`;
    const whole = String.raw`(?:\d{1,3}(?:${group}\d{3})+(?!\d)|\d+)`;
    const mantissa = String.raw`[-+−–]?(?:${whole}(?:${point}\d+)?|${point}\d+)`;
    const exponent = String.raw`(?: ?(?:[eE]|[×x*·] ?10(?: ?\^|(?= ?[-+−–]))) ?[-+−–]?\d+)?`;
    const re = new RegExp(String.raw`${start}${mantissa}${exponent}(?: ?%)?(?![\p{L}\p{N}_/]|[.,]\d)`, 'gu');
    const out = [];
    for (const m of text.matchAll(re)) {
      let b = text.slice(Math.max(0, m.index - 40), m.index);
      if (b.length === 40 && b.includes(' ')) b = b.slice(b.indexOf(' ') + 1);
      out.push([m[0].trim(), b.trim()]);
    }
    return out;
  }

  /* ---------- files ---------- */
  function textCell(t) {
    if (!t.trim()) return ['blank', ''];
    try { parsePublished(t); return ['numtext', t]; } catch (e) { if (e instanceof Cannot) return ['text', t]; throw e; }
  }

  async function unzip(buf) {
    const dv = new DataView(buf), n = buf.byteLength; let e = -1;
    for (let i = n - 22; i >= Math.max(0, n - 65557); i--) if (dv.getUint32(i, true) === 0x06054b50) { e = i; break; }
    if (e < 0) throw new Unreadable('BAD_XLSX');
    const files = new Map(), count = dv.getUint16(e + 10, true); let p = dv.getUint32(e + 16, true);
    if (count === 0xffff || p === 0xffffffff) throw new Unreadable('BAD_XLSX');
    for (let i = 0; i < count; i++) {
      if (dv.getUint32(p, true) !== 0x02014b50) throw new Unreadable('BAD_XLSX');
      const nl = dv.getUint16(p + 28, true), xl = dv.getUint16(p + 30, true), cl = dv.getUint16(p + 32, true);
      const name = new TextDecoder().decode(new Uint8Array(buf, p + 46, nl));
      files.set(name.toLowerCase(), { flags: dv.getUint16(p + 8, true), method: dv.getUint16(p + 10, true), csize: dv.getUint32(p + 20, true), size: dv.getUint32(p + 24, true), off: dv.getUint32(p + 42, true) });
      p += 46 + nl + xl + cl;
    }
    return {
      has: name => files.has(name.toLowerCase()),
      async read(name) {
        const f = files.get(name.toLowerCase());
        if (!f || f.flags & 1 || f.size > MAX_PART) throw new Unreadable(f && f.size > MAX_PART ? 'TOO_BIG' : 'BAD_XLSX');
        const start = f.off + 30 + dv.getUint16(f.off + 26, true) + dv.getUint16(f.off + 28, true), raw = new Uint8Array(buf, start, f.csize);
        let bytes = raw;
        if (f.method === 8) bytes = await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer();
        else if (f.method !== 0) throw new Unreadable('BAD_XLSX');
        const u = new Uint8Array(bytes), enc = u[0] === 0xff && u[1] === 0xfe ? 'utf-16le' : u[0] === 0xfe && u[1] === 0xff ? 'utf-16be' : 'utf-8';
        const s = new TextDecoder(enc).decode(u);
        if (s.slice(0, 2000).includes('<!DOCTYPE')) throw new Unreadable('BAD_XLSX');
        return s;
      }
    };
  }

  const ENT = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'" };
  const decodeXml = s => s.includes('&') ? s.replace(/&(?:#x([0-9a-fA-F]+)|#(\d+)|(\w+));/g, (a, h, d, n) => h ? String.fromCodePoint(parseInt(h, 16)) : d ? String.fromCodePoint(+d) : ENT[n] ?? a) : s;
  /* Minimal XML walker: calls open(name, attrs), close(name) and text(string). */
  function walk(xml, on) {
    const re = /<!--[\s\S]*?-->|<\?[\s\S]*?\?>|<!\[CDATA\[([\s\S]*?)\]\]>|<(\/?)([^\s\/>]+)((?:\s+[^\s=\/>]+\s*=\s*(?:"[^"]*"|'[^']*'))*)\s*(\/?)>|([^<]+)/g;
    let m;
    while ((m = re.exec(xml))) {
      if (m[6] !== undefined) on.text(decodeXml(m[6].replace(/\r\n?/g, '\n')));
      else if (m[1] !== undefined) on.text(m[1]);
      else if (m[3]) {
        const name = m[3].slice(m[3].indexOf(':') + 1);
        if (m[2]) on.close(name); else { on.open(name, m[4]); if (m[5]) on.close(name); }
      }
    }
  }
  const attr = (s, name) => { const m = new RegExp(`(?:^|\\s)${name}\\s*=\\s*(?:"([^"]*)"|'([^']*)')`).exec(s || ''); return m ? decodeXml(m[1] ?? m[2]) : null; };

  async function readXlsx(buf) {
    try {
      const zip = await unzip(buf), strings = [], book = {}, rel = {}, sheets = [];
      if (zip.has('xl/sharedStrings.xml')) {
        let cur = '', inT = false, ph = 0;
        walk(await zip.read('xl/sharedStrings.xml'), {
          open(n) { if (n === 'si') cur = ''; else if (n === 't') inT = true; else if (n === 'rPh') ph++; },
          close(n) { if (n === 'si') strings.push(cur); else if (n === 't') inT = false; else if (n === 'rPh') ph--; },
          text(t) { if (inT && !ph) cur += t; }
        });
      }
      walk(await zip.read('xl/_rels/workbook.xml.rels'), { open(n, a) { if (n === 'Relationship') rel[attr(a, 'Id')] = attr(a, 'Target'); }, close() {}, text() {} });
      walk(await zip.read('xl/workbook.xml'), { open(n, a) { if (n === 'sheet') sheets.push([attr(a, 'name'), rel[attr(a, '[\\w]+:id')] || '']); }, close() {}, text() {} });
      for (const [name, target] of sheets) {
        const path = target.startsWith('/') ? target.slice(1) : 'xl/' + target.replace(/^\.\//, '');
        if (!zip.has(path) || !path.toLowerCase().includes('worksheet')) continue;
        book[name] = sheetTable(await zip.read(path), strings);
      }
      if (!Object.keys(book).length) throw new Unreadable('NO_SHEETS');
      return book;
    } catch (e) { if (e instanceof Unreadable) throw e; throw new Unreadable('BAD_XLSX'); }
  }

  function sheetTable(xml, strings) {
    const table = new Map(); let row = 0, col = 0, r = 0, c = 0, type = null, v = null, f = false, inl = null, where = '', ph = 0, inCell = false;
    walk(xml, {
      open(n, a) {
        if (n === 'row') { row = +(attr(a, 'r') || row + 1); col = 0; }
        else if (n === 'c') {
          const m = /^([A-Z]+)(\d+)$/.exec(attr(a, 'r') || '');
          [r, c] = m ? [+m[2], colNumber(m[1])] : [row, col + 1]; col = c; type = attr(a, 't') || 'n'; v = null; f = false; inl = null; inCell = true;
        } else if (!inCell) return;
        else if (n === 'v') { v = ''; where = 'v'; } else if (n === 'f') { f = true; where = 'f'; } else if (n === 'is') inl = '';
        else if (n === 't' && inl !== null) where = 'is'; else if (n === 'rPh') ph++;
      },
      close(n) {
        if (n === 'v' || n === 'f' || n === 't') where = ''; else if (n === 'rPh' && inCell) ph--;
        else if (n === 'c') {
          inCell = false; let cell;
          if (type === 'inlineStr') cell = textCell(inl || '');
          else if (v === null || v === '') cell = f && type !== 'str' ? ['uncached', ''] : ['blank', ''];
          else if (type === 's') { if (strings[+v] === undefined) throw new Unreadable('BAD_XLSX'); cell = textCell(strings[+v]); }
          else if (type === 'e') cell = ['error', v];
          else if (type === 'n') { const x = Number(v); if (!Number.isFinite(x)) throw new Unreadable('BAD_XLSX'); cell = ['number', x]; }
          else cell = type === 'str' ? textCell(v) : ['text', v];
          if (cell[0] !== 'blank') table.set(key(r, c), cell);
        }
      },
      text(t) { if (where === 'v') v += t; else if (where === 'is' && !ph) inl += t; }
    });
    return table;
  }

  function delimiterOf(text) {
    const n = { ',': 0, ';': 0, '\t': 0 }; let q = false;
    for (const ch of text) {
      if (ch === '"') q = !q;
      else if (ch === '\n' && !q) { if (n[','] || n[';'] || n['\t']) break; }
      else if (!q && ch in n) n[ch]++;
    }
    return Object.keys(n).reduce((a, b) => n[b] > n[a] ? b : a);
  }

  function parseCsv(text, d = delimiterOf(text)) {
    const rows = []; let row = [], cur = '', q = false, start = true;
    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      if (q) { if (ch === '"') { if (text[i + 1] === '"') { cur += '"'; i++; } else q = false; } else cur += ch; }
      else if (ch === '"' && start) { q = true; start = false; }
      else if (ch === d) { row.push(cur); cur = ''; start = true; }
      else if (ch === '\n') { row.push(cur); rows.push(row); row = []; cur = ''; start = true; }
      else { cur += ch; start = false; }
    }
    if (cur || row.length) { row.push(cur); rows.push(row); }
    return rows;
  }

  function decode(buf) {
    try { return new TextDecoder('utf-8', { fatal: true }).decode(buf); } catch { return new TextDecoder('windows-1252').decode(buf); }
  }

  function readCsv(buf, decimal = '.') {
    const table = new Map();
    parseCsv(decode(buf).replace(/\r\n?/g, '\n')).forEach((cells, i) => cells.forEach((raw, j) => {
      const t = raw.trim(); if (!t) return;
      const plain = decimal === ',' && !t.includes('.') ? t.replaceAll(',', '.') : t;
      const num = /^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?$/.test(plain) && Number.isFinite(Number(plain));
      table.set(key(i + 1, j + 1), num ? ['number', Number(plain)] : textCell(t));
    }));
    return { CSV: table };
  }

  async function load(buf, decimal = '.') {
    const h = new Uint8Array(buf, 0, Math.min(4, buf.byteLength));
    if (h[0] === 0x50 && h[1] === 0x4b && h[2] === 3 && h[3] === 4) return readXlsx(buf);
    if (h[0] === 0xd0 && h[1] === 0xcf) throw new Unreadable('OLD_XLS');
    return readCsv(buf, decimal);
  }

  return { MATCH, NO_MATCH, CANNOT, ONE, TWO, Unreadable, parsePublished, check, extractNumbers, load, readCsv, parseCsv, colLetters, colNumber, key };
})();
if (typeof module !== 'undefined') module.exports = CPN;
