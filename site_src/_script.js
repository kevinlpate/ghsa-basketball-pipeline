window.G = (function () {
  const FOCUS = ['Cartersville', 'Cass', 'Adairsville', 'Woodland, Cartersville'];
  const S = { gender: 'M', team: 'Cartersville', muA: 'Cartersville', muB: 'Cass', classDefault: '5A' };
  const num = (v) => (v == null || v === '' || isNaN(+v)) ? null : +v;
  const odds = (v) => { v = num(v); if (v == null) return '—'; if (v >= 0.995) return '>99%'; if (v > 0 && v < 0.005) return '<1%'; return Math.round(v * 100) + '%'; };
  function fmt(v, f) {
    if (v == null || v === '') return '—';
    switch (f) {
      case 'pct1': return (+v * 100).toFixed(1) + '%';
      case 'odds': return odds(v);
      case 'signed1': { const n = +v; return isNaN(n) ? '—' : (n > 0 ? '+' : '') + n.toFixed(1); }
      case 'signed2': { const n = +v; return isNaN(n) ? '—' : (n > 0 ? '+' : '') + n.toFixed(2); }
      case 'rank': return isNaN(+v) ? '—' : '#' + (+v);
      case 'int': return d3.format(',')(+v);
      case 'dec1': return (+v).toFixed(1);
      case 'dec3': return (+v).toFixed(3);
      case 'psr': return (+v).toFixed(4);
      default: return String(v);
    }
  }
  // every dataset carries a gender column; the Boys/Girls switch filters all of them
  const memo = {};
  function d(name) {
    const x = dash.data(name);
    if (!x || x.status !== 'ok') return x || { status: 'loading', data: [] };
    const k = name + '|' + S.gender;
    if (!memo[k] || memo[k].src !== x.data) {
      const has = x.data.columns ? x.data.columns.includes('gender') : (x.data[0] && 'gender' in x.data[0]);
      memo[k] = { src: x.data, out: { status: 'ok', data: has ? x.data.filter((r) => r.gender === S.gender) : x.data } };
    }
    return memo[k].out;
  }
  function tip(box) {
    let t = box.querySelector(':scope > .g-tip');
    if (!t) { t = document.createElement('div'); t.className = 'g-tip'; t.hidden = true; box.appendChild(t); }
    return {
      el: t,
      show(ev, title, lines) {
        const b = document.createElement('b'); b.textContent = title;
        t.replaceChildren(b, ...lines.map((l) => { const s = document.createElement('div'); s.textContent = l; return s; }));
        t.hidden = false;
        const r = box.getBoundingClientRect();
        const x = ev.clientX - r.left, y = ev.clientY - r.top;
        t.style.left = Math.max(0, Math.min(r.width - t.offsetWidth, x + 12)) + 'px';
        t.style.top = Math.max(0, y - t.offsetHeight - 10) + 'px';
      },
      hide() { t.hidden = true; }
    };
  }
  function state(el, x) {
    if (x.status !== 'loading') el.classList.remove('dash-skeleton');
    if (x.status === 'ok') return true;
    if (x.status === 'error') { const s = document.createElement('span'); s.className = 'g-fail'; s.textContent = 'Failed to load'; el.replaceChildren(s); }
    else el.textContent = '—';
    return false;
  }
  const span = (t, cls) => { const s = document.createElement('span'); s.textContent = t; if (cls) s.className = cls; return s; };
  const bold = (t) => { const b = document.createElement('b'); b.textContent = t; return b; };
  const chipText = { Fire: '🔥 Fire', Ice: '🧊 Ice' };
  function chip(t) { const c = span(chipText[t] || t, 'g-chip'); c.dataset.t = t; return c; }
  function Phi(x) {
    const t = 1 / (1 + 0.2316419 * Math.abs(x)), dd = 0.3989423 * Math.exp(-x * x / 2);
    const p = dd * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
    return x > 0 ? 1 - p : p;
  }
  const short = (n) => (n || '').split(',')[0];
  const ord = (n) => { n = +n; const s = ['th', 'st', 'nd', 'rd'], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); };
  const glab = () => (S.gender === 'M' ? 'boys' : 'girls');
  const ALL = ['asof', 'teampick', 'pname', 'psub', 'pchip', 'pblurb', 'pv', 'pnext', 'podds', 'pchart', 'psched', 'wkrows', 'wkcount',
    'closest', 'rsrows', 'rkrows', 'scatter', 'mupick', 'muout', 'kpis', 'weekly', 'calib', 'livewp', 'wl'];
  const PROFILE = ['teampick', 'pname', 'psub', 'pchip', 'pblurb', 'pv', 'pnext', 'podds', 'pchart', 'psched'];
  function teamRow(t) { const x = d('teams'); return x.status === 'ok' ? x.data.find((r) => r.team === t) : null; }
  function setTeam(t) {
    S.team = t;
    document.querySelectorAll('#our-teams .g-pick').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.team === t)));
    PROFILE.forEach((n) => dash.draw(n));
  }
  function setGender(g) {
    if (g === S.gender) return;
    S.gender = g;
    document.querySelectorAll('.g-gender .g-pick').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.gender === g)));
    if (!teamRow(S.team)) S.team = teamRow('Cartersville') ? 'Cartersville' : ((d('teams').data || [])[0] || {}).team;
    if (!teamRow(S.muA)) S.muA = S.team;
    if (!teamRow(S.muB)) S.muB = ((d('teams').data || []).find((r) => r.team !== S.muA) || {}).team;
    document.querySelectorAll('#our-teams .g-pick').forEach((b) => { b.disabled = !teamRow(b.dataset.team); b.setAttribute('aria-pressed', String(b.dataset.team === S.team)); });
    try { history.replaceState(null, '', '#' + ((document.querySelector('.g-tab[aria-selected="true"]') || {}).dataset || {}).tab + (g === 'F' ? '-girls' : '')); } catch (e) {}
    ALL.forEach((n) => dash.draw(n));
  }
  function openTab(id) {
    let found = false;
    document.querySelectorAll('.g-tab').forEach((b) => { const on = b.dataset.tab === id; if (on) found = true; b.setAttribute('aria-selected', String(on)); b.tabIndex = on ? 0 : -1; });
    if (!found) return;
    document.querySelectorAll('.g-page').forEach((p) => { p.hidden = p.id !== id; });
    dash.setLink(id + (S.gender === 'F' ? '-girls' : ''));
  }
  function showTeam(t) { openTab('teams'); setTeam(t); }
  function link(td, t) { td.className = 'g-link'; td.tabIndex = 0; td.addEventListener('click', () => showTeam(t)); td.addEventListener('keydown', (e) => { if (e.key === 'Enter') showTeam(t); }); return td; }
  return { FOCUS, S, num, odds, fmt, d, tip, state, span, bold, chip, Phi, short, ord, glab, setTeam, setGender, openTab, showTeam, teamRow, link, ALL };
})();

/* ---------- listeners ---------- */
(function () {
  document.querySelectorAll('.g-tab').forEach((b) => {
    b.addEventListener('click', () => G.openTab(b.dataset.tab));
    b.addEventListener('keydown', (e) => {
      if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
      const tabs = [...document.querySelectorAll('.g-tab')]; const i = tabs.indexOf(b);
      const n = tabs[(i + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length]; n.focus(); G.openTab(n.dataset.tab);
    });
  });
  const h = (location.hash || '').slice(1);               // #live, #live-girls (plain names only)
  if (/-girls$/.test(h)) { G.S.gender = 'F'; document.querySelectorAll('.g-gender .g-pick').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.gender === 'F'))); }
  if (h) G.openTab(h.replace(/-girls$/, ''));
  document.querySelectorAll('.g-gender .g-pick').forEach((b) => b.addEventListener('click', () => G.setGender(b.dataset.gender)));
  document.querySelectorAll('#our-teams .g-pick').forEach((b) => b.addEventListener('click', () => G.setTeam(b.dataset.team)));
  document.querySelectorAll('#team-pick').forEach((s) => s.addEventListener('change', () => G.setTeam(s.value)));
  const rk = () => { dash.draw('rkrows'); dash.draw('scatter'); };
  document.querySelectorAll('#rk-class').forEach((s) => s.addEventListener('change', rk));
  document.querySelectorAll('#rk-sort').forEach((s) => s.addEventListener('change', () => dash.draw('rkrows')));
  document.querySelectorAll('#rk-search').forEach((s) => s.addEventListener('input', () => dash.draw('rkrows')));
  const W0 = { power: 0, psr: 0, colley: 30, wapt: 70, off: 0, def: 0 };
  Object.keys(W0).forEach((k) => document.querySelectorAll('#w-' + k).forEach((inp) => inp.addEventListener('input', () => {
    document.querySelectorAll('#rk-sort').forEach((s) => { s.value = 'custom'; });
    dash.draw('rkrows'); dash.draw('wl');
  })));
  document.querySelectorAll('#w-reset').forEach((b) => b.addEventListener('click', () => {
    Object.entries(W0).forEach(([k, v]) => document.querySelectorAll('#w-' + k).forEach((inp) => { inp.value = v; }));
    dash.draw('rkrows'); dash.draw('wl');
  }));
  document.querySelectorAll('#rank-table th[data-sort]').forEach((th) => {
    const go = () => { document.querySelectorAll('#rk-sort').forEach((s) => { s.value = th.dataset.sort; }); dash.draw('rkrows'); };
    th.addEventListener('click', go); th.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
  });
  document.querySelectorAll('#mu-site').forEach((s) => s.addEventListener('change', () => dash.draw('muout')));
  document.querySelectorAll('#mu-swap').forEach((b) => b.addEventListener('click', () => {
    const a = G.S.muA; G.S.muA = G.S.muB; G.S.muB = a;
    document.querySelectorAll('#mu-site').forEach((s) => { s.value = String(-(+s.value)); });
    dash.draw('mupick'); dash.draw('muout');
  }));
  ['#wk-class', '#wk-sort'].forEach((q) => document.querySelectorAll(q).forEach((s) => s.addEventListener('change', () => { dash.draw('wkrows'); dash.draw('wkcount'); })));
  document.querySelectorAll('#wk-search').forEach((s) => s.addEventListener('input', () => { dash.draw('wkrows'); dash.draw('wkcount'); }));
  document.querySelectorAll('#rs-class').forEach((s) => s.addEventListener('change', () => dash.draw('rsrows')));
  document.querySelectorAll('#rs-search').forEach((s) => s.addEventListener('input', () => dash.draw('rsrows')));
})();

/* ---------- shared ---------- */
dash.draw('asof', (el) => {
  const x = dash.data('params'); if (!G.state(el, x)) return;
  const a = x.data[0] && x.data[0].asof;
  el.textContent = a ? 'ratings through ' + d3.utcFormat('%b %-d')(new Date(a)) : '—';
});
dash.draw('wl', (o) => { const k = o.id.replace(/^w-|-v$/g, ''); const inp = document.querySelector('#w-' + k); o.textContent = inp ? inp.value : ''; });

/* ---------- TEAMS ---------- */
const CLASSES = ['7A', '6A', '5A', '4A', '3A', '2A', 'A', 'Private'];
function teamOptions(sel, current) {
  const x = G.d('teams');
  const rows = x.status === 'ok' ? x.data.slice().sort((a, b) => a.team.localeCompare(b.team)) : [];
  sel.replaceChildren(...CLASSES.map((c) => { const og = document.createElement('optgroup'); og.label = c; rows.filter((r) => r.bracket === c).forEach((r) => og.append(new Option(r.team, r.team))); return og; }));
  sel.value = current;
}
dash.draw('teampick', (sel) => teamOptions(sel, G.S.team));
function prow() { return G.teamRow(G.S.team); }
dash.draw('pname', (el) => { const x = G.d('teams'); if (!G.state(el, x)) return; el.textContent = G.S.team + ' ' + (G.S.gender === 'M' ? 'boys' : 'girls'); });
dash.draw('psub', (el) => {
  const x = G.d('teams'); if (!G.state(el, x)) return;
  const r = prow(); if (!r) { el.textContent = '—'; return; }
  el.textContent = r['class'] + (r.region ? ' · Region ' + r.region : '') + (r.bracket === 'Private' ? ' · Private bracket' : '');
});
dash.draw('pchip', (el) => { const r = prow(); el.replaceChildren(); if (r && r.trend) el.append(G.chip(r.trend)); });
dash.draw('pblurb', (el) => {
  const td = G.d('teams'), sd = G.d('schedule'), od = G.d('odds');
  if (!G.state(el, td.status !== 'ok' ? td : sd)) return;
  const t = td.data.find((r) => r.team === G.S.team); if (!t) { el.textContent = '—'; return; }
  const sh = G.short(t.team), cls = t.bracket === 'Private' ? 'the Private bracket' : t.bracket;
  const games = sd.data.filter((r) => r.team === t.team);
  const next = games.find((r) => r.status === 'upcoming' && r.pregame_win_prob !== '');
  const played = games.filter((r) => r.status === 'final');
  const o = od.status === 'ok' ? od.data.find((r) => r.team === t.team) : null;
  const P = [];
  if (next) {
    const p = G.num(next.pregame_win_prob);
    const where = next.site === 'Home' ? 'at home against' : next.site === 'Away' ? 'at' : 'against';
    const when = d3.utcFormat('%a %b %-d')(new Date(next.date));
    if (p >= 0.5) P.push(`${sh} (`, G.bold(t.record), `) is ${/^(8|11%|18%)/.test(G.odds(p)) ? 'an' : 'a'} `, G.bold(G.odds(p)), ` favorite ${where} ${next.opponent} on ${when}`);
    else P.push(`${sh} (`, G.bold(t.record), `) is the underdog ${where} ${next.opponent} on ${when}, with a `, G.bold(G.odds(p)), ' chance to win');
    P.push(next.pts_for !== '' ? `, projected ${next.pts_for}–${next.pts_against}. ` : '. ');
  } else P.push(`${sh} is `, G.bold(t.record), played.length ? ' with no more games on the board. ' : ' and hasn\'t played yet. ');
  const rr = G.num(t.resume_rank_class), pr = G.num(t.power_rank_class);
  if (rr != null && pr != null) {
    const gap = pr - rr;
    P.push('It ranks ', G.bold(G.ord(rr)), ` in ${cls} on the WBHF Résumé and `, G.bold(G.ord(pr)), ' by power rating',
      Math.abs(gap) >= 8 ? (gap > 0 ? ', so its record is ahead of the team. ' : ', so it\'s better than its record. ') : '. ');
  } else if (pr != null) P.push('Coming into the season it ranks ', G.bold(G.ord(pr)), ` in ${cls} by power rating, mostly on last season's results. `);
  const off = G.num(t.off_rank_class), def = G.num(t.def_rank_class);
  if (off != null && def != null && played.length) {
    const s = off <= def ? ['offense', off, t.ppg, 'points a game'] : ['defense', def, t.papg, 'allowed a game'];
    P.push(`Its ${s[0]} ${s[1] <= 10 ? 'leads the way' : 'is the better side'} (`, G.bold(G.ord(s[1])), ` in ${cls}` + (s[2] !== '' ? `, ${(+s[2]).toFixed(1)} ${s[3]})` : ')'));
    if (t.trend && t.trend !== 'Steady') P.push(', and it is trending ', G.bold({ Fire: '🔥 hot', Up: 'up', Down: 'down', Ice: '🧊 cold' }[t.trend] || t.trend.toLowerCase()));
    P.push('. ');
  }
  if (o && G.num(o.proj_rank_med) != null && G.num(o.games_left) > 0) {
    const p32 = G.num(o.p_top32), p16 = G.num(o.p_top16);
    P.push(`On GHSA's PSR it projects to finish about `, G.bold(G.ord(o.proj_rank_med)), ` in ${cls} (likely ${G.ord(o.proj_rank_lo)}–${G.ord(o.proj_rank_hi)}): `,
      G.bold(G.odds(p32)), ' to finish in the top 32, ', G.bold(G.odds(p16)), ' in the top 16.');
  }
  el.replaceChildren(...P);
});
dash.draw('pv', (el) => {
  const x = G.d('teams'); if (!G.state(el, x)) return;
  const r = prow(); el.textContent = r ? G.fmt(r[el.dataset.field], el.dataset.fmt) : '—';
});
dash.draw('pnext', (el) => {
  const x = G.d('schedule'); if (!G.state(el, x)) return;
  const g = x.data.find((r) => r.team === G.S.team && r.status === 'upcoming');
  if (!g) { el.replaceChildren(G.span('Next game', 'g-label'), G.span('No upcoming game on the board.')); return; }
  const a = document.createElement('div');
  a.append(g.site === 'Home' ? 'Hosts ' : g.site === 'Away' ? 'At ' : 'Vs. ', G.bold(g.opponent), g.site === 'Neutral' ? ' (neutral)' : '', ' · ', G.span(d3.utcFormat('%a %b %-d')(new Date(g.date))));
  const b = document.createElement('div');
  if (g.pregame_win_prob !== '') b.append('Win chance ', G.bold(G.odds(g.pregame_win_prob)), g.pts_for !== '' ? ` · projected ${g.pts_for}–${g.pts_against}` : '');
  else b.append(G.span('Not predicted (non-GHSA or unnamed opponent).', 'g-note'));
  el.replaceChildren(G.span('Next game', 'g-label'), a, b);
});
dash.draw('podds', (el) => {
  const x = G.d('odds'); el.replaceChildren();
  if (x.status !== 'ok') return;
  const r = x.data.find((q) => q.team === G.S.team); if (!r) return;
  const bar = (lab, v, alt) => {
    const row = document.createElement('div'); row.className = 'g-orow';
    const track = document.createElement('div'); track.className = 'g-track';
    const fill = document.createElement('div'); fill.className = 'g-fill';
    fill.style.width = (Math.max(0, Math.min(1, +v)) * 100) + '%'; fill.style.background = alt ? (dash.colors[1] || dash.colors[0]) : dash.colors[0];
    track.append(fill); const pv = G.span(+v < 0.005 && +v > 0 ? '<1%' : G.odds(v), 'g-pv');
    row.append(G.span(lab), track, pv); return row;
  };
  // state-tournament rounds (once GHSA posts brackets): show only rounds still to be decided, never a completed round
  const rounds = [['reach_rd2', 'Rd 2'], ['quarterfinal', 'QF'], ['semifinal', 'Semis'], ['final', 'Final'], ['title', 'Title']].filter(([f]) => f in r && G.num(r[f]) != null);
  if (rounds.length) {
    const live = rounds.filter(([f]) => +r[f] < 0.9999);
    if (live.length && live.some(([f]) => +r[f] > 0)) el.append(G.span('Chance to reach', 'g-label'), ...live.map(([f, lab]) => bar(lab, r[f], f === 'title')));
    return;
  }
  if (G.num(r.games_left) === 0 || G.num(r.p_top32) == null) return;
  el.append(G.span(`Projected GHSA PSR rank: about ${G.ord(r.proj_rank_med)} in ${r.bracket} (likely ${G.ord(r.proj_rank_lo)}–${G.ord(r.proj_rank_hi)})`, 'g-label'),
    bar('Top 32', r.p_top32), bar('Top 16', r.p_top16), bar('Top 8', r.p_top8), bar('No. 1', r.p_no1, true),
    G.span('Top 32 make the state tournament; top 16 host round 1. Region champions also get a top-16 seed (not modeled yet).', 'g-note'));
});
dash.draw('psched', (tb) => {
  const x = G.d('schedule'); if (x.status !== 'ok') { tb.replaceChildren(); return; }
  const rows = x.data.filter((r) => r.team === G.S.team);
  const fd = d3.utcFormat('%b %-d');
  tb.replaceChildren(...rows.map((g) => {
    const tr = document.createElement('tr'); if (g.status !== 'final') tr.className = 'g-up';
    const td = (t, n) => { const c = document.createElement('td'); c.textContent = t == null ? '' : t; if (n) c.className = 'n'; return c; };
    const opp = td(g.opponent);
    if (String(g.opp_ghsa).toLowerCase() === 'true' && G.teamRow(g.opponent)) G.link(opp, g.opponent);
    else opp.append(G.span(' (non-GHSA)', 'g-note'));
    const res = td(''); const r0 = (g.result || '').charAt(0);
    if (g.result) { const s = G.span(g.result, 'g-res'); s.dataset.r = r0; res.append(s); }
    else res.textContent = g.status === 'awaiting score' ? 'awaiting score' : (g.round !== 'Regular season' ? g.round : '');
    const wp = td(''); const p = G.num(g.pregame_win_prob);
    if (p != null) {
      const bar = document.createElement('span'); bar.className = 'g-wpbar'; const i = document.createElement('i');
      i.style.width = (p * 100) + '%'; i.style.background = dash.colors[0]; bar.append(i); wp.append(bar, G.span(G.odds(p)));
    } else wp.textContent = '—';
    tr.append(td(fd(new Date(g.date))), opp, td(g.site), res, td(g.pts_for, true), td(g.pts_against, true), wp);
    return tr;
  }));
});
dash.draw('pchart', (el) => {
  const x = G.d('schedule'); if (!G.state(el, x)) return;
  const rows = x.data.filter((r) => r.team === G.S.team && r.status === 'final' && r.pts_for !== '' && !(r.result || '').includes('forfeit'))
    .map((r) => ({ ...r, m: +r.pts_for - +r.pts_against, pm: G.num(r.pregame_margin) }));
  if (!rows.length) { el.textContent = 'No scored games yet.'; return; }
  const W = Math.max(260, el.clientWidth), H = 240, mg = { t: 14, r: 8, b: 44, l: 36 };
  const ext = d3.extent(rows.flatMap((r) => [r.m, r.pm ?? r.m, 0]));
  const xs = d3.scaleBand().domain(rows.map((_, i) => i)).range([mg.l, W - mg.r]).padding(0.3);
  const y = d3.scaleLinear().domain(ext).nice().range([H - mg.b, mg.t]);
  const svg = d3.create('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`).attr('role', 'img')
    .attr('aria-label', G.S.team + ' game margins: ' + rows.map((r) => r.opponent + ' ' + (r.m > 0 ? '+' : '') + r.m).join(', '));
  svg.append('g').attr('transform', `translate(${mg.l},0)`).call(d3.axisLeft(y).ticks(5).tickFormat((v) => (v > 0 ? '+' : '') + v).tickSize(-(W - mg.l - mg.r)))
    .call((g) => g.select('.domain').remove()).call((g) => g.selectAll('.tick line').style('stroke', 'var(--cds-chart-grid)'));
  svg.append('line').attr('x1', mg.l).attr('x2', W - mg.r).attr('y1', y(0)).attr('y2', y(0)).style('stroke', 'var(--cds-chart-axis)');
  const every = Math.ceil(rows.length / Math.max(1, Math.floor((W - mg.l) / 46)));
  svg.append('g').selectAll('text').data(rows).join('text').attr('text-anchor', 'end')
    .attr('transform', (r, i) => `translate(${xs(i) + xs.bandwidth() / 2},${H - mg.b + 12}) rotate(-35)`)
    .text((r, i) => i % every ? '' : G.short(r.opponent).slice(0, 12));
  svg.append('g').selectAll('rect').data(rows).join('rect').attr('x', (r, i) => xs(i)).attr('width', xs.bandwidth())
    .attr('y', (r) => y(Math.max(0, r.m))).attr('height', (r) => Math.abs(y(r.m) - y(0)) || 1).attr('rx', 2)
    .style('fill', (r) => r.m > 0 ? 'var(--color-ok)' : 'var(--color-bad)').style('fill-opacity', 0.75);
  svg.append('g').selectAll('circle').data(rows.filter((r) => r.pm != null)).join('circle')
    .attr('cx', (r) => xs(rows.indexOf(r)) + xs.bandwidth() / 2).attr('cy', (r) => y(r.pm)).attr('r', 4)
    .style('fill', 'var(--color-panel)').style('stroke', 'var(--color-fg)').style('stroke-width', 1.5);
  el.replaceChildren(svg.node());
  const tp = G.tip(el), band = xs.step();
  svg.on('pointermove', (ev) => {
    const r0 = svg.node().getBoundingClientRect(); const px = (ev.clientX - r0.left) * (W / r0.width);
    const r = rows[Math.floor((px - mg.l) / band)]; if (!r) { tp.hide(); return; }
    tp.show(ev, (r.site === 'Away' ? 'at ' : 'vs ') + r.opponent, [r.result + ' ' + r.pts_for + '–' + r.pts_against,
      r.pm != null ? 'Expected ' + (r.pm > 0 ? '+' : '') + r.pm + ' · win chance ' + G.odds(r.pregame_win_prob) : 'No pregame number (non-GHSA)']);
  }).on('pointerleave', () => tp.hide());
});

/* ---------- RÉSUMÉ ---------- */
dash.draw('rsrows', (tb) => {
  const x = G.d('teams'); if (x.status !== 'ok') { tb.replaceChildren(); return; }
  const val = (q) => { const s = document.querySelector(q); return s ? s.value : ''; };
  const cls = val('#rs-class') || '5A', q = val('#rs-search').trim().toLowerCase();
  const pct = (v) => { v = G.num(v); return v == null ? '—' : v < 0.01 ? '<1%' : v > 0.99 ? '>99%' : Math.round(v * 100) + '%'; };
  const rows = x.data.filter((t) => t.bracket === cls && (!q || t.team.toLowerCase().includes(q)))
    .sort((a, b) => (G.num(a.resume_rank_class) ?? 999) - (G.num(b.resume_rank_class) ?? 999));
  tb.replaceChildren(...rows.map((t) => {
    const tr = document.createElement('tr'); if (G.FOCUS.includes(t.team)) tr.className = 'g-me';
    const td = (v, n) => { const e = document.createElement('td'); e.textContent = v == null || v === '' ? '—' : v; if (n) e.className = 'n'; return e; };
    const gap = G.num(t.rating_vs_resume);
    const wrap = (v) => { const e = td(v); e.style.whiteSpace = 'normal'; e.style.minWidth = '12em'; return e; };
    tr.append(td(t.resume_rank_class, true), G.link(td(t.team), t.team), td(t.record), td(G.fmt(t.wapt, 'signed2'), true), td(pct(t.p_match), true), td(pct(t.p_match_elite), true),
      td(t.wapt_rank_class, true), td(t.colley_rank_class, true), td(t.sched_rank_class, true), td(gap == null ? '—' : (gap > 0 ? '+' : '') + gap, true),
      wrap(t.best_win), wrap(t.losses_to), td(t.h2h_note || ''));
    return tr;
  }));
});

/* ---------- RANKINGS ---------- */
dash.draw('rkrows', (tb) => {
  const x = G.d('teams'); if (x.status !== 'ok') { tb.replaceChildren(); return; }
  const val = (q) => { const s = document.querySelector(q); return s ? s.value : ''; };
  const cls = val('#rk-class'), sort = val('#rk-sort') || 'resume', q = val('#rk-search').trim().toLowerCase();
  const pool = x.data.filter((t) => !cls || t.bracket === cls);
  const M = { power: (t) => G.num(t.power), psr: (t) => G.num(t.psr), colley: (t) => { const v = G.num(t.colley_rank); return v == null ? null : -v; },
    wapt: (t) => G.num(t.wapt), off: (t) => G.num(t.off_rating), def: (t) => G.num(t.def_rating) };
  const z = {};
  Object.entries(M).forEach(([k, f]) => { const vs = pool.map(f).filter((v) => v != null); const m = d3.mean(vs), s = d3.deviation(vs) || 1; z[k] = (t) => { const v = f(t); return v == null ? null : (v - m) / s; }; });
  const w = {}; Object.keys(M).forEach((k) => { const i = document.querySelector('#w-' + k); w[k] = i ? +i.value : 0; });
  const custom = (t) => { let a = 0, b = 0; Object.keys(M).forEach((k) => { const v = z[k](t); if (v != null && w[k] > 0) { a += w[k] * v; b += w[k]; } }); return b ? a / b : null; };
  const resumeKey = cls ? (t) => { const v = G.num(t.resume_rank_class); return v == null ? null : -v; } : (t) => G.num(t.resume_score);
  const key = sort === 'custom' ? custom : sort === 'resume' ? resumeKey : M[sort];
  const ranked = pool.map((t) => ({ t, k: key(t), c: custom(t) })).sort((a, b) => (b.k ?? -1e9) - (a.k ?? -1e9));
  ranked.forEach((r, i) => { r.rank = r.k == null ? null : i + 1; });
  document.querySelectorAll('#rank-table th[data-sort]').forEach((th) => th.setAttribute('aria-sort', th.dataset.sort === sort ? 'descending' : 'none'));
  const show = q ? ranked.filter((r) => r.t.team.toLowerCase().includes(q)) : ranked;
  tb.replaceChildren(...show.map(({ t, rank, c }) => {
    const tr = document.createElement('tr'); if (G.FOCUS.includes(t.team)) tr.className = 'g-me';
    const td = (v, n) => { const e = document.createElement('td'); e.textContent = v == null || v === '' ? '—' : v; if (n) e.className = 'n'; return e; };
    const tr2 = td(''); if (t.trend) { tr2.textContent = ''; tr2.append(G.chip(t.trend)); }
    tr.append(td(rank, true), G.link(td(t.team), t.team), td(t.bracket), td(t.record), td(t.resume_rank_class, true), td(G.fmt(t.power, 'signed1'), true),
      td(t.psr ? (+t.psr).toFixed(4) : '—', true), td(t.colley_rank, true), td(G.fmt(t.wapt, 'signed2'), true), td(G.fmt(t.off_rating, 'signed1'), true),
      td(G.fmt(t.def_rating, 'signed1'), true), td(G.fmt(t.ppg, 'dec1'), true), td(G.fmt(t.papg, 'dec1'), true), td(G.fmt(t.sos, 'signed1'), true), tr2,
      td(c == null ? '—' : (c > 0 ? '+' : '') + c.toFixed(2), true), td(t.h2h_note || ''));
    return tr;
  }));
});
dash.draw('scatter', (el) => {
  const x = G.d('teams'); if (!G.state(el, x)) return;
  const s = document.querySelector('#rk-class'); const cls = s ? s.value : '5A';
  const pts = x.data.filter((t) => (!cls || t.bracket === cls) && G.num(t.psr) != null).map((t) => ({ ...t, x: +t.psr, y: +t.power }));
  if (pts.length < 2) { el.textContent = 'Not enough teams with a GHSA PSR yet.'; return; }
  const W = Math.max(260, el.clientWidth), H = Math.min(380, Math.max(240, W * 0.5)), m = { t: 14, r: 14, b: 36, l: 40 };
  const xs = d3.scaleLinear().domain(d3.extent(pts, (p) => p.x)).nice().range([m.l, W - m.r]);
  const y = d3.scaleLinear().domain(d3.extent(pts, (p) => p.y)).nice().range([H - m.b, m.t]);
  const svg = d3.create('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`).attr('role', 'img').attr('aria-label', `${cls || 'All classes'}: power rating against GHSA PSR for ${pts.length} teams`);
  svg.append('g').attr('transform', `translate(0,${H - m.b})`).call(d3.axisBottom(xs).ticks(Math.max(3, Math.floor(W / 90))).tickFormat(d3.format('.2f')).tickSize(-(H - m.t - m.b))).call((g) => g.select('.domain').remove()).call((g) => g.selectAll('.tick line').style('stroke', 'var(--cds-chart-grid)'));
  svg.append('g').attr('transform', `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(5).tickFormat((v) => (v > 0 ? '+' : '') + v).tickSize(-(W - m.l - m.r))).call((g) => g.select('.domain').remove()).call((g) => g.selectAll('.tick line').style('stroke', 'var(--cds-chart-grid)'));
  svg.append('text').attr('x', W - m.r).attr('y', H - 4).attr('text-anchor', 'end').text('GHSA PSR →');
  svg.append('text').attr('x', m.l + 4).attr('y', m.t + 10).text('Power ↑');
  const mx = d3.mean(pts, (p) => p.x), my = d3.mean(pts, (p) => p.y);
  const b = d3.sum(pts, (p) => (p.x - mx) * (p.y - my)) / (d3.sum(pts, (p) => (p.x - mx) ** 2) || 1);
  const [x0, x1] = xs.domain();
  svg.append('line').attr('x1', xs(x0)).attr('x2', xs(x1)).attr('y1', y(my + b * (x0 - mx))).attr('y2', y(my + b * (x1 - mx))).style('stroke', 'var(--cds-chart-reference)').attr('stroke-dasharray', '4 3');
  const me = (p) => G.FOCUS.includes(p.team);
  svg.append('g').selectAll('circle').data(pts).join('circle').attr('cx', (p) => xs(p.x)).attr('cy', (p) => y(p.y)).attr('r', (p) => me(p) ? 6 : 3.5)
    .style('fill', (p) => me(p) ? (dash.colors[1] || dash.colors[0]) : dash.colors[0]).style('fill-opacity', (p) => me(p) ? 1 : 0.5).style('stroke', 'var(--color-panel)');
  svg.append('g').selectAll('text').data(pts.filter(me)).join('text').attr('x', (p) => xs(p.x) + 8).attr('y', (p) => y(p.y) + 4).style('fill', 'var(--color-fg)').text((p) => G.short(p.team));
  el.replaceChildren(svg.node());
  const tp = G.tip(el); const node = svg.node();
  const near = (ev) => { const r = node.getBoundingClientRect(); const k = W / r.width; const px = (ev.clientX - r.left) * k, py = (ev.clientY - r.top) * k; let best = null, bd = 300; pts.forEach((p) => { const dd = (xs(p.x) - px) ** 2 + (y(p.y) - py) ** 2; if (dd < bd) { bd = dd; best = p; } }); return best; };
  node.addEventListener('pointermove', (ev) => { const p = near(ev); if (!p) { tp.hide(); return; } tp.show(ev, p.team, [p.bracket + ' · ' + p.record, 'Power ' + G.fmt(p.power, 'signed1') + ' (#' + p.power_rank_class + ' in class)', 'PSR ' + (+p.psr).toFixed(4) + ' (#' + p.psr_rank_class + ')']); });
  node.addEventListener('pointerleave', () => tp.hide());
  node.addEventListener('click', (ev) => { const p = near(ev); if (p) G.showTeam(p.team); });
});

/* ---------- MATCHUPS ---------- */
dash.draw('mupick', (sel) => {
  teamOptions(sel, sel.dataset.side === 'a' ? G.S.muA : G.S.muB);
  sel.onchange = () => { if (sel.dataset.side === 'a') G.S.muA = sel.value; else G.S.muB = sel.value; dash.draw('muout'); };
});
function projScore(P, A, B, site) {
  const m = +A.power - +B.power + +P.hfa * site;
  const sd = Math.sqrt((+P.sigma) ** 2 + (+A.power_sd) ** 2 + (+B.power_sd) ** 2);
  const raw = (+P.mu + (+A.off_rating || 0) - (+B.def_rating || 0) + +P.h_pts * site) + (+P.mu + (+B.off_rating || 0) - (+A.def_rating || 0) - +P.h_pts * site);
  let tot = +P.league_total + +P.shrink * (raw - +P.league_total); tot = Math.max(tot, Math.abs(m) + 20);
  const p = G.Phi(m / sd);
  let sA = Math.round((tot + m) / 2), sB = Math.round((tot - m) / 2);
  if (p >= 0.5 && sA <= sB) sA = sB + 1; if (p < 0.5 && sB <= sA) sB = sA + 1;
  return { m, sd, p, sA, sB };
}
dash.draw('muout', (el) => {
  const x = G.d('teams'), pr = G.d('params'); if (!G.state(el, x.status !== 'ok' ? x : pr)) return;
  const P = pr.data[0], A = G.teamRow(G.S.muA), B = G.teamRow(G.S.muB);
  if (!A || !B) { el.textContent = 'Pick two teams.'; return; }
  if (A.team === B.team) { el.textContent = 'Pick two different teams.'; return; }
  const ss = document.querySelector('#mu-site'); const site = ss ? +ss.value : 0;
  const r = projScore(P, A, B, site);
  const side = (t, p, s, right) => { const box = document.createElement('div'); box.className = 'g-side' + (right ? ' r' : ''); box.append(G.span(t.team, 'g-team'), G.span(G.odds(p), 'g-big'), G.span('Projected ' + s, 'g-note')); return box; };
  const top = document.createElement('div'); top.className = 'g-mu';
  top.append(side(A, r.p, r.sA), G.span(site === 0 ? 'neutral' : 'at ' + G.short(site > 0 ? A.team : B.team), 'g-vs'), side(B, 1 - r.p, r.sB, true));
  const bar = document.createElement('div'); bar.className = 'g-split'; bar.setAttribute('role', 'img'); bar.setAttribute('aria-label', `${A.team} ${G.odds(r.p)}, ${B.team} ${G.odds(1 - r.p)}`);
  const s1 = document.createElement('span'); s1.style.width = (r.p * 100) + '%'; s1.style.background = dash.colors[0];
  const s2 = document.createElement('span'); s2.style.width = ((1 - r.p) * 100) + '%'; s2.style.background = dash.colors[1] || 'var(--cds-chart-muted)';
  bar.append(s1, s2);
  const fav = r.m >= 0 ? A : B;
  const line = G.span(`${fav.team} by ${Math.abs(r.m).toFixed(1)} points. Score ${G.short(A.team)} ${r.sA}, ${G.short(B.team)} ${r.sB}.`, 'g-note');
  const tbl = document.createElement('table'); tbl.className = 'g-t g-cmp'; const body = document.createElement('tbody');
  [['Record', 'record'], ['Class', 'bracket'], ['Power', 'power', 'signed1'], ['Offense', 'off_rating', 'signed1'], ['Defense', 'def_rating', 'signed1'], ['Pts/game', 'ppg', 'dec1'],
    ['Allowed/game', 'papg', 'dec1'], ['WBHF Résumé (class)', 'resume_rank_class', 'rank'], ['GHSA PSR', 'psr', 'psr'], ['WAPT', 'wapt', 'signed2'], ['Schedule', 'sos', 'signed1'], ['Trend', 'trend']]
    .forEach(([lab, f, ft]) => { const tr = document.createElement('tr'); const a = document.createElement('td'); a.append(G.bold(G.fmt(A[f], ft))); const l = document.createElement('td'); l.textContent = lab; const b = document.createElement('td'); b.append(G.bold(G.fmt(B[f], ft))); tr.append(a, l, b); body.append(tr); });
  tbl.append(body); const wrap = document.createElement('div'); wrap.className = 'g-tablewrap'; wrap.append(tbl);
  el.replaceChildren(top, bar, line, wrap);
});
dash.draw('kpis', (el) => {
  const sc = G.d('scorecard'), bt = G.d('backtest');
  if (sc.status !== 'ok' || bt.status !== 'ok') { G.state(el, sc.status !== 'ok' ? sc : bt); return; }
  const games = d3.sum(sc.data, (w) => +w.games), correct = d3.sum(sc.data, (w) => +w.correct);
  const ll = games ? d3.sum(sc.data, (w) => +w.log_loss * +w.games) / games : null;
  const b = bt.data[0];
  const box = (lab, val, cls) => { const dv = document.createElement('div'); dv.append(G.span(lab, 'g-label'), G.span(val, cls || 'g-num')); return dv; };
  el.replaceChildren(
    box('This season: picked correctly', games ? (correct / games * 100).toFixed(1) + '%' : 'starts with the first saved update', games ? 'g-big2' : 'g-num'),
    box('Correct / games', games ? `${correct} / ${games}` : '—'), box('Log-loss', ll == null ? '—' : ll.toFixed(3)),
    box(`2025–26 backtest (${G.glab()})`, b ? `${(+b.acc * 100).toFixed(1)}% of ${d3.format(',')(+b.n)} games · log-loss ${(+b.logloss).toFixed(3)}` : '—'));
});
dash.draw('weekly', (el) => {
  const x = G.d('scorecard'); if (!G.state(el, x)) return;
  const rows = x.data.map((r) => ({ ...r, acc: +r.accuracy }));
  if (!rows.length) { el.textContent = 'Fills in once saved predictions have been played.'; return; }
  const W = Math.max(260, el.clientWidth), H = 220, m = { t: 22, r: 8, b: 40, l: 38 };
  const xs = d3.scaleBand().domain(rows.map((r) => r.blk)).range([m.l, W - m.r]).padding(0.35);
  const y = d3.scaleLinear().domain([0, 1]).range([H - m.b, m.t]);
  const svg = d3.create('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`).attr('role', 'img').attr('aria-label', 'Share of games picked correctly each update: ' + rows.map((r) => r.label + ' ' + Math.round(r.acc * 100) + '%').join(', '));
  svg.append('g').attr('transform', `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(4).tickFormat(d3.format('.0%')).tickSize(-(W - m.l - m.r))).call((g) => g.select('.domain').remove()).call((g) => g.selectAll('.tick line').style('stroke', 'var(--cds-chart-grid)'));
  svg.append('g').selectAll('text.l').data(rows).join('text').attr('x', (r) => xs(r.blk) + xs.bandwidth() / 2).attr('y', H - m.b + 16).attr('text-anchor', 'middle').text((r) => r.label);
  svg.append('g').selectAll('rect').data(rows).join('rect').attr('x', (r) => xs(r.blk)).attr('width', xs.bandwidth()).attr('y', (r) => y(r.acc)).attr('height', (r) => y(0) - y(r.acc)).attr('rx', 3).style('fill', dash.colors[0]);
  svg.append('g').selectAll('text.v').data(rows).join('text').attr('x', (r) => xs(r.blk) + xs.bandwidth() / 2).attr('y', (r) => y(r.acc) - 6).attr('text-anchor', 'middle').style('fill', 'var(--color-fg)').text((r) => (r.acc * 100).toFixed(0) + '%');
  el.replaceChildren(svg.node());
  const tp = G.tip(el);
  svg.selectAll('rect').on('pointermove', (ev, r) => tp.show(ev, r.label, [r.correct + ' of ' + r.games + ' correct', 'Log-loss ' + (+r.log_loss).toFixed(3)])).on('pointerleave', () => tp.hide());
});
dash.draw('calib', (el) => {
  const x = G.d('calibration'); if (!G.state(el, x)) return;
  const rows = x.data.map((r) => ({ ...r, p: +r.predicted, a: +r.actual, n: +r.games, live: r.source === 'live' }));
  const W = Math.max(260, el.clientWidth), H = Math.min(300, Math.max(220, W * 0.6)), m = { t: 12, r: 14, b: 34, l: 42 };
  const xs = d3.scaleLinear().domain([0.5, 1]).range([m.l, W - m.r]);
  const y = d3.scaleLinear().domain([0.4, 1]).range([H - m.b, m.t]);
  const r = d3.scaleSqrt().domain([0, d3.max(rows, (q) => q.n) || 1]).range([3, 12]);
  const svg = d3.create('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`).attr('role', 'img').attr('aria-label', 'Predicted vs actual favorite win rate: ' + rows.map((q) => (q.live ? 'live ' : 'backtest ') + q.bin + ' won ' + Math.round(q.a * 100) + '%').join('; '));
  svg.append('g').attr('transform', `translate(0,${H - m.b})`).call(d3.axisBottom(xs).ticks(5).tickFormat(d3.format('.0%')).tickSize(-(H - m.t - m.b))).call((g) => g.select('.domain').remove()).call((g) => g.selectAll('.tick line').style('stroke', 'var(--cds-chart-grid)'));
  svg.append('g').attr('transform', `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(6).tickFormat(d3.format('.0%')).tickSize(-(W - m.l - m.r))).call((g) => g.select('.domain').remove()).call((g) => g.selectAll('.tick line').style('stroke', 'var(--cds-chart-grid)'));
  svg.append('line').attr('x1', xs(0.5)).attr('y1', y(0.5)).attr('x2', xs(1)).attr('y2', y(1)).style('stroke', 'var(--cds-chart-reference)').attr('stroke-dasharray', '4 3');
  svg.append('text').attr('x', W - m.r).attr('y', H - 4).attr('text-anchor', 'end').text('Predicted →');
  svg.append('text').attr('x', m.l + 4).attr('y', m.t + 10).text('Actually won ↑');
  svg.append('g').selectAll('circle').data(rows).join('circle').attr('cx', (q) => xs(q.p)).attr('cy', (q) => y(q.a)).attr('r', (q) => r(q.n))
    .style('fill', (q) => q.live ? dash.colors[0] : 'var(--color-panel)').style('fill-opacity', 0.85).style('stroke', dash.colors[0]).style('stroke-width', 1.5);
  el.replaceChildren(svg.node());
  const tp = G.tip(el);
  svg.selectAll('circle').on('pointermove', (ev, q) => tp.show(ev, q.bin + ' favorites (' + (q.live ? 'this season' : '2025–26 backtest') + ')', [q.n + ' games', 'Predicted ' + (q.p * 100).toFixed(1) + '%', 'Won ' + (q.a * 100).toFixed(1) + '%'])).on('pointerleave', () => tp.hide());
});

/* ---------- THIS WEEK ---------- */
function wkFilter(x) {
  const val = (q) => { const s = document.querySelector(q); return s ? s.value : ''; };
  const cls = val('#wk-class'), sort = val('#wk-sort') || 'date', q = val('#wk-search').trim().toLowerCase();
  let rows = x.data.filter((g) => (!cls || g.home_class === cls || g.away_class === cls) && (!q || (g.home + ' ' + g.away).toLowerCase().includes(q)));
  const cmp = { close: (a, b) => +a.p_favorite - +b.p_favorite, lopsided: (a, b) => +b.p_favorite - +a.p_favorite,
    best: (a, b) => (+b.home_power + +b.away_power) - (+a.home_power + +a.away_power), date: (a, b) => a.date.localeCompare(b.date) || +a.p_favorite - +b.p_favorite };
  return rows.slice().sort(cmp[sort] || cmp.date);
}
dash.draw('wkrows', (tb) => {
  const x = G.d('games'); if (x.status !== 'ok') { tb.replaceChildren(); return; }
  const fd = d3.utcFormat('%a %-m/%-d');
  tb.replaceChildren(...wkFilter(x).map((g) => {
    const tr = document.createElement('tr'); if (G.FOCUS.includes(g.home) || G.FOCUS.includes(g.away)) tr.className = 'g-me';
    const td = (t, n) => { const c = document.createElement('td'); c.textContent = t; if (n) c.className = 'n'; return c; };
    const p = +g.p_favorite;
    const wp = td(''); const bar = document.createElement('span'); bar.className = 'g-wpbar'; const i = document.createElement('i');
    i.style.width = (p * 100) + '%'; i.style.background = dash.colors[0]; bar.append(i); wp.append(bar, G.span(G.odds(p)));
    const home = G.link(td(g.home), g.home); if (String(g.neutral) === 'True' || String(g.neutral) === 'true') home.append(G.span(' (neutral)', 'g-note'));
    tr.append(td(fd(new Date(g.date))), G.link(td(g.away), g.away), td(g.away_class), td(g.away_record), home, td(g.home_class), td(g.home_record),
      td(g.away_pts, true), td(g.home_pts, true), td(g.favorite), wp, td((+g.spread).toFixed(1), true));
    return tr;
  }));
});
dash.draw('wkcount', (el) => {
  const x = G.d('games'); if (!G.state(el, x)) return;
  const rows = wkFilter(x), n = rows.length, road = rows.filter((g) => g.favorite === g.away && !(String(g.neutral).toLowerCase() === 'true')).length;
  el.textContent = `${n} ${G.glab()} game${n === 1 ? '' : 's'} shown. In ${road} of them the road team is the favorite.`;
});
dash.draw('closest', (el) => {
  const x = G.d('games'); if (!G.state(el, x)) return;
  const tp = G.tip(el);
  const rows = x.data.slice().sort((a, b) => +a.p_favorite - +b.p_favorite).slice(0, 10).map((g) => {
    const row = document.createElement('div'); row.className = 'g-lrow';
    const top = document.createElement('div'); top.className = 'g-lt';
    const p = document.createElement('span'); p.append(G.short(g.favorite) + ' ', G.bold(G.odds(g.p_favorite)));
    top.append(G.span(`${g.away} at ${g.home} · ${d3.utcFormat('%a %-m/%-d')(new Date(g.date))}`), p);
    const track = document.createElement('div'); track.className = 'g-ltrack';
    const fill = document.createElement('div'); fill.className = 'g-fill'; fill.style.width = (g.p_favorite * 100) + '%'; fill.style.background = dash.colors[0];
    track.append(fill, document.createElement('i'));
    row.append(top, track);
    row.addEventListener('pointermove', (ev) => tp.show(ev, g.away + ' at ' + g.home, ['Favorite: ' + g.favorite + ' ' + G.odds(g.p_favorite), 'Projected: ' + g.home + ' ' + g.home_pts + ', ' + g.away + ' ' + g.away_pts, 'Spread: ' + g.spread + ' pts']));
    row.addEventListener('pointerleave', () => tp.hide());
    return row;
  });
  el.replaceChildren(...(rows.length ? rows : [G.span('No games in the next 7 days.', 'g-note')]), tp.el);
});

/* ---------- LIVE WIN PROBABILITY (basketball) ---------- */
window.LWP = (function () {
  const REG = 1920, OTS = 240;
  const L = { a: null, h: null, neutral: false, sa: 0, sh: 0, q: '1', clock: '8:00', ball: 0, log: [], p: null, key: '', all: {}, gender: null };
  function params(Pg, sdGame) {
    const ip = JSON.parse(Pg.inplay || '{}'); if (!ip.sigma) return null;
    const s = sdGame * ip.b_pre / Math.sqrt(1 + ip.f0), ratio = s / ip.sigma;
    return { ...ip, sigma: s, late: { ...ip.late, sigma: ip.late.sigma * ratio } };
  }
  const interp = (x, xs, ys) => { if (x <= xs[0]) return ys[0]; for (let i = 1; i < xs.length; i++) if (x <= xs[i]) return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1]); return ys[ys.length - 1]; };
  const tail = (P, p) => { const s = Math.min(p, 1 - p), c = interp(s, P.tail_s, P.tail_c); return p < 0.5 ? c : 1 - c; };
  function wp(P, lead, pre, secs, poss) {
    const f = secs / REG;
    const z = (lead + P.b_pre * pre * f + P.b_pos * poss + P.b0) / (P.sigma * Math.sqrt(f + P.f0));
    let p = tail(P, G.Phi(z));
    const Lt = P.late, t = Math.round(secs);
    if (t <= Lt.fit_max_s) {
      const g = (t + 1) / (t + 1 + Lt.cg), h = (t + 1) / (t + 1 + Lt.ch);
      const zl = (lead + Lt.b_pre * pre * f + (Lt.b_pos * poss + Lt.b0) * h) / (Lt.sigma * Math.sqrt(f + Lt.f0 * g));
      const w = Math.max(0, Math.min(1, (Lt.fit_max_s - t) / (Lt.fit_max_s - Lt.blend_from_s)));
      p = w * tail(P, G.Phi(zl)) + (1 - w) * p;
    }
    if (t === 0) { if (lead > 0) return 1; if (lead < 0) return 0; const fo = OTS / REG; return tail(P, G.Phi(P.b_pre * pre * fo / (P.sigma * Math.sqrt(fo + P.f0)))); }
    return p;
  }
  function clockSecs() { const m = (L.clock.match(/^(\d{1,2}):?(\d{0,2})$/) || [0, 8, 0]).slice(1).map(Number); return (m[0] || 0) * 60 + (m[1] || 0); }
  function isOT() { return L.q.startsWith('OT'); }
  function secsLeft() { const c = Math.min(isOT() ? OTS : 480, clockSecs()); return isOT() ? c : (4 - Number(L.q)) * 480 + c; }
  function elapsedMin() { const c = Math.min(isOT() ? OTS : 480, clockSecs()); if (isOT()) { const k = Number(L.q.slice(2) || 1); return 32 + 4 * (k - 1) + (OTS - c) / 60; } return 32 - secsLeft() / 60; }
  function pregame(Pg, A, H, neutral) {
    const home = neutral ? 0 : 1;
    const r = projScore(Pg, H, A, home);
    return { m: r.m, sd: r.sd, p: r.p, eh: r.sA, ea: r.sB };
  }
  const pct = (p) => p > 0.995 ? '>99%' : p < 0.005 ? '<1%' : Math.round(p * 100) + '%';
  function setGame(a, h, neutral) {
    if (L.key) L.all[L.key] = { sa: L.sa, sh: L.sh, q: L.q, clock: L.clock, ball: L.ball, log: L.log };
    L.key = G.S.gender + '|' + a + '|' + h + '|' + (neutral ? 1 : 0); L.a = a; L.h = h; L.neutral = neutral;
    Object.assign(L, { sa: 0, sh: 0, q: '1', clock: '8:00', ball: 0, log: [] }, L.all[L.key] || {});
  }
  return { L, params, wp, secsLeft, elapsedMin, isOT, pregame, pct, setGame };
})();

dash.draw('livewp', {
  mount(el) {
    const L = LWP.L, mk = (tag, cls, txt) => { const e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; };
    const ui = {};
    const gameRow = mk('div', 'g-ctrl');
    const gf = mk('div', 'g-field'); const gl = mk('label', null, 'Game'); gl.htmlFor = 'lw-game';
    ui.game = mk('select', 'dash-select'); ui.game.id = 'lw-game'; gf.append(gl, ui.game); gameRow.append(gf);
    const af = mk('div', 'g-field'); const al = mk('label', null, 'Away / first team'); al.htmlFor = 'lw-a'; ui.a = mk('select', 'dash-select'); ui.a.id = 'lw-a'; af.append(al, ui.a);
    const hf = mk('div', 'g-field'); const hl = mk('label', null, 'Home / second team'); hl.htmlFor = 'lw-h'; ui.h = mk('select', 'dash-select'); ui.h.id = 'lw-h'; hf.append(hl, ui.h);
    const nf = mk('label', 'g-chk'); ui.nt = mk('input'); ui.nt.type = 'checkbox'; nf.append(ui.nt, ' Neutral site');
    ui.custom = mk('div', 'g-ctrl'); ui.custom.append(af, hf, nf); ui.custom.hidden = true;
    ui.pre = mk('p', 'g-note');
    const top = mk('div', 'g-panel'); top.append(gameRow, ui.custom, ui.pre);
    const board = mk('div', 'g-panel'); board.append(mk('h3', null, 'Scoreboard'));
    ui.rows = {};
    ['A', 'H'].forEach((side) => {
      const r = mk('div', 'g-sb'); const nm = mk('div', 'g-sbn'); const n = mk('span', 'g-sbname'); const rec = mk('small', 'g-note'); nm.append(n, rec);
      const sc = mk('div', 'g-sbscore', '0'); const adds = mk('div', 'g-seg');
      [['+3', 3], ['+2', 2], ['+1', 1], ['−1', -1]].forEach(([lab, v]) => {
        const b = mk('button', 'g-btn', lab); b.type = 'button'; b.setAttribute('aria-label', lab + ' points');
        b.onclick = () => { if (side === 'A') L.sa = Math.max(0, L.sa + v); else L.sh = Math.max(0, L.sh + v); draw(); }; adds.append(b);
      });
      r.append(nm, sc, adds); board.append(r); ui.rows[side] = { n, rec, sc };
    });
    const ctrl = mk('div', 'g-lwctrl');
    const segBox = (label, opts, get, set) => {
      const box = mk('div', 'g-field'); box.append(mk('span', 'g-lwlab', label)); const s = mk('div', 'g-seg');
      const btns = opts.map(([lab, v]) => { const b = mk('button', 'g-btn', lab); b.type = 'button'; b.dataset.v = v; b.onclick = () => { set(v); draw(); }; s.append(b); return b; });
      box.append(s); ctrl.append(box);
      return { btns, sync: () => btns.forEach((b) => b.setAttribute('aria-pressed', String(String(get()) === b.dataset.v))) };
    };
    const sq = segBox('Period', [['Q1', '1'], ['Q2', '2'], ['Q3', '3'], ['Q4', '4'], ['OT', 'OT1'], ['2OT', 'OT2'], ['3OT', 'OT3']], () => L.q,
      (v) => { if (v !== L.q) { L.q = v; L.clock = v.startsWith('OT') ? '4:00' : '8:00'; } });
    const ck = mk('div', 'g-field'); const ckl = mk('label', 'g-lwlab', 'Clock left in period'); ckl.htmlFor = 'lw-clock';
    ui.clock = mk('input', 'g-input g-clock'); ui.clock.id = 'lw-clock'; ui.clock.value = '8:00'; ui.clock.inputMode = 'numeric';
    const ckr = mk('div', 'g-seg'); ckr.append(ui.clock);
    [['Full', null], ['1:00', '1:00'], ['0:00', '0:00']].forEach(([lab, c]) => { const b = mk('button', 'g-btn', lab); b.type = 'button'; b.onclick = () => { L.clock = c || (LWP.isOT() ? '4:00' : '8:00'); ui.clock.value = L.clock; draw(); }; ckr.append(b); });
    ck.append(ckl, ckr); ctrl.append(ck);
    ui.clock.addEventListener('change', () => { L.clock = ui.clock.value.trim(); draw(); });
    const sb = segBox('Ball', [['Away', -1], ['Unknown', 0], ['Home', 1]], () => L.ball, (v) => { L.ball = Number(v); });
    board.append(ctrl);
    const res = mk('div', 'g-panel'); res.setAttribute('aria-live', 'polite');
    const nums = mk('div', 'g-mu');
    const sA = mk('div', 'g-side'); ui.pA = mk('span', 'g-big', '—'); ui.wA = mk('span', 'g-team'); sA.append(ui.wA, ui.pA);
    const sH = mk('div', 'g-side r'); ui.pH = mk('span', 'g-big', '—'); ui.wH = mk('span', 'g-team'); sH.append(ui.wH, ui.pH);
    nums.append(sA, mk('span', 'g-vs', 'win chance'), sH);
    const bar = mk('div', 'g-split'); ui.bA = mk('span'); ui.bH = mk('span'); bar.append(ui.bA, ui.bH);
    const onair = mk('div', 'g-ctrl'); ui.line = mk('p', 'g-onair'); ui.copy = mk('button', 'g-btn', 'Copy line'); ui.copy.type = 'button'; onair.append(ui.line, ui.copy);
    ui.status = mk('p', 'g-note');
    res.append(nums, bar, onair, ui.status);
    ui.copy.onclick = () => {
      const t = ui.line.textContent;
      const fall = () => { const r = document.createRange(); r.selectNodeContents(ui.line); const s = getSelection(); s.removeAllRanges(); s.addRange(r); };
      try { navigator.clipboard.writeText(t).then(() => { ui.copy.textContent = 'Copied'; setTimeout(() => { ui.copy.textContent = 'Copy line'; }, 1500); }).catch(fall); } catch (e) { fall(); }
    };
    const chartP = mk('div', 'g-panel'); const chHead = mk('div', 'g-ctrl'); chHead.style.justifyContent = 'space-between';
    chHead.append(mk('h3', null, 'Win probability through the game'));
    const chBtns = mk('div', 'g-seg'); ui.logB = mk('button', 'g-btn', 'Log this moment'); ui.undo = mk('button', 'g-btn', 'Undo'); ui.clear = mk('button', 'g-btn', 'Clear'); ui.dl = mk('button', 'g-btn', 'Download log'); ui.cp = mk('button', 'g-btn', 'Copy log');
    [ui.logB, ui.undo, ui.clear, ui.dl, ui.cp].forEach((b) => { b.type = 'button'; chBtns.append(b); }); chHead.append(chBtns);
    ui.chart = mk('div', 'g-chart'); ui.logc = mk('p', 'g-note');
    chartP.append(chHead, ui.chart, ui.logc);
    ui.logB.onclick = () => { L.log.push({ t: LWP.elapsedMin(), p: L.p, sa: L.sa, sh: L.sh, secs: LWP.secsLeft(), ot: LWP.isOT() ? 1 : 0, poss: L.ball, q: L.q, clock: L.clock }); draw(); };
    ui.undo.onclick = () => { L.log.pop(); draw(); };
    ui.clear.onclick = () => { L.log = []; draw(); };
    const logCsv = () => {
      const head = 'gender,home,away,neutral,period,clock,secs_left,ot,home_score,away_score,poss,pregame_margin,model_home_wp,home_won';
      const esc = (s) => '"' + String(s).replace(/"/g, '""') + '"';
      return head + '\n' + L.log.map((r) => [G.S.gender, esc(L.h), esc(L.a), L.neutral ? 1 : 0, r.q, r.clock, r.secs, r.ot, r.sh, r.sa, r.poss,
        ui.pg ? ui.pg.m.toFixed(2) : '', r.p != null ? r.p.toFixed(4) : '', ''].join(',')).join('\n') + '\n';
    };
    ui.cp.onclick = () => { try { navigator.clipboard.writeText(logCsv()).then(() => { ui.cp.textContent = 'Copied'; setTimeout(() => { ui.cp.textContent = 'Copy log'; }, 1500); }).catch(() => {}); } catch (e) {} };
    ui.dl.onclick = () => {
      const blob = new Blob([logCsv()], { type: 'text/csv' });
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
      a.download = `booth_${G.S.gender}_${(L.a || '').replace(/\W+/g, '')}_at_${(L.h || '').replace(/\W+/g, '')}_${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.append(a); a.click(); a.remove();
    };
    el.replaceChildren(top, board, res, chartP);
    function draw() {
      const td = G.d('teams'), pd = G.d('params');
      if (td.status !== 'ok' || pd.status !== 'ok') return;
      const Pg = pd.data[0], A = G.teamRow(L.a), H = G.teamRow(L.h); if (!A || !H) { ui.pre.textContent = 'Pick a game.'; return; }
      sq.sync(); sb.sync();
      sb.btns[0].textContent = G.short(L.a); sb.btns[2].textContent = G.short(L.h);
      ui.clock.value = L.clock;
      const pg = LWP.pregame(Pg, A, H, L.neutral); ui.pg = pg;
      const P = LWP.params(Pg, pg.sd);
      ui.rows.A.n.textContent = L.a; ui.rows.H.n.textContent = L.h;
      ui.rows.A.rec.textContent = ` ${A.record} · ${A.bracket}${L.neutral ? '' : ' · away'}`; ui.rows.H.rec.textContent = ` ${H.record} · ${H.bracket}${L.neutral ? '' : ' · home'}`;
      ui.rows.A.sc.textContent = L.sa; ui.rows.H.sc.textContent = L.sh;
      const fav = pg.m >= 0 ? L.h : L.a;
      ui.pre.textContent = `Pregame: ${G.short(fav)} by ${Math.abs(pg.m).toFixed(1)}, ${G.short(fav)} wins ${LWP.pct(Math.max(pg.p, 1 - pg.p))} · projected ${G.short(L.h)} ${pg.eh}, ${G.short(L.a)} ${pg.ea}`;
      const lead = L.sh - L.sa, secs = LWP.secsLeft();
      const atTip = !LWP.isOT() && secs >= 1920 && lead === 0;
      const p = (atTip || !P) ? pg.p : LWP.wp(P, lead, pg.m, secs, L.ball);
      L.p = p;
      ui.pH.textContent = LWP.pct(p); ui.pA.textContent = LWP.pct(1 - p); ui.wA.textContent = G.short(L.a); ui.wH.textContent = G.short(L.h);
      ui.bA.style.width = (100 * (1 - p)) + '%'; ui.bA.style.background = dash.colors[1] || 'var(--cds-chart-muted)';
      ui.bH.style.width = (100 * p) + '%'; ui.bH.style.background = dash.colors[0];
      const leader = p >= 0.5 ? L.h : L.a, lp = Math.max(p, 1 - p);
      const qn = { 1: 'first', 2: 'second', 3: 'third', 4: 'fourth' }[L.q];
      const when = LWP.isOT() ? `with ${L.clock} left in ${L.q === 'OT1' ? 'overtime' : L.q.replace('OT', '') === '2' ? 'double overtime' : 'triple overtime'}` : (atTip ? 'before tip-off' : (secs === 0 ? 'at the end of regulation' : `with ${L.clock} left in the ${qn} quarter`));
      const sc = lead === 0 ? `Tied at ${L.sa}` : `${G.short(lead > 0 ? L.h : L.a)} leads ${Math.max(L.sa, L.sh)}-${Math.min(L.sa, L.sh)}`;
      const pt = LWP.pct(lp);
      ui.line.textContent = `${sc} ${when}. ${G.short(leader)} has ${/^(8|11%|18%)/.test(pt) ? 'an' : 'a'} ${pt} chance to win, according to the WBHF model.`;
      ui.status.textContent = L.ball === 0 ? 'Possession unknown: counted as a jump ball.' : `${G.short(L.ball > 0 ? L.h : L.a)} has the ball.`;
      chart(pg);
    }
    function chart(pg) {
      const W = Math.max(280, ui.chart.clientWidth || 600), H = 230, l = 40, r = 12, t = 12, b = 28;
      const maxT = Math.max(32, ...L.log.map((q) => q.t), LWP.elapsedMin());
      const x = (v) => l + (W - l - r) * Math.min(v, maxT) / maxT, y = (p) => t + (H - t - b) * (1 - p);
      const pts = [{ t: 0, p: pg.p }].concat(L.log.slice().sort((a, c) => a.t - c.t)).concat([{ t: LWP.elapsedMin(), p: L.p, cur: true }]);
      const svg = d3.create('svg').attr('width', '100%').attr('viewBox', `0 0 ${W} ${H}`).attr('role', 'img').attr('aria-label', `Win probability for ${L.h} through the game; now ${LWP.pct(L.p)}`);
      [0, 0.25, 0.5, 0.75, 1].forEach((v) => {
        svg.append('line').attr('x1', l).attr('x2', W - r).attr('y1', y(v)).attr('y2', y(v)).style('stroke', v === 0.5 ? 'var(--cds-chart-reference)' : 'var(--cds-chart-grid)');
        svg.append('text').attr('x', l - 6).attr('y', y(v) + 4).attr('text-anchor', 'end').text(Math.round(v * 100) + '%');
      });
      [[0, 'Tip'], [8, 'Q2'], [16, 'Half'], [24, 'Q4'], [32, 'End']].concat(maxT > 32 ? [[36, 'OT']] : []).forEach(([tt, lab]) => {
        svg.append('line').attr('x1', x(tt)).attr('x2', x(tt)).attr('y1', t).attr('y2', H - b).style('stroke', 'var(--cds-chart-grid)');
        svg.append('text').attr('x', x(tt)).attr('y', H - 8).attr('text-anchor', 'middle').text(lab);
      });
      svg.append('text').attr('x', l + 4).attr('y', t + 12).style('fill', 'var(--color-fg)').text(G.short(L.h) + ' ↑');
      svg.append('text').attr('x', l + 4).attr('y', H - b - 6).style('fill', 'var(--color-fg)').text(G.short(L.a) + ' ↓');
      svg.append('path').attr('d', pts.map((p, i) => `${i ? 'L' : 'M'}${x(p.t).toFixed(1)},${y(p.p).toFixed(1)}`).join(' ')).style('fill', 'none').style('stroke', dash.colors[0]).style('stroke-width', 2.2);
      pts.forEach((p) => svg.append('circle').attr('cx', x(p.t)).attr('cy', y(p.p)).attr('r', p.cur ? 5 : 3.5).style('fill', p.cur ? dash.colors[0] : 'var(--color-panel)').style('stroke', dash.colors[0]).style('stroke-width', 1.5));
      ui.chart.replaceChildren(svg.node());
      ui.logc.textContent = L.log.length ? `${L.log.length} logged moment${L.log.length > 1 ? 's' : ''}. The filled dot is the current state.` : 'Tap "Log this moment" after runs or at quarter breaks to build the game chart.';
    }
    ui.game.addEventListener('change', () => {
      if (ui.game.value === 'custom') { ui.custom.hidden = false; pickCustom(); return; }
      ui.custom.hidden = true; const [a, h, n] = ui.game.value.split('|'); LWP.setGame(a, h, n === '1'); draw();
    });
    function pickCustom() { if (ui.a.value && ui.h.value && ui.a.value !== ui.h.value) { LWP.setGame(ui.a.value, ui.h.value, ui.nt.checked); draw(); } }
    [ui.a, ui.h, ui.nt].forEach((e) => e.addEventListener('change', pickCustom));
    return { ui, draw };
  },
  update(el, made) {
    const { ui, draw } = made, L = LWP.L;
    const gd = G.d('games'), td = G.d('teams');
    if (gd.status === 'ok' && td.status === 'ok' && L.gender !== G.S.gender) {
      L.gender = G.S.gender;
      const fd = d3.utcFormat('%a %-m/%-d');
      const games = gd.data.slice().sort((x, y) => x.date.localeCompare(y.date) || x.home.localeCompare(y.home));
      const dates = [...new Set(games.map((g) => g.date))];
      ui.game.replaceChildren(...dates.map((dd) => {
        const og = document.createElement('optgroup'); og.label = fd(new Date(dd));
        games.filter((g) => g.date === dd).forEach((g) => og.append(new Option(`${g.away} at ${g.home}${String(g.neutral).toLowerCase() === 'true' ? ' (neutral)' : ''}`, `${g.away}|${g.home}|${String(g.neutral).toLowerCase() === 'true' ? 1 : 0}`)));
        return og;
      }), new Option('Custom matchup (any two teams)…', 'custom'));
      const names = td.data.map((t) => t.team).sort((a, b) => a.localeCompare(b));
      [ui.a, ui.h].forEach((s) => s.replaceChildren(...names.map((n) => new Option(n, n))));
      ui.a.value = names.includes('Cass') ? 'Cass' : names[0]; ui.h.value = names.includes('Cartersville') ? 'Cartersville' : names[1];
      const s = games.find((g) => G.FOCUS.includes(g.home) || G.FOCUS.includes(g.away)) || games[0];
      if (s) { const n = String(s.neutral).toLowerCase() === 'true'; LWP.setGame(s.away, s.home, n); ui.game.value = `${s.away}|${s.home}|${n ? 1 : 0}`; ui.custom.hidden = true; }
      else { ui.game.value = 'custom'; ui.custom.hidden = false; LWP.setGame(ui.a.value, ui.h.value, false); }
    }
    draw();
  }
});
