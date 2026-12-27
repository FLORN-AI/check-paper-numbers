(() => {
  'use strict';
  const T = JSON.parse(document.getElementById('strings').textContent), $ = id => document.getElementById(id);
  const ROWS = 300, COLS = 40, LIMIT = 100 * 1024 * 1024;
  let book = null, raw = null, sheet = '', claims = [], active = 0, field = 'cells', anchor = null, dragging = false, touch = false, serial = 0;
  const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
  const fill = (s, p) => s.replace(/\{(\w+)\}/g, (a, k) => k === 'name' ? T.ops[p.op] || p.op : p[k] ?? a);
  const decimal = () => $('decimal').value;
  const claimOf = c => ({ ...c, sheet: c.sheet || sheet });

  function status(c) {
    if (!c.published.trim()) return null;
    if (!c.cells.trim()) { const r = CPN.check(book, claimOf(c), decimal()); return ['INEQUALITY', 'NOT_A_NUMBER', 'OUT_OF_RANGE'].includes(r.notes[0][0]) ? r : null; }
    return CPN.check(book, claimOf(c), decimal());
  }
  function paint(i) {
    const c = claims[i], box = c.out, r = book && status(c);
    box.className = 'out'; box.textContent = '';
    if (!r) { box.append(T.fill); }
    else {
      const kind = { [CPN.MATCH]: 'ok', [CPN.NO_MATCH]: 'bad', [CPN.CANNOT]: 'wait' }[r.status];
      box.classList.add(kind); box.append(el('b', { textContent: T.status[kind] }));
      if (r.computed !== null) box.append(fill(T.recomputed, { value: show(r.rounded), full: show(String(+r.computed.toPrecision(15))), n: r.n }), Object.keys(book).length > 1 ? ` · ${claimOf(c).sheet}` : '');
      for (const [code, p] of r.notes) box.append(el('small', { textContent: fill(T.notes[code], p) }));
    }
    summary();
  }
  const show = s => { if (/e/.test(s)) return s.replace('.', T.point); const [a, b] = s.split('.'); const g = a.replace(/\B(?=(\d{3})+$)/g, T.group); return b ? g + T.point + b : g; };
  function summary() {
    const n = { ok: 0, bad: 0, wait: 0 };
    for (const c of claims) for (const k in n) if (c.out.classList.contains(k)) n[k]++;
    $('total').textContent = fill(T.total, n); $('save').disabled = !(n.ok + n.bad + n.wait);
  }
  function focusRow(i, f = 'cells') { if (active !== i || field !== f) anchor = null; active = i; field = f; claims.forEach((c, j) => c.node.classList.toggle('on', j === i)); mark(); }

  function addClaim(c = {}) {
    c = { published: '', cells: '', operation: 'value', of: '', label: '', sheet: '', scale: '', ...c };
    const id = 'n' + ++serial, at = () => claims.indexOf(c);
    const input = (name, text, cls = '') => {
      const i = el('input', { value: c[name], autocomplete: 'off', spellcheck: false, id: id + name });
      i.addEventListener('input', () => { c[name] = i.value; if (name === 'cells' || name === 'of') { useSheet(c, name); mark(); } if (name === 'label') context(); paint(at()); });
      i.addEventListener('focus', () => focusRow(at(), name === 'of' ? 'of' : 'cells'));
      c['in_' + name] = i; return el('label', { className: cls, htmlFor: i.id }, text, i);
    };
    const op = el('select', { id: id + 'op' }, ...Object.entries(T.ops).map(([v, t]) => el('option', { value: v, textContent: t })));
    op.value = c.operation;
    const of = input('of', T.of, 'cells'), sync = () => { of.hidden = !CPN.TWO.includes(c.operation); c.in_cells.parentNode.firstChild.textContent = of.hidden ? T.cells : T.cells2; };
    const scale = el('select', { id: id + 'sc' }, ...[['', '1'], ['100', '100'], ['0.01', T.point === ',' ? '0,01' : '0.01']].map(([v, t]) => el('option', { value: v, textContent: '× ' + t })));
    scale.value = c.scale; scale.addEventListener('change', () => { c.scale = scale.value; paint(at()); });
    op.addEventListener('change', () => { c.operation = op.value; sync(); if (field === 'of') field = 'cells'; paint(at()); mark(); });
    op.addEventListener('focus', () => focusRow(at()));
    const del = el('button', { type: 'button', textContent: T.remove });
    del.addEventListener('click', () => { const i = at(); claims.splice(i, 1); c.node.remove(); if (!claims.length) addClaim(); focusRow(Math.min(i, claims.length - 1)); summary(); claims[active].in_published.focus(); });
    const from = el('p', { className: 'hint wide' }), context = () => { from.hidden = !c.label; from.textContent = c.label; }; context();
    c.out = el('div', { className: 'out' }); c.out.setAttribute('role', 'status');
    c.node = el('div', { className: 'num' }, from, input('published', T.published), el('label', { htmlFor: op.id }, T.operation, op), input('cells', T.cells, 'cells'), del, of,
      el('details', { className: 'wide' }, el('summary', { textContent: T.more }), el('div', { className: 'bar' }, input('label', T.label), el('label', { htmlFor: scale.id }, T.scale, scale))), c.out);
    claims.push(c); $('list').append(c.node); sync(); paint(claims.length - 1); return c;
  }

  /* ---------- grid ---------- */
  function grid() {
    const table = book[sheet], g = $('grid'); g.textContent = '';
    let maxR = 1, maxC = 1; for (const k of table.keys()) { const r = Math.floor(k / 16384), c = k % 16384 + 1; if (r > maxR) maxR = r; if (c > maxC) maxC = c; }
    const R = Math.min(maxR, ROWS), C = Math.min(maxC, COLS), head = el('tr', {}, el('th'));
    for (let c = 1; c <= C; c++) head.append(el('th', { textContent: CPN.colLetters(c), scope: 'col' }));
    const body = el('tbody');
    for (let r = 1; r <= R; r++) {
      const tr = el('tr', {}, el('th', { textContent: r, scope: 'row' }));
      for (let c = 1; c <= C; c++) {
        const v = table.get(CPN.key(r, c)), td = el('td', { textContent: v ? v[0] === 'number' ? String(+v[1].toPrecision(15)).replace('.', T.point) : v[0] === 'uncached' ? '?' : v[1] : '', className: v && v[0] === 'number' ? 'n' : '' });
        td.dataset.r = r; td.dataset.c = c; tr.append(td);
      }
      body.append(tr);
    }
    g.append(el('thead', {}, head), body);
    $('cut').hidden = R === maxR && C === maxC; $('cut').textContent = fill(T.cut, { rows: R, cols: C, maxR, last: CPN.colLetters(maxC) }); mark();
  }
  function mark() {
    const c = claims[active], text = c && (!c.sheet || c.sheet === sheet) ? c[field] : '', boxes = [];
    for (const part of (text || '').split(/[\s,;]+/)) {
      const m = /^\$?([A-Za-z]{1,3})\$?(\d*)(?::\$?([A-Za-z]{1,3})\$?(\d*))?$/.exec(part); if (!m) continue;
      const a = CPN.colNumber(m[1]), b = m[3] ? CPN.colNumber(m[3]) : a, t = +m[2] || 1, u = m[4] ? +m[4] : m[2] ? +m[2] : Infinity;
      if (m[2] || m[3]) boxes.push([Math.min(t, u), Math.max(t, u), Math.min(a, b), Math.max(a, b)]);
    }
    for (const td of $('grid').querySelectorAll('td')) { const r = +td.dataset.r, k = +td.dataset.c; td.classList.toggle('s', boxes.some(b => r >= b[0] && r <= b[1] && k >= b[2] && k <= b[3])); }
  }
  /* Two ranges can sit on two sheets: the second one then carries its own sheet name. */
  function useSheet(c, name) {
    const other = c[name === 'of' ? 'cells' : 'of'].trim();
    if (CPN.TWO.includes(c.operation) && other && c.sheet && c.sheet !== sheet) return `'${sheet.replace(/'/g, "''")}'!`;
    c.sheet = sheet; return '';
  }
  function choose(end) {
    const [r, c] = anchor, [x, y] = end, a = CPN.colLetters(Math.min(c, y)) + Math.min(r, x), b = CPN.colLetters(Math.max(c, y)) + Math.max(r, x), q = claims[active];
    q[field] = q['in_' + field].value = useSheet(q, field) + (a === b ? a : a + ':' + b); paint(active); mark();
  }
  const at = e => { const t = e.target.closest && e.target.closest('td'); return t && [+t.dataset.r, +t.dataset.c]; };
  $('grid').addEventListener('pointerdown', e => {
    touch = e.pointerType === 'touch';
    const p = at(e); if (!p || e.button || touch) return;
    if (!(anchor && e.shiftKey)) { anchor = p; dragging = true; }
    choose(p);
  });
  /* With a finger: first cell, then last cell. Scrolling the table does not select anything. */
  $('grid').addEventListener('click', e => {
    const p = touch && at(e); if (!p) return;
    if (anchor && !anchor.done) anchor.done = true; else anchor = p;
    choose(p);
  });
  $('grid').addEventListener('pointerover', e => { const p = dragging && at(e); if (p) choose(p); });
  addEventListener('pointerup', () => { dragging = false; });

  /* ---------- files ---------- */
  function open(name, isCsv) {
    const s = $('sheet'), names = Object.keys(book); s.textContent = '';
    for (const n of names) s.append(el('option', { value: n, textContent: n }));
    sheet = names[0]; $('sheetbox').hidden = names.length < 2; $('csvbox').hidden = !isCsv; $('name').textContent = name; grid();
  }
  async function take(file) {
    $('error').textContent = '';
    try {
      if (file.size > LIMIT) throw new CPN.Unreadable('TOO_BIG');
      const buf = await file.arrayBuffer(), next = await CPN.load(buf, $('csv').value);
      book = next; const csv = Object.keys(next).length === 1 && 'CSV' in next; raw = csv ? buf : null;
      claims.forEach(c => c.node.remove()); claims = []; open(file.name, csv); addClaim(); focusRow(0);
    } catch (e) { $('error').textContent = T.files[e.code] || T.files.BAD_XLSX; }
  }
  function example() {
    $('error').textContent = ''; raw = null; claims.forEach(c => c.node.remove()); claims = [];
    book = { 'Figure 3': new Map(T.example.cells.map(([r, c, v]) => [CPN.key(r, c), [typeof v === 'number' ? 'number' : 'text', v]])) };
    open(T.example.name, false); $('decimal').value = T.point;
    T.example.claims.forEach(c => addClaim({ ...c, operation: 'mean', sheet: 'Figure 3' })); focusRow(0);
  }
  $('file').addEventListener('change', e => { if (e.target.files[0]) take(e.target.files[0]); e.target.value = ''; });
  $('drop').addEventListener('dragover', e => e.preventDefault());
  $('drop').addEventListener('drop', e => { e.preventDefault(); if (e.dataTransfer.files[0]) take(e.dataTransfer.files[0]); });
  $('example').addEventListener('click', example);
  $('sheet').addEventListener('change', e => { sheet = e.target.value; anchor = null; grid(); });
  $('csv').addEventListener('change', () => { if (raw) { book = CPN.readCsv(raw, $('csv').value); grid(); claims.forEach((c, i) => paint(i)); } });
  $('decimal').addEventListener('change', () => claims.forEach((c, i) => paint(i)));
  $('add').addEventListener('click', () => { const c = addClaim(); focusRow(claims.length - 1); c.in_published.focus(); });
  $('read').addEventListener('click', () => {
    const found = CPN.extractNumbers($('passage').value, decimal()); $('found').textContent = fill(T.found, { n: found.length });
    if (!found.length) return;
    for (const c of claims.filter(c => !c.published.trim() && !c.cells.trim())) { c.node.remove(); claims.splice(claims.indexOf(c), 1); }
    const first = claims.length; for (const [n, label] of found.slice(0, 200)) addClaim({ published: n, label }); focusRow(first);
  });
  $('save').addEventListener('click', () => {
    const sep = T.point === ',' ? ';' : ',', q = v => `"${String(v ?? '').replace(/^(?=[=@])/, "'").replace(/"/g, '""')}"`, lines = [T.columns.map(q).join(sep)], num = v => String(v ?? '').replace('.', T.point);
    for (const c of claims) { const r = status(c); if (r) lines.push([c.label, c.published, claimOf(c).sheet, c.cells, T.ops[c.operation], CPN.TWO.includes(c.operation) ? c.of : '', T.status[{ [CPN.MATCH]: 'ok', [CPN.NO_MATCH]: 'bad', [CPN.CANNOT]: 'wait' }[r.status]], num(r.rounded), num(r.computed === null ? '' : +r.computed.toPrecision(15)), r.n, r.notes.map(([k, p]) => fill(T.notes[k], p)).join(' / ')].map(q).join(sep)); }
    const url = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv' })), a = el('a', { href: url, download: T.filename, target: '_self' }); a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  if (typeof DecompressionStream === 'undefined') $('error').textContent = T.files.OLD_BROWSER;
  example(); $('app').hidden = false;
})();
