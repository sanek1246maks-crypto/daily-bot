/* Хранилище прогресса.
   В Claude: база артефакта, личная папка data/users/<id>/ (те же ключи, что у «Школы диктора»).
   На iPhone: localStorage, записи голоса в IndexedDB. Ничего не отправляется на сервер. */
window.STORE = (() => {
  const pad = n => String(n).padStart(2, '0');
  const ds = d => d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  const pd = s => { const [a, b, c] = s.split('-').map(Number); return new Date(a, b - 1, c); };
  const today = () => ds(new Date());
  const add = (s, n) => { const d = pd(s); d.setDate(d.getDate() + n); return ds(d); };
  const diff = (a, b) => Math.round((pd(b) - pd(a)) / 864e5);

  const LSKEY = 'voice';
  const readLS = () => { try { return JSON.parse(localStorage.getItem(LSKEY) || '{}') || {}; } catch (e) { return {}; } };
  const LS = {
    async all() { return Object.values(readLS()); },
    async set(k, v) { const o = readLS(); o[k] = v; localStorage.setItem(LSKEY, JSON.stringify(o)); }
  };

  const data = { cfg: null, days: {}, weeks: {}, prefs: {} };
  const st = { loaded: false, local: true, status: '' };
  const subs = [];
  const emit = () => subs.forEach(f => { try { f(); } catch (e) { console.error(e); } });
  const status = s => { st.status = s; emit(); };
  const withT = (p, ms = 10000) => { let t; return Promise.race([p, new Promise((_, r) => { t = setTimeout(() => r(new Error('timeout')), ms); })]).finally(() => clearTimeout(t)); };

  let store = null;
  const pend = {}, busy = {}, tm = {};
  function put(k, v) { pend[k] = v; clearTimeout(tm[k]); tm[k] = setTimeout(() => flush(k), 400); }
  async function flush(k) {
    if (!store || !st.loaded || busy[k] || !(k in pend)) return;
    busy[k] = 1; const v = pend[k]; delete pend[k]; let ok = true;
    try { await withT(store.set(k, v)); if (st.status) status(''); }
    catch (e) { ok = false; if (!(k in pend)) pend[k] = v; status('Не сохранилось. Проверь интернет, попробую ещё раз.'); }
    busy[k] = 0;
    if (!ok) { clearTimeout(tm[k]); tm[k] = setTimeout(() => flush(k), 5000); } else if (k in pend) flush(k);
  }
  const flushAll = () => Object.keys(pend).forEach(k => { clearTimeout(tm[k]); flush(k); });

  const okDate = s => typeof s === 'string' && /^\d{4}-\d\d-\d\d$/.test(s);
  function accept(r, newerOnly) {
    if (!r || typeof r !== 'object' || typeof r.k !== 'string') return false;
    const keep = old => newerOnly && old && (old.at || 0) >= (r.at || 0);
    if (r.k === 'cfg') { if (!okDate(r.start) || keep(data.cfg)) return false; data.cfg = r; }
    else if (r.k === 'prefs') { if (keep(data.prefs)) return false; data.prefs = r; }
    else if (r.k.startsWith('d-') && okDate(r.k.slice(2))) { const d = r.k.slice(2); if (keep(data.days[d])) return false; data.days[d] = r; }
    else if (/^w-[1-8]$/.test(r.k)) { const w = r.k.slice(2); if (keep(data.weeks[w])) return false; data.weeks[w] = r; }
    else return false;
    return true;
  }

  async function init() {
    const c = window.claude; let db = null, uid = null;
    if (c && c.use) {
      try { db = await withT(c.use('db'), 20000); const u = await withT(c.use('user'), 20000); uid = u ? await withT(u.id(), 20000) : null; } catch (e) { db = null; }
    }
    if (db && uid) {
      const col = 'data/users/' + uid; st.local = false;
      store = {
        async all() { const s = await db.collection(col).get(); return s.docs.map(x => ({ ...x.data() })); },
        async set(k, v) { await db.doc(col + '/' + k).set(v); }
      };
    } else store = LS;
    try { (await withT(store.all())).forEach(r => { const k = r && r.k; if (k && k in pend) return; accept(r); }); st.loaded = true; st.status = ''; }
    catch (e) { st.status = 'Не удалось загрузить прогресс. Проверь интернет и открой заново.'; }
    if (st.local && navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
    flushAll(); emit();
  }

  /* ---------- дни ---------- */
  const day = d => data.days[d || today()] || {};
  function saveDay(d, ch) { const x = { ...(data.days[d] || {}), ...ch, k: 'd-' + d, at: Date.now() }; data.days[d] = x; put('d-' + d, x); emit(); }
  function mark(dir, v = true, d = today()) { const t = { ...(day(d).t || {}) }; if (v) t[dir] = 1; else delete t[dir]; saveDay(d, { t }); }
  function addSec(dir, s, d = today()) {
    s = Math.round(s); if (!(s > 0)) return;
    const x = day(d), sec = { ...(x.sec || {}) }, t = { ...(x.t || {}) };
    sec[dir] = (sec[dir] || 0) + s; if (sec[dir] >= 30) t[dir] = 1;
    saveDay(d, { sec, t });
  }
  const DIRS = ['speech', 'breath', 'posture', 'improv', 'talk'];
  const active = d => { const x = data.days[d]; return !!(x && (x.m || x.e || (x.t && Object.keys(x.t).length))); };
  const daySec = x => { const s = x.sec ? Object.values(x.sec).reduce((a, b) => a + (+b || 0), 0) : 0; return Math.max(s, (x.m ? 1140 : 0) + (x.e ? 360 : 0)); };
  function stats() {
    let min = 0, n = 0, best = 0, run = 0, prev = null; const by = {};
    Object.keys(data.days).sort().forEach(d => {
      const x = data.days[d]; min += daySec(x);
      Object.entries(x.sec || {}).forEach(([k, v]) => { by[k] = (by[k] || 0) + (+v || 0); });
      if (!active(d)) return; n++;
      run = prev && diff(prev, d) === 1 ? run + 1 : 1; prev = d; if (run > best) best = run;
    });
    let d = today(); if (!active(d)) d = add(d, -1);
    let streak = 0; while (active(d) && streak < 3650) { streak++; d = add(d, -1); }
    return { min: Math.round(min / 60), days: n, streak, best, by };
  }
  const curWeek = () => data.cfg && data.cfg.start ? Math.min(8, Math.max(1, Math.floor(diff(data.cfg.start, today()) / 7) + 1)) : 1;
  function startProgram() { data.cfg = { k: 'cfg', start: today(), at: Date.now() }; put('cfg', data.cfg); emit(); }
  function saveWeek(w, ch) { const x = { ...(data.weeks[w] || {}), ...ch, k: 'w-' + w, w, at: Date.now() }; data.weeks[w] = x; put('w-' + w, x); return x; }
  function pref(k, v) { if (v === undefined) return data.prefs[k]; data.prefs = { ...data.prefs, [k]: v, k: 'prefs', at: Date.now() }; put('prefs', data.prefs); return v; }

  /* ---------- резервная копия ---------- */
  const dump = () => JSON.stringify({ app: 'trener', v: 1, rows: [data.cfg, data.prefs.k ? data.prefs : null, ...Object.values(data.days), ...Object.values(data.weeks)].filter(Boolean) });
  function restore(text) {
    let o; try { o = JSON.parse(text); } catch (e) { throw new Error('Это не похоже на копию: вставь текст целиком.'); }
    if (!o || o.app !== 'trener' || !Array.isArray(o.rows)) throw new Error('Это не копия прогресса «Тренера».');
    let n = 0; o.rows.slice(0, 5000).forEach(r => { if (accept(r, true)) { put(r.k, r); n++; } }); emit(); return n;
  }

  /* ---------- записи голоса ---------- */
  const idb = () => new Promise((res, rej) => { let q; try { q = indexedDB.open('trener', 1); } catch (e) { rej(e); return; } q.onupgradeneeded = () => q.result.createObjectStore('rec', { keyPath: 'id' }); q.onsuccess = () => res(q.result); q.onerror = () => rej(q.error); });
  const tx = async (mode, f) => { const db = await idb(); return new Promise((res, rej) => { const t = db.transaction('rec', mode), r = f(t.objectStore('rec')); t.oncomplete = () => { res(r && r.result); db.close(); }; t.onerror = t.onabort = () => { rej(t.error); db.close(); }; }); };
  const recs = {
    async list() { try { return (await tx('readonly', s => s.getAll())).sort((a, b) => b.id - a.id); } catch (e) { return []; } },
    async add(r) {
      /* буфер вместо Blob: старые версии Safari теряют Blob из базы */
      const row = { id: Date.now(), type: r.blob.type, buf: await r.blob.arrayBuffer(), name: r.name || 'Запись', dur: r.dur || 0, an: r.an || null };
      try { await tx('readwrite', s => s.put(row)); const all = await recs.list(); for (const o of all.slice(20)) await recs.del(o.id); return row; } catch (e) { return null; }
    },
    async upd(id, ch) { try { const o = (await recs.list()).find(x => x.id === id); if (o) await tx('readwrite', s => s.put({ ...o, ...ch })); } catch (e) { } },
    async del(id) { try { await tx('readwrite', s => s.delete(id)); } catch (e) { } },
    blob: r => new Blob([r.buf], { type: r.type || 'audio/mp4' })
  };

  addEventListener('pagehide', flushAll);
  return { data, st, init, on: f => subs.push(f), put, flushAll, today, add, diff, pd, ds, pad, day, saveDay, mark, addSec, active, daySec, stats, curWeek, startProgram, saveWeek, pref, dump, restore, recs, DIRS, withT };
})();
