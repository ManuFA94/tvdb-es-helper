// ==UserScript==
// @name         TheTVDB - Asistente de traducciones ES (GitHub + CSV)
// @namespace    https://github.com/ManuFA94/tvdb-es-helper
// @version      2.9.0
// @description  Panel reutilizable para TheTVDB y películas de TMDB: carga series desde GitHub (index.json + CSV) o pegando CSV/JSON, auto-rellena título y sinopsis en español, auto-guarda tras 4s (cancelable con cualquier input) y pasa automáticamente al siguiente episodio/serie.
// @updateURL    https://raw.githubusercontent.com/ManuFA94/tvdb-es-helper/main/tvdb_es_helper.user.js
// @downloadURL  https://raw.githubusercontent.com/ManuFA94/tvdb-es-helper/main/tvdb_es_helper.user.js
// @match        https://thetvdb.com/*
// @match        https://www.thetvdb.com/*
// @match        https://www.themoviedb.org/*
// @grant        none
// ==/UserScript==

(function () {
  'use strict';

  // En TMDB solo hay películas en es-ES. localStorage es por dominio: cola y hechos no se mezclan con TheTVDB.
  const IS_TMDB = /(^|\.)themoviedb\.org$/.test(location.hostname);
  const SITE = IS_TMDB ? 'TMDB' : 'TVDB';
  const UNIT = IS_TMDB ? 'lista' : 'serie';
  const tmdbEditUrl = (id) => `https://www.themoviedb.org/movie/${id}/edit?active_nav_item=primary_facts&language=es-ES`;
  const sameText = (a, b) => (a || '').replace(/\s+/g, ' ').trim() === (b || '').replace(/\s+/g, ' ').trim();

  const DEFAULT_REPO_RAW = 'https://raw.githubusercontent.com/ManuFA94/tvdb-es-helper/main';

  const K_QUEUE = 'tvdb_es_helper_queue_v2';
  const K_DONE = 'tvdb_es_helper_done_v2';
  const K_TPL = 'tvdb_es_helper_url_tpl_v2';
  const K_AUTO = 'tvdb_es_helper_autofill_v2';
  const K_AUTOSAVE = 'tvdb_es_helper_autosave_v2';
  const K_MIN = 'tvdb_es_helper_minimized_v2';
  const K_REPO = 'tvdb_es_helper_repo_raw_v2';
  const K_CATALOG = 'tvdb_es_helper_catalog_v2';
  const K_ACTIVE_SERIES = 'tvdb_es_helper_active_series_v2';
  const K_ACTIVE_SLUG = 'tvdb_es_helper_active_slug_v2';
  const K_DONE_SERIES = 'tvdb_es_helper_done_series_v2';
  const K_ACTIVE_LANG = 'tvdb_es_helper_active_lang_v2';
  const K_ACTIVE_ENTITY = 'tvdb_es_helper_active_entity_v2';

  // ── Persistencia ──────────────────────────────────────────────────────────
  function loadJSON(key, fallback) {
    try {
      const v = JSON.parse(localStorage.getItem(key) || 'null');
      return v === null ? fallback : v;
    } catch {
      return fallback;
    }
  }
  const loadQueue = () => {
    const arr = loadJSON(K_QUEUE, []);
    return Array.isArray(arr) ? arr : [];
  };
  const saveQueue = (arr) => localStorage.setItem(K_QUEUE, JSON.stringify(arr));
  const loadDone = () => new Set(loadJSON(K_DONE, []));
  const saveDone = (set) => localStorage.setItem(K_DONE, JSON.stringify([...set]));
  const loadCatalog = () => loadJSON(K_CATALOG, []);
  const saveCatalog = (arr) => localStorage.setItem(K_CATALOG, JSON.stringify(arr));
  const getRepoRaw = () => (localStorage.getItem(K_REPO) || DEFAULT_REPO_RAW).replace(/\/+$/, '');
  const setRepoRaw = (u) => localStorage.setItem(K_REPO, u.trim().replace(/\/+$/, ''));
  const getActiveSeries = () => localStorage.getItem(K_ACTIVE_SERIES) || '';
  const setActiveSeries = (s) => localStorage.setItem(K_ACTIVE_SERIES, s || '');
  const getActiveSlug = () => localStorage.getItem(K_ACTIVE_SLUG) || '';
  const setActiveSlug = (s) => localStorage.setItem(K_ACTIVE_SLUG, s || '');
  const loadDoneSeries = () => new Set(loadJSON(K_DONE_SERIES, []));
  const saveDoneSeries = (set) => localStorage.setItem(K_DONE_SERIES, JSON.stringify([...set]));
  const getActiveLang = () => localStorage.getItem(K_ACTIVE_LANG) || 'spa';
  const setActiveLang = (l) => localStorage.setItem(K_ACTIVE_LANG, (l || 'spa').toLowerCase());
  const getActiveEntity = () => IS_TMDB ? 'movie' : localStorage.getItem(K_ACTIVE_ENTITY) || 'episode';
  const setActiveEntity = (e) => localStorage.setItem(K_ACTIVE_ENTITY, e === 'series' ? 'series' : 'episode');
  const isAutoFill = () => localStorage.getItem(K_AUTO) !== '0';
  const setAutoFill = (v) => localStorage.setItem(K_AUTO, v ? '1' : '0');
  const isAutoSave = () => localStorage.getItem(K_AUTOSAVE) !== '0';
  const setAutoSave = (v) => localStorage.setItem(K_AUTOSAVE, v ? '1' : '0');
  const isMinimized = () => localStorage.getItem(K_MIN) === '1';
  const setMinimized = (v) => localStorage.setItem(K_MIN, v ? '1' : '0');
  const extractEpSuffix = (tpl) => {
    const m = (tpl || '').match(/\/episodes\/\{id\}(\/[^?#]*)/);
    return m && m[1] ? m[1] : '';
  };
  const getEpSuffix = (lang) => {
    const l = (lang || getActiveLang() || 'spa').toLowerCase();
    const saved = localStorage.getItem(`${K_TPL}_suffix_${l}`);
    if (saved) return saved;
    const legacy = localStorage.getItem(`${K_TPL}_${l}`) || (l === 'spa' ? localStorage.getItem(K_TPL) || '' : '');
    return extractEpSuffix(legacy);
  };
  const getTpl = (lang, entity, seriesSlug) => {
    const l = (lang || getActiveLang() || 'spa').toLowerCase();
    const ent = entity || getActiveEntity() || 'episode';
    if (ent === 'series') return localStorage.getItem(`${K_TPL}_series_${l}`) || '';
    const slug = seriesSlug !== undefined ? seriesSlug : getActiveSlug();
    return slug ? localStorage.getItem(`${K_TPL}_ep_${slug}_${l}`) || '' : '';
  };
  const saveTpl = (t, lang, entity, seriesSlug) => {
    const l = (lang || getActiveLang() || 'spa').toLowerCase();
    const ent = entity || getActiveEntity() || 'episode';
    if (!t || !t.includes('{id}')) return;
    if (ent === 'series') {
      localStorage.setItem(`${K_TPL}_series_${l}`, t);
      return;
    }
    const suffix = extractEpSuffix(t);
    if (suffix) localStorage.setItem(`${K_TPL}_suffix_${l}`, suffix);
    const slug = seriesSlug !== undefined ? seriesSlug : getActiveSlug();
    if (slug) localStorage.setItem(`${K_TPL}_ep_${slug}_${l}`, t);
    localStorage.removeItem(`${K_TPL}_${l}`);
    if (l === 'spa') localStorage.removeItem(K_TPL);
  };

  // ── Parser CSV / JSON ─────────────────────────────────────────────────────
  function parseCSV(text, fallbackSeries) {
    const rows = [];
    let row = [];
    let field = '';
    let inQuotes = false;
    const s = text.replace(/^\uFEFF/, '').replace(/\r\n/g, '\n').replace(/\r/g, '\n');

    for (let i = 0; i < s.length; i++) {
      const ch = s[i];
      if (inQuotes) {
        if (ch === '"' && s[i + 1] === '"') {
          field += '"';
          i++;
        } else if (ch === '"') {
          inQuotes = false;
        } else {
          field += ch;
        }
      } else {
        if (ch === '"') {
          inQuotes = true;
        } else if (ch === ',') {
          row.push(field);
          field = '';
        } else if (ch === '\n') {
          row.push(field);
          if (row.some((c) => c.trim() !== '')) rows.push(row);
          row = [];
          field = '';
        } else {
          field += ch;
        }
      }
    }
    row.push(field);
    if (row.some((c) => c.trim() !== '')) rows.push(row);
    if (rows.length < 2) return [];

    const headers = rows[0].map((h) => h.trim().toLowerCase());
    const idx = (names) => headers.findIndex((h) => names.includes(h));
    const iId = idx(IS_TMDB ? ['tmdb_id'] : ['tvdb_id', 'tvdbid', 'id', 'episode_id']);
    const iMovie = IS_TMDB ? idx(['pelicula']) : -1;
    const iYear = idx(['anio']);
    const iCode = idx(['season_episode', 'code', 'ep', 'episodio']);
    const iSeries = idx(['serie', 'series', 'show']);
    const iTitle = idx(['titulo_es', 'titulo_en', 'title_es', 'title_en', 'titulo', 'title', 'name']);
    const iOv = idx(['sinopsis_es', 'sinopsis_en', 'overview_es', 'overview_en', 'sinopsis', 'overview']);

    if (iId === -1) throw new Error(`Falta columna ${IS_TMDB ? 'tmdb_id' : 'tvdb_id'} en el CSV`);

    const items = [];
    for (let r = 1; r < rows.length; r++) {
      const cols = rows[r];
      const id = String(cols[iId] || '').trim();
      if (!/^\d+$/.test(id)) continue;
      items.push({
        id,
        series: (iSeries >= 0 ? (cols[iSeries] || '').trim() : '') || fallbackSeries || '',
        // El nombre viene de fuera y acaba en innerHTML: sin caracteres de marcado.
        code: iMovie >= 0
          ? `${cols[iMovie] || ''} (${(iYear >= 0 && cols[iYear]) || '?'})`.replace(/[<>&"]/g, ' ').trim()
          : iCode >= 0 ? (cols[iCode] || '').trim() : `${SITE} ${id}`,
        title: iTitle >= 0 ? (cols[iTitle] || '').trim() : '',
        overview: iOv >= 0 ? (cols[iOv] || '').trim() : '',
      });
    }
    return items;
  }

  function parseInput(raw, fallbackSeries) {
    const trimmed = raw.trim();
    if (!trimmed) return [];
    if (trimmed.startsWith('[') || trimmed.startsWith('{')) {
      const parsed = JSON.parse(trimmed);
      const arr = Array.isArray(parsed)
        ? parsed
        : Object.entries(parsed).map(([id, v]) => ({ id, ...v }));
      return arr
        .map((x) => ({
          id: String((IS_TMDB ? x.tmdb_id : x.tvdb_id || x.tvdbId || x.id) || '').trim(),
          series: String(x.serie || x.series || fallbackSeries || '').trim(),
          code: String(x.season_episode || x.code || '').trim(),
          title: String(x.titulo_es || x.title || x.name || '').trim(),
          overview: String(x.sinopsis_es || x.overview || '').trim(),
        }))
        .filter((x) => /^\d+$/.test(x.id));
    }
    return parseCSV(trimmed, fallbackSeries);
  }

  // ── GitHub Sync ───────────────────────────────────────────────────────────
  async function fetchIndex() {
    const url = `${getRepoRaw()}/index.json?t=${Date.now()}`;
    const res = await fetch(url, { cache: 'no-store' });
    if (!res.ok) throw new Error(`HTTP ${res.status} al leer index.json`);
    const json = await res.json();
    const queues = IS_TMDB ? json.tmdb : json.series;
    const list = Array.isArray(queues) ? queues : [];
    saveCatalog(list);
    return list;
  }

  async function fetchSeriesCSV(entryMeta) {
    const url = `${getRepoRaw()}/${entryMeta.file.replace(/^\/+/, '')}?t=${Date.now()}`;
    const res = await fetch(url, { cache: 'no-store' });
    if (!res.ok) throw new Error(`HTTP ${res.status} al leer ${entryMeta.file}`);
    const text = await res.text();
    return parseInput(text, entryMeta.title);
  }

  // ── Utilidades DOM TheTVDB ────────────────────────────────────────────────
  function currentTargetId(entity) {
    const ent = entity || getActiveEntity() || 'episode';
    if (ent === 'movie') return location.pathname.match(/^\/(?:translate\/)?movie\/(\d+)/)?.[1] || null;
    if (ent === 'series') {
      const m = location.pathname.match(/\/series\/(\d+)/);
      if (m) return m[1];
      const link = document.querySelector('a[href*="/series/"][href*="translat"]');
      const m2 = link?.getAttribute('href')?.match(/\/series\/(\d+)/);
      return m2 ? m2[1] : null;
    }
    const m = location.pathname.match(/\/episodes\/(\d+)/);
    return m ? m[1] : null;
  }

  // Sin traducción es-ES, TMDB cambia la edición por /translate/movie/<id>, con un botón para crearla.
  // «es-ES (» es el idioma que se va a crear; en la lista de los ya traducidos sale como «(es-ES)».
  function findTmdbCreateButton() {
    if (!IS_TMDB || !/^\/translate\/movie\//.test(location.pathname) || !/es-ES\s*\(/.test(document.body.textContent)) return null;
    return [...document.querySelectorAll('a, button, input[type="submit"]')].find(
      (el) => /^\W*(crear traducci[oó]n|create translation)\W*$/i.test(el.value || el.textContent || '')
    ) || null;
  }

  function isVisible(el) {
    return !!(el && (el.offsetParent !== null || el.getClientRects().length > 0));
  }

  function setNativeValue(el, value) {
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
    if (setter) setter.call(el, value);
    else el.value = value;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  }

  function findTranslationFields(lang) {
    if (IS_TMDB) {
      // Sin es_ES_overview la página no es la edición es-ES: ni se rellena ni se guarda.
      const usable = (el) => (el && !el.disabled && !el.readOnly && isVisible(el) ? el : null);
      const ov = usable(document.querySelector('#primary_facts_form #es_ES_overview'));
      const ti = ov && usable(document.querySelector('#primary_facts_form #es_ES_translated_title'));
      return { titleEl: ti, overviewEl: ov, langSelect: null };
    }
    const l = (lang || getActiveLang() || 'spa').toLowerCase();
    const langContainers = [
      document.querySelector(`[data-language="${l}"]`),
      document.querySelector(`#${l}, #translation-${l}, .translation-${l}`),
      document.querySelector(`form[action*="${l}"]`),
    ].filter(Boolean);

    const scopes = [...langContainers, document];
    let titleEl = null;
    let overviewEl = null;

    for (const scope of scopes) {
      if (!overviewEl) {
        overviewEl = [
          ...scope.querySelectorAll(
            `textarea[name*="overview"][name*="${l}"], textarea[id*="${l}"][id*="overview"], ` +
            'textarea[name="overview"], textarea[name="translation[overview]"], textarea[id="overview"], textarea'
          ),
        ].find((el) => !el.disabled && isVisible(el));
      }
      if (overviewEl) break;
    }

    const formScope = overviewEl?.closest('form') || null;
    const titleScopes = [formScope, ...scopes].filter(Boolean);

    for (const scope of titleScopes) {
      titleEl = [
        ...scope.querySelectorAll(
          `input[name*="name"][name*="${l}"], input[id*="${l}"][id*="name"], ` +
          'input[name="name"], input[name="translation[name]"], input[name*="name"], input[name*="title"], input[id*="name"], input[id*="title"]'
        ),
      ].find(
        (el) =>
          (el.type === 'text' || el.type === '' || !el.type) &&
          !el.disabled &&
          !el.readOnly &&
          el.name !== '_token' &&
          isVisible(el)
      );
      if (titleEl) break;
    }

    if (!titleEl && formScope) {
      titleEl = [...formScope.querySelectorAll('input')].find(
        (el) =>
          (el.type === 'text' || el.type === '') &&
          !el.disabled &&
          !el.readOnly &&
          el.name !== '_token' &&
          isVisible(el)
      );
    }

    const langSelect = [
      ...((formScope || document).querySelectorAll('select[name*="lang"], select[id*="lang"]')),
    ].find((el) => !el.disabled && isVisible(el));

    return { titleEl, overviewEl, langSelect };
  }

  function findTranslationLink(epId, lang) {
    if (IS_TMDB) return tmdbEditUrl(epId);
    const l = (lang || getActiveLang() || 'spa').toLowerCase();
    const langRe = new RegExp(l, 'i');
    const links = [...document.querySelectorAll('a[href]')];
    const directLang = links.find((a) => {
      const h = a.getAttribute('href') || '';
      return h.includes(epId) && /translat/i.test(h) && langRe.test(h);
    });
    if (directLang) return directLang.href;

    const anyTrans = links.find((a) => {
      const h = a.getAttribute('href') || '';
      return (h.includes(epId) && /translat/i.test(h)) || /edit translations|add translation/i.test(a.textContent || '');
    });
    return anyTrans ? anyTrans.href : null;
  }

  function fillForm(entry) {
    const lang = getActiveLang();
    const { titleEl, overviewEl, langSelect } = findTranslationFields(lang);
    const notes = [];

    if (IS_TMDB) {
      // value puede ser texto nuestro que Firefox restaura; defaultValue es lo que hay en TMDB. Se miran los dos.
      const foreign = [overviewEl?.value, overviewEl?.defaultValue].some((v) => v?.trim() && !sameText(v, entry.overview));
      const stop = !entry.overview
        ? 'la fila no trae sinopsis'
        : !overviewEl
          ? 'esta página no es la edición es-ES'
          : foreign
            ? '⚠️ TMDB ya tiene otra sinopsis en es-ES: revísala, no se toca'
            : '';
      if (stop) return { ok: false, saveBtn: null, msg: stop, stopped: true };
    }

    if (langSelect) {
      const labelRe = lang === 'eng' ? /english|ingl[eé]s/i : /español|spanish/i;
      const opt = [...langSelect.options].find(
        (o) => o.value.toLowerCase() === lang || labelRe.test(o.text)
      );
      if (opt && langSelect.value !== opt.value) {
        langSelect.value = opt.value;
        langSelect.dispatchEvent(new Event('change', { bubbles: true }));
        notes.push(`idioma=${lang}`);
      }
    }

    let titleClash = false;
    if (entry.title) {
      if (IS_TMDB && titleEl?.value.trim() && !sameText(titleEl.value, entry.title)) {
        titleClash = true;
        notes.push('⚠️ TMDB ya tiene otro título: revísalo, no se toca');
      } else if (titleEl) {
        setNativeValue(titleEl, entry.title);
        notes.push('título OK');
      } else {
        notes.push('título NO encontrado');
      }
    }

    const MAX_OVERVIEW_LEN = 1000;
    let overviewTooLong = false;
    if (entry.overview) {
      if (overviewEl) {
        setNativeValue(overviewEl, entry.overview);
        if (entry.overview.length > MAX_OVERVIEW_LEN) {
          overviewTooLong = true;
          overviewEl.style.outline = '2px solid #f85149';
          overviewEl.style.outlineOffset = '2px';
          notes.push(`⚠️ sinopsis ${entry.overview.length}/${MAX_OVERVIEW_LEN} (supera el límite)`);
        } else {
          overviewEl.style.outline = '';
          notes.push(`sinopsis OK (${entry.overview.length}/${MAX_OVERVIEW_LEN})`);
        }
      } else {
        notes.push('sinopsis NO encontrada');
      }
    }

    const ok = (!entry.title || !!titleEl) && (!entry.overview || !!overviewEl) && !overviewTooLong && !titleClash;
    let saveBtn = null;
    if (ok) {
      const form = (overviewEl || titleEl)?.closest('form');
      const isIgnoredBtn = (el) =>
        /add\s+another|a[ñn]adir\s+otro|alias|cancel|delete|remove|reset/i.test(el.textContent || el.value || '');
      const candidates = form
        ? [...form.querySelectorAll('button[type="submit"], input[type="submit"], button:not([type="button"])')].filter(
            (el) => !el.disabled && isVisible(el) && !isIgnoredBtn(el)
          )
        : [];
      const submitCandidates = candidates.filter((el) => el.type === 'submit');
      saveBtn =
        candidates.find((el) => /\b(save|guardar|submit|update)\b/i.test((el.textContent || el.value || '').trim())) ||
        submitCandidates[submitCandidates.length - 1] ||
        null;
      if (saveBtn) {
        saveBtn.focus({ preventScroll: false });
        saveBtn.style.outline = '2px solid #3fb950';
        saveBtn.style.outlineOffset = '2px';
        notes.push('Save listo (Enter)');
      }
    }

    return {
      ok,
      saveBtn,
      msg: notes.join(' · ') || 'nada que rellenar',
    };
  }

  async function copyText(text, btn) {
    try {
      await navigator.clipboard.writeText(text);
      const prev = btn.textContent;
      btn.textContent = '¡Copiado!';
      setTimeout(() => (btn.textContent = prev), 1200);
    } catch {
      prompt('Copia manualmente:', text);
    }
  }

  // En TMDB, si la fila trae título, la clave lo incluye: añadirlo a una película ya hecha la vuelve a dejar pendiente.
  function doneKey({ id, title }, lang, entity) {
    if (IS_TMDB) return title ? `${id}:${title}` : String(id);
    const l = (lang || getActiveLang() || 'spa').toLowerCase();
    const ent = entity || getActiveEntity() || 'episode';
    if (ent === 'series') return `series:${l}:${id}`;
    return l === 'spa' ? String(id) : `${l}:${id}`;
  }

  function nextPending(queue, done, afterId) {
    const lang = getActiveLang();
    const ent = getActiveEntity();
    const startIdx = afterId ? queue.findIndex((x) => x.id === afterId) : -1;
    for (let i = startIdx + 1; i < queue.length; i++) {
      if (!done.has(doneKey(queue[i], lang, ent))) return queue[i];
    }
    for (let i = 0; i <= startIdx; i++) {
      if (!done.has(doneKey(queue[i], lang, ent))) return queue[i];
    }
    return null;
  }

  function buildNextUrl(nextId, epId, opts = {}) {
    const lang = getActiveLang();
    const ent = getActiveEntity();
    const slug = opts.seriesSlug !== undefined ? opts.seriesSlug : getActiveSlug();
    const onActiveSeriesPage = !!opts.onActiveSeriesPage;

    if (ent === 'movie') return tmdbEditUrl(nextId);

    if (ent === 'series') {
      const tpl = getTpl(lang, ent);
      if (tpl) return tpl.replace('{id}', nextId);
      return `https://thetvdb.com/series/${nextId}/translate`;
    }

    if (onActiveSeriesPage) {
      const curSeriesMatch = location.pathname.match(/^(\/series\/[^/]+)\/episodes\//);
      if (curSeriesMatch) {
        const suffix = getEpSuffix(lang);
        if (suffix) return `${location.origin}${curSeriesMatch[1]}/episodes/${nextId}${suffix}`;
      }
      if (epId && /translat|edit/i.test(location.href) && new RegExp(lang, 'i').test(location.href)) {
        return location.href.replace(new RegExp(`/${epId}(?=[/?#]|$)`), `/${nextId}`);
      }
    }

    const seriesTpl = getTpl(lang, ent, slug);
    if (seriesTpl) return seriesTpl.replace('{id}', nextId);
    return `https://thetvdb.com/dereferrer/episode/${nextId}`;
  }

  // ── Interfaz flotante ─────────────────────────────────────────────────────
  function buildUI() {
    let queue = loadQueue();
    let done = loadDone();
    let catalog = loadCatalog();
    const epId = currentTargetId(getActiveEntity());
    const byId = () => new Map(queue.map((x) => [x.id, x]));
    let entry = epId ? byId().get(epId) || null : null;

    const initialFields = entry ? findTranslationFields() : { titleEl: null, overviewEl: null };
    const onFormPage = !!(initialFields.titleEl || initialFields.overviewEl);
    const createBtn = entry ? findTmdbCreateButton() : null;
    if (entry && onFormPage) {
      sessionStorage.removeItem('tvdb_es_auto_open');
    }
    if (!IS_TMDB && entry && onFormPage && /translat|edit/i.test(location.href) && new RegExp(getActiveLang(), 'i').test(location.href)) {
      const tpl = location.href.replace(new RegExp(`/${epId}(?=[/?#]|$)`), '/{id}');
      saveTpl(tpl, getActiveLang(), getActiveEntity());
    } else if (entry && !onFormPage && getActiveEntity() === 'episode') {
      const m = location.pathname.match(/^(\/series\/[^/]+)\/episodes\//);
      const suffix = getEpSuffix(getActiveLang());
      if (m && suffix) {
        saveTpl(`${location.origin}${m[1]}/episodes/{id}${suffix}`, getActiveLang(), 'episode');
      }
    }

    const alreadyDone = entry ? done.has(doneKey(entry, getActiveLang(), getActiveEntity())) : false;
    const onTranslateSubpage = /\/translate\b/i.test(location.pathname);
    if (entry && !onFormPage && !alreadyDone && !onTranslateSubpage && sessionStorage.getItem('tvdb_es_auto_open') === epId) {
      const hopKey = `tvdb_es_hopped_${epId}`;
      if (!sessionStorage.getItem(hopKey)) {
        let transLink = null;
        if (getActiveEntity() === 'episode') {
          const m = location.pathname.match(/^(\/series\/[^/]+)\/episodes\//);
          const suffix = getEpSuffix(getActiveLang());
          if (m && suffix) {
            transLink = `${location.origin}${m[1]}/episodes/${epId}${suffix}`;
          }
        }
        if (!transLink) transLink = findTranslationLink(epId);
        if (!transLink && getActiveEntity() === 'episode') {
          const m = location.pathname.match(/^(\/series\/[^/]+)\/episodes\//);
          if (m) transLink = `${location.origin}${m[1]}/episodes/${epId}/translate/${getActiveLang()}/0/single`;
        }
        if (transLink && transLink !== location.href) {
          sessionStorage.setItem(hopKey, '1');
          location.href = transLink;
          return;
        }
      }
      sessionStorage.removeItem('tvdb_es_auto_open');
    }

    const box = document.createElement('div');
    box.id = 'tvdb-es-generic-helper';
    Object.assign(box.style, {
      position: 'fixed',
      right: '16px',
      bottom: '16px',
      zIndex: '999999',
      width: '380px',
      maxWidth: '94vw',
      boxSizing: 'border-box',
      background: '#161b22',
      color: '#e6edf3',
      border: '1px solid #30363d',
      borderRadius: '10px',
      boxShadow: '0 8px 28px rgba(0,0,0,0.45)',
      fontFamily: 'system-ui, -apple-system, sans-serif',
      fontSize: '13px',
      padding: '10px 12px',
      lineHeight: '1.35',
    });

    const btnStyle =
      'cursor:pointer;border:1px solid #30363d;background:#21262d;color:#e6edf3;' +
      'border-radius:6px;padding:5px 9px;font-size:12px;font-weight:600;';
    const primaryStyle =
      'cursor:pointer;border:1px solid #2ea043;background:#238636;color:#fff;' +
      'border-radius:6px;padding:5px 10px;font-size:12px;font-weight:600;';
    const dangerStyle =
      'cursor:pointer;border:1px solid #da3633;background:#21262d;color:#f85149;' +
      'border-radius:6px;padding:5px 9px;font-size:12px;font-weight:600;';
    const inputStyle =
      'background:#0d1117;color:#e6edf3;border:1px solid #30363d;border-radius:6px;padding:5px 7px;font-size:12px;';

    let mode = queue.length === 0 ? 'github' : 'main'; // 'main' | 'github' | 'csv'
    let doneSeries = loadDoneSeries();
    let loadingNextSeries = false;

    function resolveActiveSlug() {
      const saved = getActiveSlug();
      if (saved && catalog.some((s) => s.slug === saved)) return saved;
      const byTitle = catalog.find((s) => s.title === getActiveSeries());
      return byTitle ? byTitle.slug : '';
    }

    function nextSeriesInCatalog() {
      if (!catalog.length) return null;
      const curSlug = resolveActiveSlug();
      const startIdx = curSlug ? catalog.findIndex((s) => s.slug === curSlug) : -1;
      for (let i = startIdx + 1; i < catalog.length; i++) {
        if (!doneSeries.has(catalog[i].slug)) return catalog[i];
      }
      for (let i = 0; i < startIdx; i++) {
        if (!doneSeries.has(catalog[i].slug)) return catalog[i];
      }
      return null;
    }

    function goNext(target, opts = {}) {
      if (!target) return;
      sessionStorage.setItem('tvdb_es_auto_open', target.id);
      sessionStorage.removeItem(`tvdb_es_hopped_${target.id}`);
      const switching = !!opts.switchingSeries;
      location.href = buildNextUrl(target.id, epId, {
        seriesSlug: resolveActiveSlug(),
        onActiveSeriesPage: !switching && !!entry,
      });
    }

    async function goNextSeries() {
      if (loadingNextSeries) return;
      const curSlug = resolveActiveSlug();
      if (curSlug && queue.length > 0 && doneInQueueCount() >= queue.length) {
        doneSeries.add(curSlug);
        saveDoneSeries(doneSeries);
      }
      let nextMeta = nextSeriesInCatalog();
      if (!nextMeta) {
        render(`¡Todas las ${UNIT}s del catálogo completadas!`, '#3fb950');
        return;
      }
      loadingNextSeries = true;
      try {
        while (nextMeta) {
          render(`Cargando siguiente ${UNIT}: ${nextMeta.title}…`, '#8b949e');
          const nextQueue = await fetchSeriesCSV(nextMeta);
          const nextLang = (nextMeta.lang || 'spa').toLowerCase();
          const nextEntity = nextMeta.entity === 'series' ? 'series' : 'episode';
          queue = nextQueue;
          saveQueue(queue);
          setActiveSeries(nextMeta.title);
          setActiveSlug(nextMeta.slug);
          setActiveLang(nextLang);
          setActiveEntity(nextEntity);

          const firstPending = nextQueue.find((x) => !done.has(doneKey(x, nextLang, nextEntity)));
          if (firstPending) {
            goNext(firstPending, { switchingSeries: true });
            return;
          }
          doneSeries.add(nextMeta.slug);
          saveDoneSeries(doneSeries);
          nextMeta = nextSeriesInCatalog();
        }
        render(`¡Todas las ${UNIT}s del catálogo completadas!`, '#3fb950');
      } catch (err) {
        render(`Error al cargar siguiente ${UNIT}: ${err.message}`, '#f85149');
      } finally {
        loadingNextSeries = false;
      }
    }

    function doneInQueueCount() {
      const lang = getActiveLang();
      const ent = getActiveEntity();
      return queue.filter((x) => done.has(doneKey(x, lang, ent))).length;
    }

    function render(statusMsg, statusColor) {
      entry = epId ? byId().get(epId) || null : null;
      const doneCount = doneInQueueCount();
      const nextItem = nextPending(queue, done, epId);

      if (isMinimized()) {
        box.style.width = 'auto';
        box.innerHTML = `
          <div style="display:flex;gap:8px;align-items:center">
            <strong style="font-size:12px">${SITE} ES (${doneCount}/${queue.length})</strong>
            <button id="th-expand" style="${btnStyle}">Abrir</button>
          </div>
        `;
        box.querySelector('#th-expand').addEventListener('click', () => {
          setMinimized(false);
          render();
        });
        return;
      }

      box.style.width = '380px';
      const header = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;gap:6px">
          <strong style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${
            entry ? `${entry.code} · ${entry.series || `${SITE} ${epId}`}` : getActiveSeries() || `${SITE} ES Helper`
          }</strong>
          <div style="display:flex;align-items:center;gap:4px;flex-shrink:0">
            <span style="color:#8b949e;font-size:12px">${doneCount}/${queue.length}</span>
            <button id="th-gh-tab" style="${btnStyle}" title="Cargar desde GitHub">GitHub</button>
            <button id="th-csv-tab" style="${btnStyle}" title="Pegar o abrir CSV">CSV</button>
            <button id="th-min" style="${btnStyle}" title="Minimizar">–</button>
          </div>
        </div>
      `;

      const bindHeader = () => {
        box.querySelector('#th-min').addEventListener('click', () => {
          setMinimized(true);
          render();
        });
        box.querySelector('#th-gh-tab').addEventListener('click', () => {
          mode = mode === 'github' ? 'main' : 'github';
          render();
        });
        box.querySelector('#th-csv-tab').addEventListener('click', () => {
          mode = mode === 'csv' ? 'main' : 'csv';
          render();
        });
      };

      // ── Vista GitHub ──────────────────────────────────────────────────────
      if (mode === 'github') {
        const activeSlug = resolveActiveSlug();
        const optionsHtml = catalog.length
          ? catalog
              .map(
                (s) =>
                  `<option value="${s.slug}" ${s.slug === activeSlug ? 'selected' : ''}>${
                    doneSeries.has(s.slug) ? '✓ ' : ''
                  }${s.title} (${s.episodes})</option>`
              )
              .join('')
          : '<option value="">(Pulsa Sincronizar para cargar index.json)</option>';

        box.innerHTML = `
          ${header}
          <div style="display:flex;gap:6px;margin-bottom:6px">
            <input id="th-repo-url" type="text" value="${getRepoRaw()}" style="${inputStyle};flex:1;min-width:0;width:0;font-size:11px" />
            <button id="th-sync" style="${btnStyle};flex-shrink:0">Sincronizar</button>
          </div>
          <div style="display:flex;gap:6px;margin-bottom:8px">
            <select id="th-series-sel" style="${inputStyle};flex:1;min-width:0;width:0;max-width:100%;overflow:hidden;text-overflow:ellipsis">${optionsHtml}</select>
            <button id="th-load-series" style="${primaryStyle};flex-shrink:0" ${catalog.length ? '' : 'disabled'}>Cargar</button>
          </div>
          <div style="font-size:11px;color:${statusColor || '#8b949e'};min-height:14px">${
            statusMsg || `Sincroniza index.json y elige una ${UNIT} para cargar su cola.`
          }</div>
        `;
        bindHeader();

        box.querySelector('#th-sync').addEventListener('click', async () => {
          setRepoRaw(box.querySelector('#th-repo-url').value);
          render('Sincronizando index.json…', '#8b949e');
          try {
            catalog = await fetchIndex();
            render(`Catálogo cargado: ${catalog.length} ${UNIT}s disponibles.`, '#3fb950');
          } catch (err) {
            render(`Error: ${err.message}`, '#f85149');
          }
        });

        box.querySelector('#th-load-series').addEventListener('click', async () => {
          const slug = box.querySelector('#th-series-sel').value;
          const meta = catalog.find((s) => s.slug === slug);
          if (!meta) return;
          render(`Descargando ${meta.file}…`, '#8b949e');
          try {
            queue = await fetchSeriesCSV(meta);
            saveQueue(queue);
            setActiveSeries(meta.title);
            setActiveSlug(meta.slug);
            setActiveLang(meta.lang || 'spa');
            setActiveEntity(meta.entity || 'episode');
            mode = 'main';
            const entLabel = IS_TMDB ? 'películas' : meta.entity === 'series' ? 'fichas de serie' : 'episodios';
            render(`Cargados ${queue.length} ${entLabel} de ${meta.title} (${(meta.lang || 'spa').toUpperCase()}).`, '#3fb950');
          } catch (err) {
            render(`Error: ${err.message}`, '#f85149');
          }
        });
        return;
      }

      // ── Vista CSV manual ──────────────────────────────────────────────────
      if (mode === 'csv') {
        box.innerHTML = `
          ${header}
          <div style="font-size:12px;color:#8b949e;margin-bottom:6px">
            Pega un CSV/JSON (columnas: <code>${IS_TMDB ? 'pelicula,anio,tmdb_id' : 'season_episode,tvdb_id'},titulo_es,sinopsis_es</code>) o abre archivo:
          </div>
          <textarea id="th-csv-text" rows="5" placeholder="${IS_TMDB ? 'pelicula,anio,tmdb_id' : 'season_episode,tvdb_id'},titulo_es,sinopsis_es"
            style="width:100%;box-sizing:border-box;${inputStyle};font-size:11px;font-family:monospace;margin-bottom:6px"></textarea>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
            <button id="th-load-replace" style="${primaryStyle}">Cargar</button>
            <button id="th-load-append" style="${btnStyle}">Añadir</button>
            <label style="${btnStyle};display:inline-block">
              Archivo…
              <input id="th-file" type="file" accept=".csv,.json,.txt" style="display:none" />
            </label>
            ${queue.length ? `<button id="th-clear" style="${dangerStyle}">Vaciar</button>` : ''}
          </div>
          <div style="font-size:11px;color:${statusColor || '#8b949e'}">${statusMsg || ''}</div>
        `;
        bindHeader();

        const handleImport = (raw, append) => {
          try {
            const parsed = parseInput(raw);
            if (!parsed.length) {
              render(`No se detectó ninguna fila válida con ${IS_TMDB ? 'tmdb_id' : 'tvdb_id'}.`, '#f85149');
              return;
            }
            if (append) {
              const map = new Map(queue.map((x) => [x.id, x]));
              for (const item of parsed) map.set(item.id, item);
              queue = [...map.values()];
            } else {
              queue = parsed;
              setActiveSeries(parsed[0]?.series || 'CSV manual');
            }
            saveQueue(queue);
            mode = 'main';
            render(`Cargados ${parsed.length} ${IS_TMDB ? 'películas' : 'episodios'} (cola total: ${queue.length}).`, '#3fb950');
          } catch (err) {
            render(`Error: ${err.message}`, '#f85149');
          }
        };

        const ta = box.querySelector('#th-csv-text');
        box.querySelector('#th-load-replace').addEventListener('click', () => handleImport(ta.value, false));
        box.querySelector('#th-load-append').addEventListener('click', () => handleImport(ta.value, true));
        box.querySelector('#th-file').addEventListener('change', (ev) => {
          const file = ev.target.files?.[0];
          if (!file) return;
          const reader = new FileReader();
          reader.onload = () => handleImport(String(reader.result || ''), false);
          reader.readAsText(file, 'utf-8');
        });
        box.querySelector('#th-clear')?.addEventListener('click', () => {
          queue = [];
          saveQueue(queue);
          setActiveSeries('');
          render('Cola vaciada.', '#8b949e');
        });
        return;
      }

      // ── Vista Principal (página fuera de la cola) ─────────────────────────
      if (!entry) {
        const nextSeriesMeta = !nextItem ? nextSeriesInCatalog() : null;
        box.innerHTML = `
          ${header}
          <div style="font-size:12px;color:${statusColor || '#8b949e'};margin-bottom:8px">
            ${statusMsg || 'Esta página no está en la cola activa.'}
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${
              nextItem
                ? `<button id="th-next" style="${primaryStyle}" title="Atajo: Alt+N">Ir al siguiente (${nextItem.code}) → [Alt+N]</button>`
                : nextSeriesMeta
                  ? `<button id="th-next-series" style="${primaryStyle};max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="Atajo: Alt+N">Siguiente ${UNIT} (${nextSeriesMeta.title}) → [Alt+N]</button>`
                  : `<span style="color:#3fb950">¡Todas las ${UNIT}s completadas!</span>`
            }
          </div>
        `;
        bindHeader();
        box.querySelector('#th-next')?.addEventListener('click', () => goNext(nextItem));
        box.querySelector('#th-next-series')?.addEventListener('click', () => goNextSeries());
        return;
      }

      // ── Vista Principal (episodio o serie en la cola) ─────────────────────
      const activeLang = getActiveLang();
      const activeEntity = getActiveEntity();
      const epDoneKey = doneKey(entry, activeLang, activeEntity);
      const isDone = done.has(epDoneKey);
      const nextSeriesMeta = !nextItem ? nextSeriesInCatalog() : null;
      const transLink = !onFormPage && !createBtn ? findTranslationLink(epId, activeLang) : null;
      const fichaUrl = IS_TMDB
        ? `https://www.themoviedb.org/movie/${epId}?language=es-ES`
        : activeEntity === 'series'
        ? `https://thetvdb.com/dereferrer/series/${epId}`
        : `https://thetvdb.com/dereferrer/episode/${epId}`;

      box.innerHTML = `
        ${header}
        <div style="background:#0d1117;border:1px solid #30363d;border-radius:6px;padding:8px;margin-bottom:8px">
          <div style="font-weight:600;color:#58a6ff;margin-bottom:4px" id="th-title"></div>
          <div style="color:#c9d1d9;max-height:95px;overflow:auto;font-size:12px" id="th-ov"></div>
        </div>
        <div id="th-status" style="font-size:11px;color:${statusColor || '#8b949e'};margin-bottom:8px;min-height:14px">
          ${statusMsg || (onFormPage ? `Formulario detectado (${activeLang.toUpperCase()}).` : createBtn ? 'TMDB pide crear antes la traducción al español.' : IS_TMDB ? 'Esta página no es la edición es-ES: pulsa «Abrir traducción».' : `Abre la traducción (${activeLang.toUpperCase()}) o pulsa el botón.`)}
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
          ${
            onFormPage
              ? `<button id="th-fill" style="${primaryStyle}">Rellenar</button>`
              : createBtn
                ? `<button id="th-create" style="${primaryStyle}">Crear traducción</button>`
              : transLink
                ? `<a href="${transLink}" style="${primaryStyle};text-decoration:none">Abrir traducción ${activeLang.toUpperCase()}</a>`
                : `<button id="th-fill" style="${primaryStyle}">Rellenar</button>`
          }
          <button id="th-copy-t" style="${btnStyle}">Copiar título</button>
          <button id="th-copy-o" style="${btnStyle}">Copiar sinopsis</button>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:6px">
          <button id="th-toggle-done" style="${btnStyle}">${isDone ? '✓ Hecho' : 'Marcar hecho'}</button>
          ${
            nextItem
              ? `<button id="th-next" style="${btnStyle}" title="Atajo: Alt+N">Siguiente (${nextItem.code}) → [Alt+N]</button>`
              : nextSeriesMeta
                ? `<button id="th-next-series" style="${primaryStyle};max-width:220px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${nextSeriesMeta.title} — Atajo: Alt+N">Sig. ${UNIT} (${nextSeriesMeta.title}) → [Alt+N]</button>`
                : `<span style="color:#3fb950;font-size:12px">¡Todo completado!</span>`
          }
          <a href="${fichaUrl}" style="color:#8b949e;font-size:11px;margin-left:auto">Ficha</a>
        </div>
        <label style="display:flex;align-items:center;gap:6px;font-size:11px;color:#8b949e;cursor:pointer;margin-bottom:3px">
          <input type="checkbox" id="th-auto" ${isAutoFill() ? 'checked' : ''} />
          Auto-rellenar al abrir formulario
        </label>
        <label style="display:flex;align-items:center;gap:6px;font-size:11px;color:#8b949e;cursor:pointer">
          <input type="checkbox" id="th-autosave" ${isAutoSave() ? 'checked' : ''} />
          Auto-guardar (4s) + siguiente auto (cualquier tecla/clic cancela)
        </label>
      `;

      box.querySelector('#th-title').textContent = entry.title || '(sin cambio de título)';
      box.querySelector('#th-ov').textContent = entry.overview || '(sin cambio de sinopsis)';
      bindHeader();

      const statusEl = box.querySelector('#th-status');
      box.querySelector('#th-fill')?.addEventListener('click', () => {
        cancelAutoSave();
        const res = fillForm(entry);
        statusEl.textContent = res.msg;
        statusEl.style.color = res.ok ? '#3fb950' : '#f85149';
      });
      box.querySelector('#th-create')?.addEventListener('click', () => {
        cancelAutoSave();
        createTranslation();
      });
      const btnT = box.querySelector('#th-copy-t');
      btnT.addEventListener('click', () => copyText(entry.title, btnT));
      const btnO = box.querySelector('#th-copy-o');
      btnO.addEventListener('click', () => copyText(entry.overview, btnO));
      box.querySelector('#th-toggle-done').addEventListener('click', () => {
        if (done.has(epDoneKey)) done.delete(epDoneKey);
        else done.add(epDoneKey);
        saveDone(done);
        render();
      });
      box.querySelector('#th-next')?.addEventListener('click', () => goNext(nextItem));
      box.querySelector('#th-next-series')?.addEventListener('click', () => goNextSeries());
      box.querySelector('#th-auto').addEventListener('change', (ev) => {
        setAutoFill(ev.target.checked);
      });
      box.querySelector('#th-autosave').addEventListener('change', (ev) => {
        setAutoSave(ev.target.checked);
        if (!ev.target.checked) cancelAutoSave('Auto-guardado desactivado.');
      });

      document.querySelectorAll('form').forEach((form) => {
        if (form.dataset.thHooked || (IS_TMDB && form.getAttribute('id') !== 'primary_facts_form')) return;
        form.dataset.thHooked = '1';
        form.addEventListener('submit', () => {
          cancelAutoSave();
          sessionStorage.removeItem('tvdb_es_auto_open');
          if (IS_TMDB) {
            confirmTmdbSave();
            return;
          }
          if (isAutoSave() && epId) sessionStorage.setItem('tvdb_es_just_saved', epId);
          done.add(doneKey(entry, getActiveLang(), getActiveEntity()));
          saveDone(done);
        });
      });
    }

    const AUTO_SAVE_SECONDS = 4;
    let autoSaveInterval = null;
    let autoSaveListeners = null;

    function cancelAutoSave(msg) {
      if (autoSaveInterval) {
        clearInterval(autoSaveInterval);
        autoSaveInterval = null;
      }
      if (autoSaveListeners) {
        for (const [evt, fn] of autoSaveListeners) {
          document.removeEventListener(evt, fn, true);
        }
        autoSaveListeners = null;
      }
      if (msg) {
        const st = box.querySelector('#th-status');
        if (st) {
          st.textContent = msg;
          st.style.color = '#d29922';
        }
      }
    }

    // Tras crearla, TMDB lleva a la edición o a la ficha; con auto_open, desde la ficha se salta a la edición.
    function createTranslation() {
      sessionStorage.setItem(`tvdb_es_created_${epId}`, '1');
      sessionStorage.setItem('tvdb_es_auto_open', epId);
      sessionStorage.removeItem(`tvdb_es_hopped_${epId}`);
      createBtn.click();
    }

    function scheduleAutoSave(saveBtn, baseMsg) {
      cancelAutoSave();
      if (!saveBtn || !isAutoSave()) return;
      let remaining = AUTO_SAVE_SECONDS;

      const updateStatus = () => {
        const st = box.querySelector('#th-status');
        if (st) {
          st.textContent = `${baseMsg} · ${createBtn ? 'Creándola' : 'Guardando'} en ${remaining}s… (cualquier tecla/clic cancela)`;
          st.style.color = '#d29922';
        }
      };

      const onUserInput = (ev) => {
        if (!ev.isTrusted) return;
        cancelAutoSave(createBtn ? 'Cancelado: pulsa «Crear traducción» para seguir.' : `${baseMsg} · Auto-guardado cancelado (revisa y pulsa Save/Enter).`);
      };

      const evts = ['keydown', 'mousedown', 'pointerdown', 'wheel', 'touchstart', 'input'];
      autoSaveListeners = evts.map((e) => [e, onUserInput]);
      for (const [evt, fn] of autoSaveListeners) {
        document.addEventListener(evt, fn, true);
      }

      updateStatus();
      autoSaveInterval = setInterval(() => {
        remaining -= 1;
        if (remaining <= 0) {
          cancelAutoSave();
          if (createBtn) {
            createTranslation();
            return;
          }
          const st = box.querySelector('#th-status');
          if (st) {
            st.textContent = 'Guardando automáticamente…';
            st.style.color = '#3fb950';
          }
          sessionStorage.removeItem('tvdb_es_auto_open');
          if (IS_TMDB) {
            saveBtn.click();
            confirmTmdbSave();
            return;
          }
          if (epId) sessionStorage.setItem('tvdb_es_just_saved', epId);
          done.add(doneKey(entry, getActiveLang(), getActiveEntity()));
          saveDone(done);
          saveBtn.click();
        } else {
          updateStatus();
        }
      }, 1000);
    }

    function markTmdbSaved() {
      sessionStorage.removeItem('tvdb_es_just_saved');
      done.add(doneKey(entry));
      saveDone(done);
      render('Guardado ✓ (comprobado en TMDB).', '#3fb950');
      scheduleAutoNext();
    }

    const savedInTmdb = (overview, title) =>
      sameText(overview, entry.overview) && (!entry.title || sameText(title, entry.title));

    // Relee la edición es-ES y solo da la película por hecha si TMDB devuelve nuestro texto.
    // Vale tanto si el guardado recarga la página (buildUI la retoma con just_saved) como si no.
    let confirming = false;
    async function confirmTmdbSave() {
      if (confirming || !epId || !entry) return;
      confirming = true;
      sessionStorage.setItem('tvdb_es_just_saved', epId);
      for (let i = 0; i < 3; i++) {
        await new Promise((r) => setTimeout(r, 2500));
        try {
          const res = await fetch(tmdbEditUrl(epId), { cache: 'no-store' });
          const page = res.ok ? new DOMParser().parseFromString(await res.text(), 'text/html') : null;
          if (page && savedInTmdb(page.querySelector('#es_ES_overview')?.value, page.querySelector('#es_ES_translated_title')?.value)) {
            markTmdbSaved();
            return;
          }
        } catch {
          // sin red o página a medio recargar: se reintenta
        }
      }
      confirming = false;
      sessionStorage.removeItem('tvdb_es_just_saved');
      render('No he podido confirmar que TMDB lo haya guardado. Compruébalo y pulsa «Marcar hecho».', '#f85149');
    }

    function scheduleAutoNext() {
      cancelAutoSave();
      if (!isAutoSave()) return;
      const nextItem = nextPending(queue, done, epId);
      const nextSeriesMeta = !nextItem ? nextSeriesInCatalog() : null;
      if (!nextItem && !nextSeriesMeta) {
        render(`¡Todas las ${UNIT}s completadas!`, '#3fb950');
        return;
      }
      const label = nextItem ? nextItem.code : `${UNIT} ${nextSeriesMeta.title}`;
      let remaining = 1;

      const onUserInput = (ev) => {
        if (!ev.isTrusted) return;
        cancelAutoSave(`Guardado ✓ · Auto-siguiente pausado (pulsa Alt+N para ir a ${label}).`);
      };

      const evts = ['keydown', 'mousedown', 'pointerdown', 'wheel', 'touchstart'];
      autoSaveListeners = evts.map((e) => [e, onUserInput]);
      for (const [evt, fn] of autoSaveListeners) {
        document.addEventListener(evt, fn, true);
      }

      const st = box.querySelector('#th-status');
      if (st) {
        st.textContent = `Guardado ✓ · Saltando a ${label} en ${remaining}s… (cualquier tecla/clic pausa)`;
        st.style.color = '#3fb950';
      }

      autoSaveInterval = setInterval(() => {
        remaining -= 1;
        if (remaining <= 0) {
          cancelAutoSave();
          if (nextItem) goNext(nextItem);
          else goNextSeries();
        }
      }, 1000);
    }

    render();
    document.body.appendChild(box);

    document.addEventListener('keydown', (ev) => {
      if (ev.altKey && !ev.ctrlKey && !ev.metaKey && !ev.shiftKey && ev.code === 'KeyN') {
        cancelAutoSave();
        const nextItem = nextPending(queue, done, epId);
        ev.preventDefault();
        if (nextItem) goNext(nextItem);
        else goNextSeries();
      }
    });

    const justSaved = IS_TMDB && !!entry && sessionStorage.getItem('tvdb_es_just_saved') === epId;
    // defaultValue es lo que envió TMDB; value puede ser texto sin guardar que Firefox restaura al recargar.
    if (IS_TMDB && entry && savedInTmdb(initialFields.overviewEl?.defaultValue, initialFields.titleEl?.defaultValue) && (justSaved || !alreadyDone)) {
      markTmdbSaved();
    } else if (justSaved) {
      render('Comprobando el guardado en TMDB…', '#8b949e');
      confirmTmdbSave();
    } else if (createBtn) {
      // Una vez por película: si TMDB vuelve a enseñar esta página, no se insiste.
      if (!alreadyDone && !sessionStorage.getItem(`tvdb_es_created_${epId}`)) {
        scheduleAutoSave(createBtn, 'TMDB pide crear antes la traducción al español');
      }
    } else if (entry && onFormPage && isAutoFill()) {
      sessionStorage.removeItem('tvdb_es_just_saved');
      setTimeout(() => {
        const res = fillForm(entry);
        const alreadyDoneNow = done.has(doneKey(entry, getActiveLang(), getActiveEntity()));
        if (res.ok && res.saveBtn && isAutoSave() && !alreadyDoneNow) {
          render(`Auto-rellenado (${res.msg}).`, '#3fb950');
          scheduleAutoSave(res.saveBtn, `Auto-rellenado (${res.msg})`);
        } else {
          render(res.stopped ? res.msg : `Auto-rellenado (${res.msg}). Revisa y pulsa Guardar.`, res.ok ? '#3fb950' : '#f85149');
        }
      }, 250);
    } else if (entry && !onFormPage && isAutoSave() && sessionStorage.getItem('tvdb_es_just_saved') === epId) {
      sessionStorage.removeItem('tvdb_es_just_saved');
      scheduleAutoNext();
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', buildUI);
  } else {
    buildUI();
  }
})();
