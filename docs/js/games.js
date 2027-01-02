/* Импровизация: 10 игр на одном движке */
window.GAMES = (() => {
  const { $, esc, mmss, ic, A, V, draw, dec, plural, seg, press } = UI, I = () => DATA.improv, P = (k, d) => { const v = STORE.pref(k); return v === undefined ? d : v; };
  let G = null, iv = 0, last = 0;

  /* ---------- слова ---------- */
  const pools = () => [['all', 'Все'], ...Object.entries(I().words).map(([k, v]) => [k, v.n]), ['uk', 'Українські'], ['en', 'English']];
  const pool = c => c === 'uk' ? I().wordsUk : c === 'en' ? I().wordsEn : c === 'all' || !I().words[c] ? Object.values(I().words).flatMap(g => g.w) : I().words[c].w;
  const word = c => draw('w_' + c, pool(c));
  const lang = () => G && G.id === 'word' && ['uk', 'en'].includes(P('gcat', 'all')) ? P('gcat') : 'ru';
  const stem = w => w.toLowerCase().replace(/ё/g, 'е').slice(0, Math.max(3, w.length - 2));

  const card = (w, sub, md) => '<div class="word pop"><b' + (md || String(w).length > 16 ? ' class="md"' : '') + '>' + esc(w) + '</b>' + (sub ? '<small>' + esc(sub) + '</small>' : '') + '</div>';
  const arc = (items, k) => '<div class="arc" style="--n:' + items.length + '">' + items.map((n, i) => '<div class="' + (i === k ? 'n' : i < k ? 'd' : '') + '">' + esc(n) + '</div>').join('') + '</div>';
  const sayBox = (t, b) => '<div class="say">' + (b ? '<b>' + esc(b) + '</b> ' : '') + esc(t) + '</div>';
  const at = (fr, e) => { let k = 0; for (let i = 0; i < fr.length; i++) if (e >= fr[i]) k = i; return k; };

  const K = {
    word: { dur: [30, 60, 120], deal: 'Другое слово', chips: 1,
      new: d => { d.w = word(P('gcat', 'all')); d.a = null; }, card: d => card(d.w),
      hint: d => d.a ? sayBox(d.a) : '', extra: '<button class="btn" data-a="gAngle">' + ic('bulb') + 'Подсказка</button>' },
    story: { dur: [60, 120, 180], deal: 'Другие слова',
      new: d => { const n = +P('gn', 5); if (P('gsrc', 'set') === 'set') { const s = draw('st', I().storySets); d.g = s.genre; d.f = s.first; d.ws = s.w.slice(0, n); } else { d.g = 'Случайные слова'; d.f = ''; d.ws = [...Array(n)].map(() => word('all')); } d.on = {}; d.tw = null; },
      card: d => '<p class="c mut">' + esc(d.g) + '</p><div class="wds">' + d.ws.map((w, i) => '<button class="wd" data-a="gWd:' + i + '" aria-pressed="' + !!d.on[i] + '">' + esc(w) + '</button>').join('') + '</div>' + (d.f ? sayBox(d.f, 'Начни так:') : ''),
      hint: (d, e, T) => { const k = Math.min(4, Math.floor(e / T * 5)); return arc(I().arc.map(a => a.n), k) + sayBox(d.tw || I().arc[k].t, d.tw ? 'Поворот:' : ''); },
      extra: '<button class="btn" data-a="gTwist">' + ic('shuffle') + 'Поворот</button>',
      set: () => seg('gN', [[3, '3 слова'], [5, '5 слов'], [7, '7 слов']], P('gn', 5), 'Сколько слов') + seg('gSrc', [['set', 'С началом'], ['rnd', 'Случайные']], P('gsrc', 'set'), 'Откуда слова') },
    surprise: { dur: [60, 96, 180], deal: 'Сначала',
      new: d => { d.ws = [word('all')]; }, card: d => card(d.ws[d.ws.length - 1], d.ws.length > 1 ? 'Было: ' + d.ws.slice(0, -1).slice(-4).join(', ') : 'Первое слово. Дальше — каждые 12 секунд'),
      tick: (d, e) => { if (Math.floor(e / 12) + 1 > d.ws.length) { d.ws.push(word('all')); SND.tick(); return true; } }, hint: d => sayBox('Свяжи с тем, что уже рассказал. ' + 'Слов: ' + d.ws.length) },
    prep: { dur: [30, 60, 90], deal: 'Другой вопрос', new: d => { d.q = draw('q', I().questions); }, card: d => card(d.q, '', 1),
      hint: (d, e, T) => { const k = at([0, .15, .35, .8], e / T); return arc(['Тезис', 'Почему', 'Пример', 'Вывод'], k) + sayBox(['Ответь одной фразой.', 'Одна причина: «потому что…».', 'Случай из жизни: место, человек, деталь.', 'Повтори тезис другими словами и остановись.'][k]); } },
    thesis: { dur: [60, 90, 120], deal: 'Другой тезис', new: d => { d.q = draw('th', I().theses); }, card: d => card(d.q, 'Защищай всерьёз', 1),
      hint: (d, e, T) => { const k = at([0, .2, .4, .6, .82], e / T); return arc(['Польза', 'Чувства', 'Без этого', 'Возражение', 'Призыв'], k) + sayBox(['Чем это полезно?', 'Что человек почувствует?', 'Что будет, если этого не сделать?', 'Что скажут против? Ответь спокойно.', 'Что слушателю сделать сегодня?'][k]); } },
    sell: { dur: [30, 60, 90], deal: 'Другая вещь', new: d => { d.q = draw('se', I().sell); }, card: d => card(d.q, 'Продай это'),
      hint: (d, e, T) => { const k = at([0, .25, .6, .85], e / T); return arc(['Вопрос', 'Сцена', 'Недостаток', 'Сделка'], k) + sayBox(['Спроси о жизни покупателя.', '«Представь: ты приходишь домой…»', 'Назови минус сам и преврати его в плюс.', 'Цена, предложение, молчание.'][k]); } },
    scene: { dur: [60, 90, 120], deal: 'Другая сцена', new: d => { d.q = draw('sc', I().scenes); const r = d.q.who.replace(/^Двое:\s*/, '').split(/ и /); d.r = r.length === 2 ? r : ['первый', 'второй']; },
      card: d => '<div class="word pop" style="min-height:170px"><small>' + esc(d.q.where) + '</small><b class="md">' + esc(d.q.prob) + '</b></div>',
      hint: (d, e) => { const k = Math.floor(e / 10) % 2; return arc(d.r, k) + sayBox('Сейчас говорит ' + d.r[k] + '. Прими сказанное и добавь своё: «да, и…».'); }, tick: (d, e) => { const k = Math.floor(e / 10); if (k !== d.k) { d.k = k; if (k) SND.tick(); } } },
    emotion: { dur: [60, 120], deal: 'Другая фраза', new: d => { d.q = draw('ph', I().phrases); d.e = draw('em', I().emotions); d.k = 0; }, card: d => '<div class="word pop"><small>Скажи так, как будто это</small><b>' + esc(d.e.n) + '</b><small>«' + esc(d.q) + '»</small></div>',
      tick: (d, e) => { const k = Math.floor(e / 12); if (k !== d.k) { d.k = k; d.e = draw('em', I().emotions); SND.tick(); return true; } }, hint: d => sayBox(d.e.t), extra: '<button class="btn" data-a="gEmo">' + ic('next') + 'Другая эмоция</button>' },
    chain: { dur: [30, 60, 120], deal: 'Другое слово', new: d => { d.w = word('all'); }, card: d => card(d.w, 'Слово на каждый второй удар'), hint: () => sayBox('Сбился — назови любое слово и продолжай.'),
      start: () => SND.metro(() => +P('gbpm', 60), 2), set: () => '<label class="rng">Темп<input type="range" id="g_bpm" min="40" max="140" step="5" value="' + P('gbpm', 60) + '"><output id="g_bo">' + P('gbpm', 60) + '</output></label>' },
    clean: { dur: [30, 60, 120], deal: 'Другая тема', new: d => { d.q = draw('q', I().questions); d.n = 0; }, card: d => card(d.q, '', 1),
      hint: d => '<div class="say" style="display:flex;align-items:center;gap:14px"><span style="flex:1">' + (G.sr ? 'Считаю сам по распознанной речи, примерно' : 'Проскочил паразит — нажми на число') + '</span><button class="btn sq big" style="background:#fffaf8;color:#2a0d13;min-width:72px" data-a="gBad" aria-label="Слов-паразитов: ' + d.n + '. Добавить">' + d.n + '</button></div>' }
  };

  /* ---------- слова-паразиты ---------- */
  const reCache = {};
  const fillRe = l => reCache[l] || (reCache[l] = new RegExp('(^|[^\\p{L}-])(' + I().fillers[l].map(f => f.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\s+/g, '\\s+')).join('|') + ')(?=$|[^\\p{L}-])', 'giu'));
  function fillers(t, l = 'ru') { let n = 0; const by = {}; const html = esc(t).replace(fillRe(l), (m, a, f) => { n++; const k = f.toLowerCase(); by[k] = (by[k] || 0) + 1; return a + '<mark>' + f + '</mark>'; }); return { n, by, html }; }

  /* ---------- экран игры ---------- */
  const info = id => I().games.find(g => g.id === id);
  const durs = () => P('gs', {}) || {};
  function fresh(id, keep) { const k = K[id], g = info(id); G = { id, d: {}, T: durs()[id] || g.s, e: 0, run: false, done: false, mode: P('gmode', 'none'), text: '', daily: keep }; k.new(G.d); }
  const modes = () => { const m = [['none', 'Без записи']]; if (SND.canRec()) m.push(['rec', 'Записать']); if (SND.canListen()) m.push(['sr', 'Слова в текст']); return m; };
  const html = id => {
    if (!K[id] || !info(id)) return null; if (!G || G.id !== id) fresh(id);
    return '<div class="stage dark">' + UI.bar(info(id).n, '<button class="ib" data-a="gHelp" aria-label="Как играть">' + ic('bulb') + '</button>') + '<div class="in" id="g_in"></div></div>';
  };
  function paint() {
    const el = $('g_in'); if (!el || !G) return; const k = K[G.id], g = info(G.id);
    if (G.done) { el.innerHTML = result(); return; }
    const ms = modes(); if (!ms.some(m => m[0] === G.mode)) G.mode = 'none';
    el.innerHTML = (G.daily && !G.run ? '<div class="say"><b>Задание дня.</b> ' + esc(G.daily) + '</div>' : '') +
      (k.chips && !G.run ? '<div class="chips" role="group" aria-label="Группа слов">' + pools().map(([v, n]) => '<button class="chip" data-a="gCat:' + v + '" aria-pressed="' + (v === P('gcat', 'all')) + '">' + esc(n) + '</button>').join('') + '</div>' : '') +
      '<div id="g_card">' + k.card(G.d) + '</div><div id="g_hint" class="stack">' + (G.run ? k.hint(G.d, G.e, G.T) : G.help ? '<div class="say"><ol>' + g.how.map((h, i) => '<li style="padding:4px 0"><b>' + (i + 1) + '.</b> ' + esc(h) + '</li>').join('') + '</ol><p style="margin-top:8px">' + esc(g.tip) + '</p></div>' : sayBox(g.tip, 'Совет.')) + '</div>' +
      '<div class="gfoot">' + (G.run ? '<div class="gt" id="g_t">' + mmss(G.T - G.e) + '</div>' + (G.rec ? '<div class="lv" id="g_lv" aria-hidden="true">' + '<i></i>'.repeat(25) + '</div>' : '') + (G.sr ? '<p class="c mut sm" id="g_live" style="min-height:3em">Слушаю…</p>' : '') :
        (k.set ? k.set() : '') + seg('gDur', k.dur.map(s => [s, s < 60 || s % 60 && s !== 90 ? s + ' с' : dec(s / 60) + ' мин']), G.T, 'Время') + (ms.length > 1 ? seg('gMode', ms, G.mode, 'Запись') : '')) +
      '<div class="btns">' + (G.run ? (k.extra || '') + '<button class="btn grow" data-a="gDeal">' + ic('shuffle') + k.deal + '</button><button class="btn pri grow" data-a="gStop">' + ic('stop') + 'Закончить</button>' : '<button class="btn grow" data-a="gDeal">' + ic('shuffle') + k.deal + '</button><button class="btn pri grow" data-a="gStart">' + ic('play') + 'Говорить</button>') + '</div></div>';
  }
  const redraw = () => { const c = $('g_card'), h = $('g_hint'); if (!c) return; c.innerHTML = K[G.id].card(G.d); if (G.run) h.innerHTML = K[G.id].hint(G.d, G.e, G.T); };
  let lastHint = '';
  function tick() {
    const now = Date.now(); G.e += Math.min(2, (now - last) / 1000); last = now; const k = K[G.id]; if (G.e >= G.T) { stop(); return; }
    const t = $('g_t'); if (!t) return; t.textContent = mmss(G.T - G.e); if (k.tick && k.tick(G.d, G.e)) $('g_card').innerHTML = k.card(G.d);
    const h = k.hint(G.d, G.e, G.T); if (h !== lastHint) { lastHint = h; $('g_hint').innerHTML = h; }
  }
  async function start() {
    if (G.run || G.busy) return; SND.ctx(); const g = G; g.busy = true;
    if (G.mode === 'rec') {
      try { const r = await SND.record(v => { const l = $('g_lv'); if (l) { l.append(l.firstChild); l.lastChild.style.height = Math.max(6, v * 100) + '%'; } }); if (G !== g || !$('g_in')) { r.cancel(); return; } G.rec = r; }
      catch (e) { UI.toast(e.message, 6000); g.busy = false; if (G !== g) return; G.mode = 'none'; paint(); return; }
    } else if (G.mode === 'sr') G.sr = SND.listen({ lang: lang(), onText: t => { if (G !== g) return; G.text = t; const l = $('g_live'); if (l) l.textContent = t.split(' ').slice(-16).join(' '); if (G.id === 'story') auto(t); if (G.id === 'clean') G.d.n = fillers(t).n; }, onStop: m => { UI.toast(m, 6000); if (G === g) { G.sr = null; G.mode = 'none'; } } });
    g.busy = false; G.run = true; G.e = 0; lastHint = ''; last = Date.now(); UI.awake(true); if (K[G.id].start) K[G.id].start(G.d); paint(); iv = setInterval(tick, 250);
  }
  function auto(t) { const s = t.toLowerCase().replace(/ё/g, 'е'); let ch = 0; G.d.ws.forEach((w, i) => { if (!G.d.on[i] && new RegExp('(^|[^\\p{L}])' + stem(w), 'u').test(s)) { G.d.on[i] = 1; ch = 1; } }); if (ch) { SND.tick(); redraw(); } }
  async function stop() {
    if (!G || !G.run) return; const g = G; g.run = false; clearInterval(iv); SND.metroStop(); UI.awake(false); STORE.addSec('improv', g.e);
    if (g.e >= 15) { const x = STORE.day(); STORE.saveDay(STORE.today(), { g: (x.g || 0) + 1 }); }
    if (g.sr) { g.text = g.sr.stop() || g.text; }
    if (g.rec) { const r = await g.rec.stop(); g.rec = null; g.blob = r.blob; g.dur = r.dur; if (g.url) URL.revokeObjectURL(g.url); g.url = URL.createObjectURL(r.blob); }
    g.done = true; if (G === g) { SND.fin(); paint(); scrollTo(0, 0); }
  }
  function result() {
    const d = G.d, t = G.text.trim(), f = t ? fillers(t, lang()) : null, used = G.id === 'story' ? Object.keys(d.on).length : 0, w = t ? UI.words(t) : 0;
    return '<div class="c" style="padding-top:14px"><h2 style="font-size:36px;margin:0">' + (G.e >= 15 ? 'Готово' : 'Слишком коротко') + '</h2><p class="mut" style="margin-top:6px">' + Math.round(G.e) + ' ' + plural(Math.round(G.e), ['секунда', 'секунды', 'секунд']) + ' без подготовки' + (G.id === 'story' ? ' · слов использовано: ' + used + ' из ' + d.ws.length : '') + (G.id === 'clean' ? ' · паразитов: ' + d.n : '') + '</p></div>' +
      (G.url ? '<audio controls src="' + G.url + '"></audio><button class="btn" data-a="gSave">' + ic('rec') + 'Сохранить и разобрать голос</button>' : '') +
      (f ? '<div class="say"><p><b>' + w + ' ' + plural(w, ['слово', 'слова', 'слов']) + ', ' + Math.round(w / (G.e / 60)) + ' в минуту.</b> ' + (f.n ? 'Похоже на паразиты: ' + Object.entries(f.by).sort((a, b) => b[1] - a[1]).slice(0, 5).map(([k, n]) => '«' + esc(k) + '» ' + n).join(', ') + '.' : 'Паразитов не нашлось.') + '</p><p class="tx" style="margin-top:10px">' + f.html + '</p></div>' : '') +
      '<div class="stack"><p class="c">Насколько связно получилось?</p><div class="stars">' + [1, 2, 3, 4, 5].map(n => '<button data-a="gRate:' + n + '" aria-pressed="' + (G.rate === n) + '">' + n + '</button>').join('') + '</div><p class="c mut sm">' + (G.rate ? ['', 'Бывает. Возьми то же задание ещё раз: вторая попытка почти всегда ровнее.', 'Начни следующую попытку с конкретной сцены.', 'Неплохо. Теперь добавь чёткий финал.', 'Хорошо. Попробуй дольше или сложнее.', 'Отлично. Поднимай уровень.'][G.rate] : esc(info(G.id).tip)) + '</p></div>' +
      (AI.ready() && t && w > 15 ? '<button class="btn" data-a="gAi">Разбор от ИИ</button>' : '') + '<div class="ai" id="g_ai" style="color:var(--ink)" aria-live="polite">' + esc(G.ai || '') + '</div>' +
      '<div class="gfoot"><div class="btns"><button class="btn grow" data-a="gAgain">Ещё раз то же</button><button class="btn pri grow" data-a="gNew">' + ic('shuffle') + 'Следующее</button></div></div>';
  }
  function kill() { clearInterval(iv); SND.metroStop(); UI.awake(false); if (G) { if (G.run) { STORE.addSec('improv', G.e); G.run = false; } if (G.rec) G.rec.cancel(); if (G.sr) G.sr.stop(); if (G.url) URL.revokeObjectURL(G.url); } G = null; }

  A.gStart = start; A.gStop = stop; A.gHelp = () => { if (!G || G.run || G.done) { UI.toast(info(G.id).tip, 5000); return; } G.help = !G.help; paint(); };
  A.gDeal = () => { const k = K[G.id]; if (G.id === 'surprise' && G.run) { G.e = 0; } k.new(G.d); if (G.run) { lastHint = ''; redraw(); } else paint(); };
  A.gAngle = () => { G.d.a = draw('ang', I().angles).q; lastHint = ''; redraw(); };
  A.gTwist = () => { G.d.tw = draw('twi', I().twists); lastHint = ''; redraw(); SND.tick(); const t = G.d.tw, g = G; setTimeout(() => { if (G === g && G.d.tw === t) G.d.tw = null; }, 9000); };
  A.gEmo = () => { G.d.e = draw('em', I().emotions); lastHint = ''; redraw(); };
  A.gWd = i => { G.d.on[i] = G.d.on[i] ? 0 : 1; if (!G.d.on[i]) delete G.d.on[i]; $('g_card').innerHTML = K.story.card(G.d); };
  A.gBad = () => { if (!G.sr) { G.d.n++; lastHint = ''; redraw(); } };
  A.gCat = (v, b) => { STORE.pref('gcat', v); G.d = {}; K.word.new(G.d); press(b, '.chips'); $('g_card').innerHTML = K.word.card(G.d); };
  A.gN = (v, b) => { STORE.pref('gn', +v); press(b); K.story.new(G.d); $('g_card').innerHTML = K.story.card(G.d); };
  A.gSrc = (v, b) => { STORE.pref('gsrc', v); press(b); K.story.new(G.d); $('g_card').innerHTML = K.story.card(G.d); };
  A.gDur = (v, b) => { G.T = +v; STORE.pref('gs', { ...durs(), [G.id]: +v }); press(b); };
  A.gMode = (v, b) => { G.mode = v; STORE.pref('gmode', v); press(b); if (v === 'sr' && !window.claude) UI.toast('Распознавание речи делает система телефона, ей может понадобиться интернет.', 4500); };
  A.gRate = n => { G.rate = +n; paint(); };
  A.gAgain = () => { const d = G.d, id = G.id, T = G.T; if (G.url) URL.revokeObjectURL(G.url); fresh(id); G.T = T; G.d = { ...d, on: {}, n: 0, tw: null, k: 0 }; if (id === 'surprise') G.d.ws = [d.ws[0]]; paint(); scrollTo(0, 0); };
  A.gNew = () => { const id = G.id; if (G.url) URL.revokeObjectURL(G.url); fresh(id); paint(); scrollTo(0, 0); };
  A.gSave = async (_, b) => { b.disabled = true; const r = await STORE.recs.add({ blob: G.blob, dur: G.dur, name: info(G.id).n + ': ' + (G.d.w || G.d.q && (G.d.q.prob || G.d.q) || G.d.g || '') }); if (r) UI.go('take-' + r.id); else { UI.toast('Здесь записи не сохраняются. Послушай её сейчас.'); b.disabled = false; } };
  A.gAi = async (_, b) => { b.disabled = true; const g = G, task = g.id === 'story' ? 'История из слов: ' + g.d.ws.join(', ') : info(g.id).n + ': ' + (g.d.w || g.d.q && (g.d.q.prob || g.d.q) || ''); await AI.stream('g_ai', 'Ты тренер по импровизации и красивой речи. Говоришь по-русски, на «ты», прямо и доброжелательно. Ученик говорил без подготовки ' + Math.round(g.e) + ' секунд. Задание: ' + task + '. Ниже автоматическая расшифровка, в ней могут быть ошибки распознавания и нет знаков препинания: не придирайся к ним. Ответь простым текстом без markdown, до 110 слов: «Сильное:», «Исправить:» (одна вещь), «Попробуй так:» (перепиши одну его фразу лучше), «Следующее задание:».\n\nРасшифровка: ' + g.text.slice(0, 4000), t => { g.ai = t; }); b.disabled = false; };
  document.addEventListener('input', e => { if (e.target.id === 'g_bpm') { $('g_bo').textContent = e.target.value; STORE.pref('gbpm', +e.target.value); } });
  document.addEventListener('visibilitychange', () => { if (document.hidden && G && G.run) stop(); });

  V['g-'] = { tab: 'improv', html, mount: () => paint(), leave: kill };
  A.playGame = id => { const day = daily(); UI.go('g-' + id); if (G && day.g === id) { G.daily = day.t; paint(); } };
  A.playWord = () => { const w = V.improv.w; UI.go('g-word'); G.d = { w }; paint(); start(); };
  A.reWord = () => { V.improv.w = word('all'); $('i_w').textContent = V.improv.w; };
  const daily = () => I().daily[(new Date().getDate() - 1) % I().daily.length];
  const ICON = { word: 'text', story: 'improv', surprise: 'shuffle', prep: 'check', thesis: 'star', sell: 'heart', scene: 'chat', emotion: 'tongue', chain: 'share', clean: 'rec' };
  V.improv = { tab: 'improv', w: '', html: () => {
    V.improv.w = V.improv.w || word('all'); const d = daily();
    return '<section class="poster improv" style="min-height:250px"><h1>Импровизация</h1><p>Говори о чём угодно, пока мысль ещё в пути.</p><div class="pic">' + ((ART.hero || {}).improv || '') + '</div></section>' +
      '<section class="sec"><h2>Слово прямо сейчас</h2><div class="word" style="box-shadow:none;background:var(--card);color:var(--ink);min-height:150px"><b id="i_w">' + esc(V.improv.w) + '</b></div><div class="btns" style="margin-top:10px"><button class="btn sq" data-a="reWord" aria-label="Другое слово">' + ic('shuffle') + '</button><button class="btn pri grow" data-a="playWord">' + ic('play') + 'Говорить о нём</button></div></section>' +
      '<section class="sec"><button class="strip improv" style="width:100%" data-a="playGame:' + d.g + '"><span class="txt"><small>Задание дня · ' + esc(info(d.g).n) + '</small><b>' + esc(d.t) + '</b></span>' + ic('next') + '</button></section>' +
      '<section class="sec"><h2>Игры</h2><div class="list">' + I().games.map(g => '<button class="row" data-a="playGame:' + g.id + '"><span class="th ic improv">' + ic(ICON[g.id]) + '</span><span><b>' + esc(g.n) + '</b><small>' + esc(g.sum) + '</small></span><span class="end">' + SCR.dots(g.lvl) + '</span></button>').join('') + '</div></section>' +
      '<section class="sec"><h2>Вместо паразитов</h2><p class="lead">Связки, которые дают время подумать и звучат уверенно.</p><div class="wds" style="justify-content:flex-start">' + I().links.map(l => '<span class="chip">' + esc(l) + '</span>').join('') + '</div></section>';
  } };
  return { daily, info, fillers, pool, word, kill };
})();

/* ИИ доступен только внутри Claude. В приложении на экране «Домой» кнопок ИИ нет */
window.AI = (() => {
  let s = null; const { $ } = UI;
  const err = e => e && e.code === 'rate_limited' ? 'Лимит запросов. Попробуй через пару минут.' : 'Ответ не пришёл. Попробуй ещё раз.';
  async function stream(id, prompt, onDone) {
    const put = t => { const el = $(id); if (el) el.textContent = t; }; put('Думаю…');
    try { const r = await s(prompt, { modelTier: 'default', onText: ({ text }) => put(text) }); put(r.text); if (onDone) onDone(r.text); return r.text; }
    catch (e) { if (e && e.code === 'not_granted') { s = null; put('ИИ отключён в настройках доступа.'); } else put(err(e)); return null; }
  }
  return { set: x => { s = x; }, ready: () => !!s, raw: () => s, stream, err };
})();
