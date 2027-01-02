/* Ядро интерфейса: помощники, значки, навигация по хешу, действия по data-a="имя:аргумент" */
window.UI = (() => {
  const $ = i => document.getElementById(i);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const mmss = s => { s = Math.max(0, Math.ceil(s)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
  const plural = (n, f) => { const a = n % 10, b = n % 100; return f[a === 1 && b !== 11 ? 0 : a >= 2 && a <= 4 && (b < 10 || b >= 20) ? 1 : 2]; };
  const mins = s => { const m = Math.max(1, Math.round(s / 60)); return s < 60 ? s + ' с' : m + ' мин'; };
  const dec = (v, n = 1) => String(Number((+v).toFixed(n))).replace('.', ',');
  const words = t => String(t).split(/\s+/).filter(w => /[\p{L}\p{N}]/u.test(w)).length;
  const pick = a => a[Math.floor(Math.random() * a.length)];
  const shuffle = a => { a = a.slice(); for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
  /* случайный элемент без повторов, пока не пройдёт весь список */
  const bags = {};
  const draw = (key, arr) => { if (!bags[key] || !bags[key].length || bags[key].src !== arr.length) { bags[key] = shuffle(arr); bags[key].src = arr.length; } return bags[key].pop(); };

  const P = {
    today: '<path d="M4 11.5 12 5l8 6.5V19a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 19z"/><path d="M9.5 20.5v-6h5v6"/>',
    practice: '<path d="M5 8v8M8 6v12M16 6v12M19 8v8M8 12h8M2.5 10.5v3M21.5 10.5v3"/>',
    improv: '<rect x="4" y="6.5" width="10.5" height="14" rx="2.2" transform="rotate(-9 9 13)"/><path d="M13.5 4.6l4.7.9a2 2 0 0 1 1.6 2.4l-2 9.8"/>',
    rec: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3M9 21h6"/>',
    progress: '<path d="M4 20V11M10 20V5M16 20v-6M21 20H3"/>',
    back: '<path d="M15 5l-7 7 7 7"/>', next: '<path d="M9 5l7 7-7 7"/>', x: '<path d="M6 6l12 12M18 6L6 18"/>',
    play: '<path d="M8 5.5v13l10.5-6.5z" fill="currentColor"/>', pause: '<path d="M8 5.5v13M16 5.5v13" stroke-width="3.4"/>', stop: '<rect x="6.5" y="6.5" width="11" height="11" rx="2" fill="currentColor"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5" stroke-width="2.8"/>', star: '<path d="M12 4l2.4 5 5.6.7-4.1 3.8 1.1 5.5-5-2.8-5 2.8 1.1-5.5L4 9.700l5.600-.700z"/>',
    shuffle: '<path d="M4 7h3.500l9 10H20M4 17h3.500l2.700-3M13.700 10l2.800-3H20M17.500 4.500L20 7l-2.500 2.500M17.500 14.500L20 17l-2.500 2.500"/>',
    sound: '<path d="M4 10v4h3.500l4.500 4V6L7.500 10z"/><path d="M15.500 9a4.500 4.500 0 0 1 0 6M18 6.500a8 8 0 0 1 0 11"/>', bulb: '<path d="M9 17.500c0-2-3-3.500-3-7.500a6 6 0 0 1 12 0c0 4-3 5.500-3 7.500zM10 20.500h4"/>',
    gear: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>', text: '<path d="M5 6h14M5 10h14M5 14h14M5 18h8"/>', tongue: '<path d="M4 9c3-3 13-3 16 0-1 6-4 9-8 9S5 15 4 9z"/><path d="M9 14c0 5 6 5 6 0"/>',
    accent: '<path d="M6 20l5-12h2l5 12M8 16h8M13 5l3-3"/>', mirror: '<rect x="5" y="3" width="14" height="18" rx="7"/><path d="M12 7v10M9 11h6"/>', chat: '<path d="M4 6.500A2.500 2.500 0 0 1 6.500 4h11A2.500 2.500 0 0 1 20 6.500v7a2.500 2.500 0 0 1-2.500 2.500H11l-5 4v-4A2 2 0 0 1 4 14z"/>',
    heart: '<path d="M12 20S4 15 4 9.500A4.300 4.300 0 0 1 12 7a4.300 4.300 0 0 1 8 2.500C20 15 12 20 12 20z"/>', calendar: '<rect x="4" y="5" width="16" height="15" rx="2.500"/><path d="M4 10h16M8.500 3v4M15.500 3v4"/>', share: '<path d="M12 15V3.500M8 7l4-3.500L16 7M6.500 11H5v9.500h14V11h-1.500"/>', del: '<path d="M5 7h14M10 7V4.500h4V7M7 7l1 13h8l1-13"/>', up: '<path d="M12 20V8M7 12l5-5 5 5M5 4h14"/>', copy: '<rect x="8" y="8" width="12" height="12" rx="2.500"/><path d="M5 15.500V6.500A2.500 2.500 0 0 1 7.500 4h8"/>', search: '<circle cx="11" cy="11" r="6.500"/><path d="M16 16l4.500 4.500"/>', cam: '<path d="M4 8.500A1.500 1.500 0 0 1 5.500 7H8l1.500-2.500h5L16 7h2.500A1.500 1.500 0 0 1 20 8.500v9a1.500 1.500 0 0 1-1.500 1.500h-13A1.500 1.500 0 0 1 4 17.500z"/><circle cx="12" cy="13" r="3.500"/>'
  };
  const ic = n => '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (P[n] || '') + '</svg>';

  const A = {};   // действия
  const V = {};   // экраны: имя → {tab, html(arg), mount(arg), leave()}
  const TABS = [['today', 'Сегодня'], ['practice', 'Практика'], ['improv', 'Импровизация'], ['rec', 'Запись'], ['progress', 'Прогресс']];

  /* ---------- навигация ---------- */
  let cur = null, curArg = null, stack = [], scrolls = {}, busyNav = false;
  const parse = h => { h = decodeURIComponent(String(h || '').replace(/^#/, '')); if (V[h]) return [h, null]; const i = h.indexOf('-'); if (i > 0) { const n = h.slice(0, i) + '-'; if (V[n]) return [n, h.slice(i + 1)]; } return ['today', null]; };
  const key = () => cur === null ? '' : (curArg === null ? cur : cur + curArg);
  function render(h, keepScroll) {
    const [n, a] = parse(h), v = V[n];
    if (cur !== null) { if (V[cur].leave) try { V[cur].leave(); } catch (e) { console.error(e); } }
    SND.quiet(); SND.metroStop(); SND.hush();
    cur = n; curArg = a;
    let html; try { html = v.html(a); } catch (e) { console.error(e); html = null; }
    if (html == null) { cur = 'today'; curArg = null; html = V.today.html(); }
    $('view').innerHTML = html; const t = V[cur].tab || 'practice';
    $('tabs').innerHTML = TABS.map(([id, l]) => '<button data-a="tab:' + id + '"' + (id === t ? ' aria-current="page"' : '') + '>' + ic(id) + '<span>' + l + '</span></button>').join('');
    if (V[cur].mount) try { V[cur].mount(curArg); } catch (e) { console.error(e); }
    scrollTo(0, keepScroll ? (scrolls[key()] || 0) : 0);
  }
  function go(h) { if (key() === h) return; scrolls[key()] = scrollY; stack.push(key()); if (stack.length > 60) stack.shift(); set(h); render(h); }
  function set(h) { busyNav = true; try { if (location.hash !== '#' + h) location.hash = h; } catch (e) { } setTimeout(() => { busyNav = false; }, 60); }
  function back() { const p = stack.pop() || V[cur].tab || 'today'; scrolls[key()] = 0; set(p); render(p, true); }
  function tab(h) { if (key() === h) { scrollTo({ top: 0, behavior: 'smooth' }); return; } stack = []; set(h); render(h); }
  /* перерисовать текущий экран, не сдвигая прокрутку */
  function refresh() { const y = scrollY, el = $('view'), v = V[cur]; if (!v) return; const h = v.html(curArg); if (h != null) { el.style.setProperty('--noanim', 1); el.classList.add('still'); el.innerHTML = h; if (v.mount) v.mount(curArg); scrollTo(0, y); setTimeout(() => el.classList.remove('still'), 50); } }
  addEventListener('hashchange', () => { if (busyNav) return; const h = location.hash.slice(1) || 'today'; if (h === key()) return; if (stack[stack.length - 1] === h) stack.pop(); render(h, true); });

  document.addEventListener('click', e => {
    const b = e.target.closest('[data-a]'); if (!b || b.disabled) return;
    const s = b.dataset.a, i = s.indexOf(':'), n = i < 0 ? s : s.slice(0, i), a = i < 0 ? '' : s.slice(i + 1);
    if (A[n]) { if (b.tagName !== 'A' && b.tagName !== 'INPUT') e.preventDefault(); A[n](a, b, e); }
  });
  A.go = go; A.tab = tab; A.back = back;

  /* ---------- мелочи ---------- */
  let tt; function toast(s, ms = 3200) { const t = $('toast'); t.textContent = s; t.classList.add('on'); clearTimeout(tt); tt = setTimeout(() => t.classList.remove('on'), ms); }
  async function copy(s, okMsg = 'Скопировано') { try { await navigator.clipboard.writeText(s); toast(okMsg); return true; } catch (e) { const t = document.createElement('textarea'); t.value = s; t.style.cssText = 'position:fixed;opacity:0'; document.body.append(t); t.select(); let ok = false; try { ok = document.execCommand('copy'); } catch (x) { } t.remove(); toast(ok ? okMsg : 'Не получилось скопировать: выдели текст вручную.'); return ok; } }
  const bar = (title, extra = '') => '<div class="bar"><button class="ib" data-a="back" aria-label="Назад">' + ic('back') + '</button><b>' + esc(title) + '</b>' + (extra || '<span class="ib"></span>') + '</div>';
  const backBtn = '<button class="ib" data-a="back" aria-label="Назад">' + ic('back') + '</button>';
  const seg = (act, items, val, label) => '<div class="seg" role="group" aria-label="' + esc(label || '') + '">' + items.map(([v, n]) => '<button data-a="' + act + ':' + esc(v) + '" aria-pressed="' + (String(v) === String(val)) + '">' + esc(n) + '</button>').join('') + '</div>';
  const press = (el, sel) => { (el.closest(sel || '.seg') || el.parentNode).querySelectorAll('[aria-pressed]').forEach(x => x.setAttribute('aria-pressed', String(x === el))); };

  /* ---------- все упражнения ---------- */
  const EX = {}; let list = [];
  function index() { list = [...(DATA.core || []), ...(DATA.body || []), ...(DATA.talk || [])]; list.forEach(x => { EX[x.id] = x; }); }
  const byDir = d => list.filter(x => x.dir === d);

  /* экран не гаснет во время занятия */
  let wl = null; async function awake(on) { try { if (on && navigator.wakeLock) { wl = wl || await navigator.wakeLock.request('screen'); wl.addEventListener('release', () => { wl = null; }); } else if (!on && wl) { await wl.release(); wl = null; } } catch (e) { wl = null; } }

  return { $, esc, mmss, mins, plural, dec, words, pick, shuffle, draw, ic, A, V, go, back, tab, render, refresh, key, toast, copy, bar, backBtn, seg, press, EX, index, byDir, all: () => list, awake, inClaude: !!window.claude, route: () => [cur, curArg], stackState: () => stack.slice(), setStack: s => { stack = s; } };
})();
