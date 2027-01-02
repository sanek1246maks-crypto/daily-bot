/* Звук: тоны, метроном, запись, анализ голоса, распознавание речи, голос тренера */
window.SND = (() => {
  let ac = null, live = [], sirenT = null, metroIv = null;
  const NF = { C3: 130.81, D3: 146.83, E3: 164.81, F3: 174.61, G3: 196.00 };
  const NN = { C3: 'до', D3: 'ре', E3: 'ми', F3: 'фа', G3: 'соль' };
  const session = t => { try { if (navigator.audioSession) navigator.audioSession.type = t; } catch (e) { } };

  function ctx() {
    if (!ac) { const A = window.AudioContext || window.webkitAudioContext; if (A) { try { ac = new A(); session('playback'); } catch (e) { ac = null; } } }
    if (ac && ac.state !== 'running') ac.resume().catch(() => { });
    return ac;
  }
  const on = () => STORE.pref('mute') !== true;
  function tone(f, dur, vol, at, force) {
    if (!force && !on()) return null;
    const a = ctx(); if (!a) return null; const o = a.createOscillator(), g = a.createGain(), t = at || a.currentTime;
    o.type = 'sine'; o.frequency.value = f; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(vol, t + Math.min(.03, dur / 4)); g.gain.setValueAtTime(vol, t + Math.max(.01, dur * .7)); g.gain.linearRampToValueAtTime(0, t + dur);
    o.connect(g).connect(a.destination); o.start(t); o.stop(t + dur + .02); return o;
  }
  function sweep(f1, f2, dur) {
    const a = ctx(); if (!a) return; const o = a.createOscillator(), g = a.createGain(), t = a.currentTime; o.type = 'triangle';
    o.frequency.setValueAtTime(f1, t); o.frequency.exponentialRampToValueAtTime(f2, t + dur); g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(.18, t + .1); g.gain.setValueAtTime(.18, t + dur - .2); g.gain.linearRampToValueAtTime(0, t + dur);
    o.connect(g).connect(a.destination); o.start(t); o.stop(t + dur + .05); live.push(o);
  }
  function seq(fs, each) { const a = ctx(); if (!a) return; quiet(); let t = a.currentTime + .05; fs.forEach(f => { const o = tone(f, each * .9, .2, t, true); if (o) live.push(o); t += each; }); }
  function quiet() { live.forEach(o => { try { o.stop(); } catch (e) { } }); live = []; clearTimeout(sirenT); }
  const note = n => { quiet(); const o = tone(NF[n], 2.2, .22, 0, true); if (o) live.push(o); };
  const notes = ns => seq(ns.map(k => NF[k]), 1.6);
  const up = () => { quiet(); sweep(98, 392, 5); }, down = () => { quiet(); sweep(392, 98, 5); };
  const siren = () => { quiet(); sweep(110, 330, 3); sirenT = setTimeout(() => sweep(330, 110, 3), 3000); };
  const ladder = () => { const f = [...Array(10)].map((_, i) => 110 * 2 ** (i / 12)); seq([...f, ...f.slice(0, -1).reverse()], .7); };

  function metro(getBpm, accent, onBeat) {
    metroStop(); const a = ctx(); if (!a) return false; let next = a.currentTime + .1, beat = 0;
    metroIv = setInterval(() => {
      if (next < a.currentTime) next = a.currentTime + .05;
      while (next < a.currentTime + .12) { const ac3 = accent && beat % accent === 0; tone(ac3 ? 1320 : 990, .04, ac3 ? .25 : .15, next, true); if (onBeat) { const b = beat; setTimeout(() => metroIv && onBeat(b), Math.max(0, (next - a.currentTime) * 1000)); } next += 60 / getBpm(); beat++; }
    }, 25); return true;
  }
  function metroStop() { clearInterval(metroIv); metroIv = null; }
  const ding = () => tone(880, .25, .15), fin = () => { tone(660, .2, .15); setTimeout(() => tone(990, .35, .15), 220); }, tick = () => tone(520, .06, .08);

  /* ---------- голос тренера ---------- */
  let tts = null;
  const voice = l => { try { const v = speechSynthesis.getVoices().filter(x => x.lang && x.lang.toLowerCase().startsWith(l)); return v.find(x => /premium|enhanced|улучш/i.test(x.name)) || v[0] || null; } catch (e) { return null; } };
  const canSay = () => !!tts || (!window.claude && 'speechSynthesis' in window);
  function say(text, lang = 'ru', rate = 1) {
    hush();
    if (tts) return tts.speak(String(text).slice(0, 1900), { language: lang, rate: Math.min(1.5, Math.max(.7, rate)) }).catch(e => { if (e && e.code === 'not_granted') tts = null; });
    if (!canSay()) return Promise.resolve();
    return new Promise(r => { try { const u = new SpeechSynthesisUtterance(text); u.lang = { ru: 'ru-RU', uk: 'uk-UA', en: 'en-GB' }[lang] || lang; const v = voice(lang); if (v) u.voice = v; u.rate = rate; u.onend = u.onerror = r; speechSynthesis.speak(u); } catch (e) { r(); } });
  }
  function hush() { try { if (tts) tts.stop(); else if ('speechSynthesis' in window && !window.claude) speechSynthesis.cancel(); } catch (e) { } }

  /* ---------- запись ---------- */
  let micBlocked = !(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder);
  const canRec = () => !micBlocked;
  const micErr = e => {
    const n = e && e.name;
    if (n === 'NotAllowedError' || n === 'SecurityError') return window.claude ? 'Микрофон здесь недоступен. В приложении Claude на iPhone запись не работает: открой «Тренер» с экрана «Домой» или загрузи файл с диктофона.' : 'Доступ к микрофону закрыт. Разреши его: Настройки, Safari, Микрофон, затем открой приложение заново.';
    if (n === 'NotFoundError') return 'Микрофон не найден.';
    return 'Не получилось включить микрофон. Попробуй ещё раз.';
  };
  async function record(onLevel) {
    quiet(); session('play-and-record');
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } }); }
    catch (e) { session('playback'); if (e && (e.name === 'NotAllowedError' || e.name === 'SecurityError') && window.claude) micBlocked = true; throw new Error(micErr(e)); }
    const type = ['audio/mp4', 'audio/webm;codecs=opus', 'audio/webm', 'audio/ogg'].find(t => { try { return MediaRecorder.isTypeSupported(t); } catch (e) { return false; } });
    const mr = new MediaRecorder(stream, type ? { mimeType: type } : undefined), chunks = []; mr.ondataavailable = e => { if (e.data && e.data.size) chunks.push(e.data); };
    const a = ctx(); let raf = 0, src = null;
    if (a && onLevel) {
      src = a.createMediaStreamSource(stream); const an = a.createAnalyser(); an.fftSize = 1024; src.connect(an); const b = new Float32Array(an.fftSize);
      const loop = () => { an.getFloatTimeDomainData(b); let s = 0; for (let i = 0; i < b.length; i++) s += b[i] * b[i]; onLevel(Math.min(1, Math.sqrt(s / b.length) * 6)); raf = requestAnimationFrame(loop); }; loop();
    }
    const t0 = Date.now(); mr.start(1000);
    const close = () => { cancelAnimationFrame(raf); try { src && src.disconnect(); } catch (e) { } stream.getTracks().forEach(t => t.stop()); session('playback'); };
    return {
      stop: () => new Promise(res => { let ok = 0; const end = () => { if (ok) return; ok = 1; close(); res({ blob: new Blob(chunks, { type: mr.mimeType || type || 'audio/mp4' }), dur: (Date.now() - t0) / 1000 }); }; mr.onstop = end; if (mr.state === 'inactive') end(); else try { mr.stop(); } catch (e) { end(); } setTimeout(end, 3000); }),
      cancel: () => { mr.ondataavailable = null; try { mr.state !== 'inactive' && mr.stop(); } catch (e) { } close(); }
    };
  }

  /* ---------- анализ: громкость, паузы, высота ---------- */
  async function analyze(blob, wordsInText, onProgress) {
    const say_ = s => onProgress && onProgress(s); say_('Читаю запись…');
    let ab;
    try { const a = ctx(); if (!a) throw 0; const buf = await blob.arrayBuffer(); ab = await new Promise((res, rej) => { const p = a.decodeAudioData(buf, res, rej); if (p && p.then) p.then(res, rej); }); }
    catch (e) { throw new Error('Не удалось прочитать файл. Подойдёт m4a, mp3 или wav.'); }
    const sr = ab.sampleRate, n = ab.length, chs = ab.numberOfChannels, dm = Math.max(1, Math.round(sr / 11025)), fs = sr / dm, m = Math.floor(n / dm), x = new Float32Array(m);
    const cd = [...Array(chs)].map((_, c) => ab.getChannelData(c));
    for (let i = 0; i < m; i++) { let s = 0; for (let c = 0; c < chs; c++) { const d = cd[c]; for (let j = 0; j < dm; j++) s += d[i * dm + j] || 0; } x[i] = s / (dm * chs); }
    const N = Math.round(.04 * fs), H = Math.round(.02 * fs), F = Math.max(0, Math.floor((m - N) / H)), rms = new Float32Array(F), f0 = new Float32Array(F), lmin = Math.floor(fs / 400), lmax = Math.ceil(fs / 70);
    for (let f = 0; f < F; f++) { let s = 0; const o = f * H; for (let i = 0; i < N; i++) s += x[o + i] * x[o + i]; rms[f] = Math.sqrt(s / N); }
    const sorted = [...rms].sort((a, b) => a - b), q = p => sorted[Math.min(F - 1, Math.floor(p * F))] || 0, noise = q(.1), peak = q(.95), thr = Math.max(1e-4, peak * .1, Math.min(noise * 2.5, peak * .35));
    const sp = new Uint8Array(F); for (let f = 0; f < F; f++) sp[f] = rms[f] > thr ? 1 : 0;
    const cor = new Float32Array(lmax + 1);
    for (let f = 0; f < F; f++) {
      if (f % 200 === 0) { say_('Разбираю: ' + Math.round(f / F * 100) + '%'); await new Promise(r => setTimeout(r, 0)); }
      if (!sp[f]) continue;
      const o = f * H; let best = 0;
      for (let l = lmin; l <= lmax && l < N; l++) { let s = 0, e1 = 0, e2 = 0; for (let i = 0; i < N - l; i++) { const a = x[o + i], b = x[o + i + l]; s += a * b; e1 += a * a; e2 += b * b; } const c = e1 && e2 ? s / Math.sqrt(e1 * e2) : 0; cor[l] = c; if (c > best) best = c; }
      if (best < .6) continue; let L = 0; for (let l = lmin; l <= lmax && l < N; l++) if (cor[l] >= best * .9) { L = l; break; }
      if (L > lmin && L < lmax) { const a = cor[L - 1], b = cor[L], c = cor[L + 1], d = a - 2 * b + c; f0[f] = fs / (d ? L + .5 * (a - c) / d : L); } else f0[f] = fs / L;
    }
    let first = -1, last = -1; for (let f = 0; f < F; f++) if (sp[f]) { if (first < 0) first = f; last = f; }
    if (first < 0) throw new Error('В записи не слышно речи. Проверь файл или говори ближе к телефону.');
    const hop = H / fs, minP = Math.round(.3 / hop); let pauses = 0, pauseFr = 0, run = 0, phr = [], cur = 0;
    for (let f = first; f <= last; f++) { if (sp[f]) { if (run >= minP) { pauses++; pauseFr += run; if (cur) phr.push(cur); cur = 0; } run = 0; cur++; } else run++; }
    if (cur) phr.push(cur);
    const span = (last - first + 1) * hop, vals = [...f0].filter(v => v > 0).sort((a, b) => a - b), pq = p => vals[Math.min(vals.length - 1, Math.floor(p * vals.length))];
    const med = vals.length ? pq(.5) : 0, range = vals.length > 10 ? 12 * Math.log2(pq(.9) / pq(.1)) : null;
    const r1 = v => +v.toFixed(1);
    /* кривые для графика сжимаем до 180 точек, чтобы сохранять вместе с записью */
    const B = 180, cnt = last - first + 1, lv = [], pt = []; let mx = 0; for (let f = first; f <= last; f++) if (rms[f] > mx) mx = rms[f];
    for (let k = 0; k < B; k++) { const s = first + Math.floor(k * cnt / B), e = Math.max(s + 1, first + Math.floor((k + 1) * cnt / B)); let r = 0; const fv = []; for (let f = s; f < e && f <= last; f++) { if (rms[f] > r) r = rms[f]; if (f0[f] > 0) fv.push(f0[f]); } lv.push(mx ? +(r / mx).toFixed(2) : 0); fv.sort((a, b) => a - b); pt.push(fv.length && med ? r1(12 * Math.log2(fv[Math.floor(fv.length / 2)] / med)) : null); }
    return { dur: r1(ab.duration), span: r1(span), pauses, pausePct: Math.round(pauseFr / cnt * 100), phrase: phr.length ? r1(phr.reduce((a, b) => a + b, 0) / phr.length * hop) : null, f0: Math.round(med), range: range == null ? null : r1(range), wpm: wordsInText && span >= 8 ? Math.round(wordsInText / (span / 60)) : null, lv, pt };
  }

  /* ---------- распознавание речи ---------- */
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition; let srBlocked = !SR;
  const canListen = () => !srBlocked;
  function listen({ lang = 'ru', onText, onStop }) {
    session('play-and-record');
    let fin_ = '', stop = false, started = Date.now(), r, fails = 0;
    const open = () => {
      r = new SR(); r.lang = { ru: 'ru-RU', uk: 'uk-UA', en: 'en-GB' }[lang] || lang; r.continuous = true; r.interimResults = true; r.maxAlternatives = 1;
      let base = fin_;
      r.onresult = e => { let f = '', i = ''; for (let k = 0; k < e.results.length; k++) { const t = e.results[k][0].transcript; if (e.results[k].isFinal) f += ' ' + t; else i += ' ' + t; } fin_ = (base + ' ' + f).trim(); fails = 0; onText && onText((fin_ + ' ' + i).trim(), fin_); };
      r.onerror = e => {
        if (e.error === 'not-allowed' || e.error === 'service-not-allowed') { srBlocked = true; stop = true; onStop && onStop('Распознавание речи здесь недоступно. Занимайся без него: таймер и подсказки работают.'); }
        else if (e.error === 'audio-capture') { stop = true; onStop && onStop('Микрофон не найден.'); }
        else if (e.error === 'network' || e.error === 'language-not-supported') { stop = true; onStop && onStop('Распознавание речи требует интернета и не отвечает. Попробуй позже.'); }
      };
      r.onend = () => { if (!stop && Date.now() - started < 6e5 && fails++ < 8) setTimeout(() => { if (!stop) try { open(); } catch (e) { } }, 150); else session('playback'); };
      r.start();
    };
    open();
    return { stop: () => { stop = true; try { r.stop(); } catch (e) { } session('playback'); return fin_; }, text: () => fin_ };
  }

  return { ctx, tone, note, notes, up, down, siren, ladder, quiet, metro, metroStop, metroOn: () => !!metroIv, ding, fin, tick, say, hush, canSay, setTts: t => { tts = t; }, canRec, record, analyze, canListen, listen, NN };
})();
