/* Плеер: программа, подборки, одно упражнение. Засчитывает реально прошедшее время по направлениям */
window.PLAYER = (() => {
  const { $, esc, mmss, ic, EX, A, toast } = UI;
  let S = null, iv = 0, lastT = 0, spent = {}, sessDay = null;
  const phase = w => DATA.program.phaseOf(w);
  const programList = (mode, w) => DATA.program.sets[mode === 'e' ? 'EV' : phase(w)];
  const sum = l => l.reduce((a, x) => a + x[1], 0);

  function open(list, title, kind) {
    list = list.filter(x => EX[x[0]]); if (!list.length) return;
    S = { list, title, kind: kind || 'set', i: 0, left: list[0][1], run: false, done: false };
    spent = {}; sessDay = STORE.today(); $('player').hidden = false; document.body.style.overflow = 'hidden'; $('view').inert = $('tabs').inert = true; draw();
    $('p_play') && $('p_play').focus({ preventScroll: true });
  }
  const startProgram = mode => { const w = STORE.curWeek(); open(programList(mode, w), (mode === 'e' ? 'Вечер' : 'Утро') + ' · неделя ' + w, mode); };

  function draw() {
    if (!S) return; const [id, dur] = S.list[S.i], x = EX[id], many = S.list.length > 1;
    if (S.done) { drawDone(); return; }
    const C = 2 * Math.PI * 90;
    $('player').innerHTML =
      '<div class="top"><button class="ib" data-a="pClose" aria-label="Закрыть">' + ic('x') + '</button><span>' + esc(S.title) + '</span><button class="ib' + (STORE.pref('coach') ? ' on' : '') + '" data-a="pCoach" aria-label="Голос тренера" aria-pressed="' + !!STORE.pref('coach') + '"' + (SND.canSay() ? '' : ' hidden') + '>' + ic('sound') + '</button><span class="ib"' + (SND.canSay() ? ' hidden' : '') + '></span></div>' +
      (many ? '<div class="segs" aria-hidden="true">' + S.list.map((_, k) => '<i class="' + (k < S.i ? 'd' : k === S.i ? 'n' : '') + '"></i>').join('') + '</div>' : '') +
      '<div class="pbody"><span class="lamp" id="p_lamp">В эфире</span><h2>' + esc(x.n) + '</h2>' +
      '<div class="clock"><svg viewBox="0 0 196 196" aria-hidden="true"><circle cx="98" cy="98" r="90"/><circle id="p_arc" cx="98" cy="98" r="90" stroke-dasharray="' + C + '" stroke-dashoffset="' + C * (1 - S.left / dur) + '"/></svg><b id="p_t">' + mmss(S.left) + '</b></div>' +
      TOOLS.html(x, 'p') +
      '<ol class="steps">' + x.steps.map((s, k) => '<li><i>' + (k + 1) + '</i><span>' + esc(s) + '</span></li>').join('') + '</ol>' +
      SCR.visual(x) +
      (x.care ? '<p class="sm" style="color:#ffb4a8">' + esc(x.care) + '</p>' : '') +
      (many && S.list[S.i + 1] ? '<p class="sm c" style="color:#c9a7a3">Дальше: ' + esc(EX[S.list[S.i + 1][0]].n) + '</p>' : '') + '</div>' +
      '<div class="pctl"><button class="btn" data-a="pPrev" aria-label="Предыдущее"' + (S.i ? '' : ' disabled') + '>' + ic('back') + '</button><button class="btn pri" id="p_play" data-a="pPlay"></button><button class="btn" data-a="pNext" aria-label="' + (S.i < S.list.length - 1 ? 'Следующее' : 'Закончить') + '">' + ic(S.i < S.list.length - 1 ? 'next' : 'check') + '</button></div>';
    TOOLS.mount(x, 'p'); state();
  }
  function state() {
    if (!S || S.done) return; const b = $('p_play'); if (!b) return; const dur = S.list[S.i][1];
    b.innerHTML = ic(S.run ? 'pause' : 'play') + (S.run ? 'Пауза' : S.left < dur ? 'Продолжить' : 'Старт'); $('p_lamp').classList.toggle('on', S.run);
  }
  function paint() { const dur = S.list[S.i][1]; $('p_t').textContent = mmss(S.left); $('p_arc').style.strokeDashoffset = 2 * Math.PI * 90 * (1 - Math.max(0, S.left) / dur); }
  function tick() {
    const now = Date.now(), dt = Math.min(2, (now - lastT) / 1000); lastT = now; S.left -= dt;
    const d = EX[S.list[S.i][0]].dir; spent[d] = (spent[d] || 0) + dt;
    if (S.left <= 0) { SND.ding(); step(1, true); return; }
    paint();
  }
  function play() { if (!S || S.run) return; SND.ctx(); S.run = true; lastT = Date.now(); iv = setInterval(tick, 250); UI.awake(true); state(); TOOLS.onPlay('p'); coach(); }
  function pause() { if (!S) return; S.run = false; clearInterval(iv); iv = 0; UI.awake(false); SND.hush(); state(); }
  function coach() { if (STORE.pref('coach') && SND.canSay()) { const x = EX[S.list[S.i][0]]; SND.say(x.n + '. ' + x.steps.join(' ')); } }
  function step(d, auto) {
    TOOLS.stop(); SND.hush(); const n = S.i + d;
    if (n >= S.list.length) { finish(); return; }
    S.i = Math.max(0, n); S.left = S.list[S.i][1]; lastT = Date.now(); draw(); if (S.run) { TOOLS.onPlay('p'); coach(); }
  }
  function commit() { const t = Object.entries(spent); spent = {}; t.forEach(([d, s]) => STORE.addSec(d, s, sessDay)); return t.reduce((a, x) => a + x[1], 0); }
  function finish() {
    const wasFull = Object.values(spent).reduce((a, b) => a + b, 0) >= sum(S.list) * .5;
    clearInterval(iv); iv = 0; S.run = false; UI.awake(false); TOOLS.stop(); const s = commit();
    if (wasFull && (S.kind === 'm' || S.kind === 'e')) STORE.saveDay(sessDay, { [S.kind]: true });
    S.done = true; S.spent = s; S.full = wasFull; SND.fin(); draw();
  }
  function drawDone() {
    const st = STORE.stats(), n = STORE.DIRS.filter(d => (STORE.day().t || {})[d]).length;
    $('player').innerHTML = '<div class="top"><button class="ib" data-a="pClose" aria-label="Закрыть">' + ic('x') + '</button><span>' + esc(S.title) + '</span><span class="ib"></span></div>' +
      '<div class="pbody" style="justify-content:center"><span class="lamp on">Снято</span><h2 style="font-size:40px">' + (S.full ? 'Занятие засчитано' : 'Занятие закончено') + '</h2><p class="c" style="font-size:19px">' + (S.spent < 60 ? Math.round(S.spent) + ' секунд практики' : Math.round(S.spent / 60) + ' ' + UI.plural(Math.round(S.spent / 60), ['минута', 'минуты', 'минут']) + ' практики') + '. Сегодня закрыто направлений: ' + n + ' из 5.</p><p class="c mut" style="color:#d8b3ad">Серия: ' + st.streak + ' ' + UI.plural(st.streak, ['день', 'дня', 'дней']) + ' подряд.</p>' +
      (!S.full && (S.kind === 'm' || S.kind === 'e') ? '<p class="c sm" style="color:#d8b3ad">Сессия отмечается в плане, когда пройдена хотя бы половина времени.</p>' : '') + '</div>' +
      '<div class="pctl" style="grid-template-columns:1fr"><button class="btn pri" data-a="pClose">Готово</button></div>';
  }
  function close() {
    if (!S) return; clearInterval(iv); iv = 0; TOOLS.stop(); SND.hush(); UI.awake(false); if (!S.done) { const s = commit(); if (s >= 30) toast('Сохранил: ' + UI.mins(Math.round(s)) + ' практики.'); }
    S = null; $('player').hidden = true; $('player').innerHTML = ''; document.body.style.overflow = ''; $('view').inert = $('tabs').inert = false; UI.refresh();
  }
  A.pClose = close; A.pPlay = () => S && (S.run ? pause() : play()); A.pNext = () => S && step(1); A.pPrev = () => S && step(-1);
  A.pCoach = (_, b) => { const v = !STORE.pref('coach'); STORE.pref('coach', v); b.classList.toggle('on', v); b.setAttribute('aria-pressed', v); if (v) coach(); else SND.hush(); toast(v ? 'Голос тренера включён' : 'Голос тренера выключен'); };
  A.session = m => startProgram(m);
  A.start1 = id => { const x = EX[id]; if (x) open([[id, x.s]], DATA.dirs[x.dir].n, 'one'); };
  A.startSet = id => { const s = (DATA.sets || []).find(x => x.id === id); if (s) open(s.items.filter(i => EX[i]).map(i => [i, EX[i].s]), s.n, 'set'); };
  document.addEventListener('visibilitychange', () => { if (document.hidden && S && S.run) { pause(); } if (document.hidden && S && !S.done) commit(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && S && $('tp').hidden) close(); });
  return { open, startProgram, programList, sum, isOpen: () => !!S };
})();

/* Инструменты упражнений. px — префикс id, чтобы плеер и карточка не мешали друг другу */
window.TOOLS = (() => {
  const { $, esc, dec, A, ic } = UI; let pT = null, swT = 0, swI = 0, swV = 0, curX = null, reps = 0, words = null;
  const W = () => { const g = Object.values(DATA.improv.words); return UI.pick(UI.pick(g).w); };
  function html(x, px) {
    const t = x.tool; if (!t) return ''; let h = '';
    if (t.t === 'pacer') h = '<div class="pacer"><i id="' + px + '_pac"></i><b id="' + px + '_pl">Дыши<small>за кругом</small></b></div><button class="btn wide" data-a="tPacer:' + px + '" id="' + px + '_pg">' + ic('play') + 'Запустить ритм ' + [t.in, t.hold, t.out, t.hold2].filter((v, i) => v || i === 0 || i === 2).map(v => dec(v)).join('–') + '</button>';
    if (t.t === 'sw') h = (t.notes || []).map(n => '<button class="btn" data-a="tNote:' + n + '">' + ic('sound') + 'Нота ' + SND.NN[n] + '</button>').join('') + '<output class="big" id="' + px + '_sw">0,0 с</output><button class="btn pri" data-a="tSw:' + px + '" id="' + px + '_sg">Замер</button>' + (t.f ? '<button class="btn" data-a="tSave:' + px + '" id="' + px + '_sv" hidden>В самопроверку</button>' : '');
    if (t.t === 'notes') h = t.notes.map(n => '<button class="btn sq" data-a="tNote:' + n + '">' + SND.NN[n] + '</button>').join('') + '<button class="btn pri" data-a="tSeq">' + ic('play') + 'Все по очереди</button>';
    if (t.t === 'up' || t.t === 'down' || t.t === 'siren' || t.t === 'ladder') h = '<button class="btn pri wide" data-a="tGlide:' + t.t + '">' + ic('sound') + { up: 'Ведущий тон вверх', down: 'Ведущий тон вниз', siren: 'Сирена за тоном', ladder: 'Сыграть лестницу' }[t.t] + '</button>';
    if (t.t === 'metro') h = '<label class="rng">Темп<input type="range" id="' + px + '_bpm" min="50" max="200" step="5" value="' + (t.bpm || 80) + '" aria-label="Темп метронома"><output id="' + px + '_bo">' + (t.bpm || 80) + '</output></label><button class="btn pri wide" data-a="tMetro:' + px + '" id="' + px + '_mg">' + ic('play') + 'Метроном</button>';
    if (t.t === 'reps') h = '<button class="btn pri wide" style="min-height:76px;font-size:20px" data-a="tRep:' + px + '" id="' + px + '_rp">Повтор 0 из ' + t.n + '</button>' + (t.hold ? '<p class="sm mut">Каждый держи ' + t.hold + ' ' + UI.plural(t.hold, ['секунду', 'секунды', 'секунд']) + '</p>' : '');
    if (t.t === 'tp') h = '<button class="btn pri" data-a="tp:ru">Суфлёр: русский</button><button class="btn" data-a="tp:uk">Українська</button><button class="btn" data-a="tp:en">English</button>';
    if (t.t === 'tw') h = '<div class="c" style="width:100%"><p class="os" id="' + px + '_tw" style="font-size:23px;line-height:1.3;margin-bottom:12px"></p><button class="btn" data-a="tTw:' + px + '">' + ic('shuffle') + 'Другая</button></div>';
    if (t.t === 'stress') h = '<div class="c" style="width:100%"><p class="os" id="' + px + '_st" style="font-size:31px;margin-bottom:12px"></p><button class="btn" data-a="tSt:' + px + '">' + ic('shuffle') + 'Следующее слово</button></div>';
    if (t.t === 'word') h = '<div class="c" style="width:100%"><p class="os" id="' + px + '_wd" style="font-size:38px;margin-bottom:12px"></p><button class="btn" data-a="tWord:' + px + '">' + ic('shuffle') + 'Другое слово</button></div>';
    if (t.t === 'rec') h = '<button class="btn pri wide" data-a="goRec">' + ic('rec') + 'Открыть запись</button>';
    return h ? '<div class="tool">' + h + '</div>' : '';
  }
  const accent = w => esc(w).replace(/[АЕЁИОУЫЭЮЯІЇЄ]/g, m => m.toLowerCase() + '\u0301').replace(/ё\u0301/g, 'ё');
  function mount(x, px) { curX = x; reps = 0; const t = x.tool && x.tool.t; if (t === 'tw') A.tTw(px); if (t === 'stress') A.tSt(px); if (t === 'word') A.tWord(px); }
  function onPlay(px) { if (curX && curX.tool && curX.tool.t === 'pacer' && !pT) A.tPacer(px); }
  function stop() { clearTimeout(pT); pT = null; clearInterval(swI); swI = 0; swT = 0; SND.metroStop(); SND.quiet(); }
  A.tPacer = px => {
    const el = $(px + '_pac'), lb = $(px + '_pl'), g = $(px + '_pg'); if (!el) return;
    if (pT) { clearTimeout(pT); pT = null; el.style.transitionDuration = '.6s'; el.style.transform = 'scale(.45)'; lb.innerHTML = 'Дыши<small>за кругом</small>'; g.innerHTML = ic('play') + 'Запустить ритм'; return; }
    const t = curX.tool, ph = [['Вдох', t.in, 1, 440], ['Пауза', t.hold, 1, 0], ['Выдох', t.out, .45, 330], ['Пауза', t.hold2, .45, 0]].filter(p => p[1] > 0); let k = 0; g.innerHTML = ic('stop') + 'Остановить ритм'; SND.ctx();
    const run = () => {
      const [n, s, sc, f] = ph[k % ph.length]; k++; el.style.transitionDuration = s + 's'; el.style.transform = 'scale(' + sc + ')'; if (f) SND.tone(f, .16, .07);
      let left = Math.ceil(s); const end = Date.now() + s * 1000;
      const cnt = () => { if (!document.body.contains(lb)) { pT = null; return; } const r = (end - Date.now()) / 1000; if (r <= .03) { run(); return; } left = Math.ceil(r); lb.innerHTML = n + '<small>' + left + '</small>'; pT = setTimeout(cnt, Math.max(30, (r - (left - 1)) * 1000)); }; cnt();
    }; pT = 1; run();
  };
  A.tNote = n => SND.note(n); A.tSeq = () => SND.notes(curX.tool.notes); A.tGlide = k => SND[k]();
  A.tSw = px => {
    const o = $(px + '_sw'), g = $(px + '_sg'), sv = $(px + '_sv');
    if (!swT) { swT = performance.now(); g.textContent = 'Стоп'; if (sv) sv.hidden = true; swI = setInterval(() => { o.textContent = dec((performance.now() - swT) / 1000) + ' с'; }, 100); }
    else { clearInterval(swI); swV = +((performance.now() - swT) / 1000).toFixed(1); swT = 0; o.textContent = dec(swV) + ' с'; g.textContent = 'Ещё замер'; if (sv) { sv.hidden = false; sv.disabled = false; sv.textContent = 'В самопроверку'; } }
  };
  A.tSave = px => { const f = curX.tool.f, w = STORE.curWeek(), old = +(STORE.data.weeks[w] || {})[f] || 0, b = $(px + '_sv'); if (!STORE.st.loaded) { UI.toast('Прогресс ещё загружается. Попробуй через пару секунд.'); return; } if (swV > old) { STORE.saveWeek(w, { [f]: swV }); b.textContent = 'Записано: ' + dec(swV) + ' с'; } else b.textContent = 'Рекорд недели: ' + dec(old) + ' с'; b.disabled = true; };
  A.tMetro = px => { const g = $(px + '_mg'); if (SND.metroOn()) { SND.metroStop(); g.innerHTML = ic('play') + 'Метроном'; return; } if (SND.metro(() => +(($(px + '_bpm') || {}).value || 80), 3)) g.innerHTML = ic('stop') + 'Остановить'; };
  A.tRep = px => { const n = curX.tool.n; reps = reps >= n ? 0 : reps + 1; $(px + '_rp').textContent = reps >= n ? 'Готово: ' + n + ' из ' + n : 'Повтор ' + reps + ' из ' + n; if (reps >= n) SND.fin(); else SND.tick(); };
  A.tTw = px => { const el = $(px + '_tw'); if (el) el.textContent = UI.draw('tw', DATA.tw.ru).t; };
  A.tSt = px => { const el = $(px + '_st'); if (el) el.innerHTML = accent(UI.draw('st', DATA.stress.ru)); };
  A.tWord = px => { const el = $(px + '_wd'); if (el) el.textContent = W(); };
  A.goRec = () => { if (PLAYER.isOpen()) A.pClose(); UI.tab('rec'); };
  document.addEventListener('input', e => { const m = /^(\w+)_bpm$/.exec(e.target.id || ''); if (m) $(m[1] + '_bo').textContent = e.target.value; });
  return { html, mount, stop, onPlay, accent, randomWord: W };
})();
