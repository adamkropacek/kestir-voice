'use strict';

const $ = selector => document.querySelector(selector);
const all = selector => document.querySelectorAll(selector);
const words = {
  archive: ['Archiv', 'Archive'],
  archiveTitle: ['Archiv schůzek', 'Meeting archive'],
  logout: ['Odhlásit se', 'Sign out'],
  interfaceLanguage: ['Jazyk rozhraní', 'Interface language'],
  back: ['Zpět do archivu', 'Back to archive'],
  import: ['Importovat soubor', 'Import file'],
  importTitle: ['Import schůzky', 'Import a meeting'],
  find: ['Hledat v přepisech, názvech a firmách', 'Search transcripts, titles and companies'],
  shortFind: ['Přepis, název nebo firma', 'Transcript, title or company'],
  findHere: ['Hledat v přepisu', 'Search transcript'],
  prev: ['Předchozí výskyt', 'Previous match'],
  next: ['Další výskyt', 'Next match'],
  clear: ['Vymazat hledání', 'Clear search'],
  refresh: ['Obnovit', 'Refresh'],
  loading: ['Načítám schůzky…', 'Loading meetings…'],
  searching: ['Hledám…', 'Searching…'],
  results: ['Nalezené schůzky', 'Matching meetings'],
  recent: ['Nejnovější schůzky', 'Recent meetings'],
  noResults: ['Žádná schůzka neodpovídá dotazu', 'No matching meetings'],
  searchHelp: ['Zkuste kratší výraz nebo jméno mluvčího.', 'Try a shorter phrase or the name of a speaker.'],
  empty: ['Archiv je zatím prázdný', 'Your archive is empty'],
  addFirst: ['Vyzkoušejte přepis na ukázce české a anglické řeči.', 'Try a short sample in Czech and English.'],
  addJSON: ['Importujte přepis z tl;dv ve formátu JSON.', 'Import a tl;dv transcript in JSON format.'],
  stop: ['Zastavit bez uložení', 'Stop and discard'],
  silent: ['Minutu bez zvuku. Zkontrolujte přenos v Meetu.', 'No sound for a minute. Check the audio in Meet.'],
  partial: ['Neúplný záznam', 'Partial recording'],
  partialInfo: ['Nahrávání se přerušilo. V archivu je jen část hovoru.', 'Recording was interrupted. Only part of the call was saved.'],
  close: ['Zavřít', 'Close'],
  cancel: ['Zrušit', 'Cancel'],
  meetingTitle: ['Název schůzky', 'Meeting title'],
  firm: ['Firma', 'Company'],
  optional: ['Nepovinné', 'Optional'],
  fromFile: ['Převzít ze souboru', 'Use file title'],
  selectFile: ['Vyberte soubor nebo ho sem přetáhněte', 'Choose a file or drop it here'],
  fileTypes: ['Zvuk nebo video do 1 GB, JSON z tl;dv do 16 MB', 'Audio or video up to 1 GB, tl;dv JSON up to 16 MB'],
  jsonOnly: ['Nahrávky teď nelze přepisovat. Vyberte JSON z tl;dv do 16 MB.', 'Transcription is unavailable. Select a tl;dv JSON file up to 16 MB.'],
  changeFile: ['Vybrat jiný soubor', 'Choose another file'],
  uploading: ['Nahrávám soubor…', 'Uploading file…'],
  saving: ['Ukládám schůzku…', 'Saving meeting…'],
  spokenLanguage: ['Jazyk schůzky', 'Meeting language'],
  auto: ['Automaticky (čeština a angličtina)', 'Auto (Czech and English)'],
  multi: ['Automaticky (CS, EN, SK, DE)', 'Auto (CS, EN, SK, DE)'],
  sk: ['Slovenština', 'Slovak'],
  de: ['Němčina', 'German'],
  cs: ['Čeština', 'Czech'],
  en: ['Angličtina', 'English'],
  untitled: ['Schůzka bez názvu', 'Untitled meeting'],
  transcript: ['Přepis', 'Transcript'],
  transcriptOnly: ['Pouze přepis', 'Transcript only'],
  noMedia: ['K tomuto přepisu chybí nahrávka.', 'This transcript has no recording.'],
  no_speech: ['Nepodařilo se rozpoznat řeč. Zkontrolujte zvuk v nahrávce.', 'No speech detected. Check the audio in the recording.'],
  interrupted: ['Počítač přepis opakovaně přerušil. Originál zůstal uložený.', 'Transcription stopped several times. The original is safe.'],
  transcription: ['Přepis se nezdařil. Nahrávku si můžete přehrát nebo přepis zopakovat.', 'Transcription failed. Play the recording or retry.'],
  noSpeech: ['V přepisu není žádná řeč.', 'No speech in this transcript.'],
  recordingLabel: ['Nahrávka', 'Recording'],
  mediaError: ['Nahrávku se nepodařilo přehrát. Zkuste obnovit stránku.', 'The recording could not be played. Try reloading this page.'],
  notes: ['Zápis', 'Meeting notes'],
  summary: ['Shrnutí', 'Summary'],
  decisions: ['Rozhodnutí', 'Decisions'],
  tasks: ['Úkoly', 'Action items'],
  source: ['Přejít na úsek přepisu', 'Go to transcript segment'],
  play: ['Přehrát od', 'Play from'],
  gap: ['Možná mezera v přepisu', 'Possible transcript gap'],
  gapHelp: ['Zkontrolujte tento úsek v nahrávce.', 'Check this section in the recording.'],
  extracts: ['Vybrané úryvky z přepisu', 'Selected transcript excerpts'],
  noNotes: ['Přepis neobsahuje žádné vybrané úryvky.', 'No excerpts were selected from this transcript.'],
  noDecision: ['V přepisu jsme nenašli rozhodnutí.', 'No decisions detected.'],
  noTask: ['V přepisu jsme nenašli úkoly.', 'No action items detected.'],
  queued: ['Čeká na přepis', 'Queued for transcription'],
  transcribing: ['Probíhá přepis', 'Transcribing'],
  processing: ['Zpracovává se', 'Processing'],
  failed: ['Zpracování selhalo', 'Processing failed'],
  ready: ['V archivu', 'Archived'],
  retry: ['Zkusit znovu', 'Try again'],
  retryTranscript: ['Zopakovat přepis', 'Retry transcription'],
  background: ['Můžete se vrátit do archivu. Přepis poběží dál na tomto počítači.', 'You can return to the archive. Transcription will continue on this computer.'],
  voiceHelp: ['Čísla hlasů jsou odhady v rámci tohoto hovoru. U částek a termínů ověřte znění poslechem.', 'Voice numbers are estimates within this call. Check amounts and dates against the recording.'],
  starting: ['Bot se spouští', 'Bot starting'],
  joining: ['Bot se připojuje', 'Bot joining'],
  stopping: ['Nahrávání se zastavuje', 'Stopping recording'],
  recording: ['Nahrává se', 'Recording'],
  stopped: ['Nahrávání zastaveno', 'Recording stopped'],
  busy: ['Kapacita je obsazená', 'Capacity reached'],
  consent: ['Potvrzuji, že všichni účastníci této schůzky souhlasí s nahráváním a přepisem.', 'I confirm that all participants in this meeting consent to recording and transcription.'],
  low_disk: ['Na disku je málo místa. Nové soubory teď nelze přidávat.', 'Disk space is low. New uploads are paused.'],
  too_large: ['Soubor je příliš velký. Vyberte menší soubor.', 'The file is too large. Choose a smaller file.'],
  formats: ['Vyberte soubor JSON, MP4, M4A, WebM, MP3, WAV, OGG, FLAC nebo MOV.', 'Choose a JSON, MP4, M4A, WebM, MP3, WAV, OGG, FLAC or MOV file.'],
  invalid_transcript: ['Soubor JSON neobsahuje čitelný přepis s časovými údaji. Vyberte jiný export z tl;dv.', 'No readable transcript with timestamps was found in the JSON file. Choose another tl;dv export.'],
  invalid: ['Zkontrolujte formát souboru a zadané údaje.', 'Check the file format and the information you entered.'],
  uploadBusy: ['Jiný soubor se ještě nahrává. Zkuste to za chvíli.', 'Another upload is in progress. Try again shortly.'],
  unavailable: ['Služba je dočasně nedostupná. Zkuste to později.', 'The service is temporarily unavailable. Try again later.'],
  forbidden: ['K této akci nemáte přístup.', 'You do not have permission for this action.'],
  not_found: ['Schůzku se nepodařilo najít.', 'Meeting not found.'],
  conflict: ['Stav schůzky se změnil. Obnovte seznam.', 'Meeting status changed. Refresh the list.'],
  network: ['Spojení se serverem se přerušilo. Zkontrolujte připojení.', 'Connection lost. Check your internet connection.'],
  generic: ['Akci se nepodařilo dokončit. Zkuste to znovu.', 'Could not complete the action. Try again.'],
};

let locale = 'cs';
try { if (localStorage.getItem('kestir.meetings.locale') === 'en') locale = 'en'; } catch {}
const t = key => Object.hasOwn(words, key) ? words[key][locale === 'en' ? 1 : 0] : '';
const speakerName = value => /^Hlas [0-9]+$/.test(value) && locale === 'en' ? value.replace('Hlas', 'Voice') : /^Mluvčí [0-9]+$/.test(value) ? value.replace('Mluvčí', locale === 'cs' ? 'Úsek' : 'Turn') : value;
const errorText = error => t(error.message) || t('generic');
const paths = {
  link: 'M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7L12 5 M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7L12 19',
  archive: 'M3 4h18v5H3z M5 9v11h14V9 M10 13h4',
  logout: 'M10 4H4v16h6 M9 12h12m-5-5 5 5-5 5',
  search: 'M17.5 10.5a7 7 0 1 1-14 0 7 7 0 1 1 14 0z M15.5 15.5l5 5',
  plus: 'M5 12h14M12 5v14',
  close: 'M6 6l12 12M6 18 18 6',
  refresh: 'M20 5v6h-6 M20 11a8 8 0 1 0-2 6',
  back: 'M20 12H4 M10 6l-6 6 6 6',
  right: 'M9 5l7 7-7 7',
  up: 'M6 15l6-6 6 6',
  down: 'M6 9l6 6 6-6',
  media: 'M3 10v4m4-8v12m5-15v18m5-14v10m4-7v4',
  text: 'M6 3h9l4 4v14H5V3z M14 3v5h5 M9 12h6m-6 4h5',
  play: 'M7 4v16l12-8z',
  upload: 'M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4 M12 15V4m-5 5 5-5 5 5',
  stop: 'M5 5h14v14H5z',
  gap: 'M12 3 2 21h20L12 3z M12 9v5m0 3v.1',
};
function icon(name) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('class', 'glyph');
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', paths[name]);
  svg.append(path);
  return svg;
}
function el(tag, cls, ...children) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...children);
  return node;
}
function button(cls, action, ...children) {
  const node = el('button', cls, ...children);
  node.type = 'button';
  node.addEventListener('click', action);
  return node;
}
function label(node, text) {
  node.title = text;
  node.setAttribute('aria-label', text);
  return node;
}
function announce(target, message) {
  target.hidden = !message;
  target.textContent = message;
}
function translate() {
  document.documentElement.lang = locale;
  document.title = 'KESTIR Voice';
  all('[data-i]').forEach(node => { node.textContent = t(node.dataset.i); });
  all('[data-label]').forEach(node => label(node, t(node.dataset.label)));
  all('[data-placeholder]').forEach(node => { node.placeholder = t(node.dataset.placeholder); });
  all('[data-locale]').forEach(node => node.setAttribute('aria-pressed', node.dataset.locale === locale));
  search.placeholder = t(narrowSearch.matches ? 'shortFind' : 'find');
}
function empty(kind, title, help, action) {
  const contents = [el('span', 'illustration', icon(kind)), el('h2', '', title)];
  if (help) contents.push(el('p', '', help));
  if (action) contents.push(action);
  return el('div', 'empty', ...contents);
}
function formatDate(value, short = false) {
  const date = new Date(value);
  if (!value || Number.isNaN(date.valueOf())) return '';
  const opts = { day: 'numeric', month: short ? 'short' : 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' };
  return date.toLocaleString(locale === 'cs' ? 'cs-CZ' : 'en-GB', opts);
}
function clock(value) {
  const seconds = Math.max(0, Math.floor(Number(value) || 0));
  const pad = x => String(x).padStart(2, '0');
  return (seconds >= 3600 ? Math.floor(seconds / 3600) + ':' : '') + pad(Math.floor(seconds / 60) % 60) + ':' + pad(seconds % 60);
}
function meta(item, details = false) {
  const info = [item.firm, formatDate(item.date, !details)];
  if (details && item.duration) info.push(clock(item.duration));
  if (details && ['cs','en','sk','de'].includes(item.language)) info.push(t(item.language));
  return el('span', 'meta', ...info.filter(Boolean).map(s => el('span', '', s)));
}
function status(code) {
  const tone = ['recording', 'scheduled', 'joining', 'ready'].includes(code) ? 'green'
    : ['failed', 'changed', 'busy', 'partial'].includes(code) ? 'red' : 'grey';
  return el('span', 'status ' + tone, t(code) || t('processing'));
}

// Meeting text is untrusted. All excerpts, names and highlights are DOM text nodes.
const fold = value => String(value).normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase();
function annotated(value, query) {
  const fragment = document.createDocumentFragment();
  const text = String(value || '');
  const needles = [...new Set(fold(query.trim()).split(/\s+/).filter(Boolean))].sort((a,b) => b.length - a.length);
  const check = fold(text);
  if (!needles.some(needle => check.includes(needle))) {
    fragment.append(text);
    return fragment;
  }
  const offsets = [];
  let normalized = '', i = 0;
  for (const char of text) {
    const part = fold(char);
    for (let k = 0; k < part.length; k++) offsets.push(i);
    normalized += part;
    i += char.length;
  }
  offsets.push(i);
  let from = 0;
  while (from < normalized.length) {
    let at = normalized.length, length = 0;
    for (const needle of needles) {
      const match = normalized.indexOf(needle, from);
      if (match >= 0 && match < at) { at = match; length = needle.length; }
    }
    if (!length) break;
    fragment.append(text.slice(offsets[from], offsets[at]), el('mark', '', text.slice(offsets[at], offsets[at + length])));
    from = at + length;
  }
  fragment.append(text.slice(offsets[from]));
  return fragment;
}

const postHeaders = { 'X-Meetings': '1', 'Content-Type': 'application/json' };
function checkResponse(code, data) {
  if (code === 401) {
    if (!window.voiceInMemory?.()) location.replace('./');
    throw new Error('expired');
  }
  if (code >= 200 && code < 300 && data) return data;
  throw new Error(data?.error || ({ 403: 'forbidden', 404: 'not_found', 409: 'conflict', 413: 'too_large', 503: 'unavailable' })[code] || 'generic');
}
async function request(path, body) {
  const options = { credentials: 'same-origin', cache: 'no-store', mode: 'same-origin', redirect: 'manual' };
  if (body) Object.assign(options, { method: 'POST', headers: postHeaders, body: JSON.stringify(body) });
  let response;
  try { response = await fetch(path, options); } catch { throw new Error('network'); }
  if (response.type === 'opaqueredirect') {
    if (!window.voiceInMemory?.()) location.replace('./');
    throw new Error('forbidden');
  }
  const data = response.status === 204 ? {} : await response.json().catch(() => null);
  return checkResponse(response.status, data);
}

let capabilities, view, requestId = 0, pollTimer, searchTimer, openItem, selectedHit, savedScroll = 0;
const search = $('#search');
const narrowSearch = matchMedia('(max-width: 470px)');
narrowSearch.addEventListener('change', () => { search.placeholder = t(narrowSearch.matches ? 'shortFind' : 'find'); });
function capabilitiesFrom(data) {
  capabilities = { upload: data.upload, low_disk: data.low_disk };
  $('#disk').hidden = !data.low_disk;
  $('#open-import').disabled = !!data.low_disk;
}
function later(callback, delay = 9000) {
  clearTimeout(pollTimer);
  pollTimer = setTimeout(() => {
    if (document.hidden || document.querySelector('dialog[open]')) later(callback, delay);
    else callback();
  }, delay);
}
function showFailure(container, error, retry) {
  const msg = el('div', 'notice error', errorText(error), button('secondary', retry, t('retry')));
  msg.setAttribute('role', 'alert');
  container.replaceChildren(msg);
}
function openMeeting(id, hit) {
  savedScroll = window.scrollY;
  selectedHit = hit;
  location.hash = 'item/' + encodeURIComponent(id);
}
function renderMeeting(item, query) {
  const result = el('article', 'meeting');
  const name = el('span', 'meeting-name', annotated(item.title || t('untitled'), query));
  const head = button('meeting-open', () => openMeeting(item.id),
    el('span', 'type-icon' + (item.media ? ' recorded' : ''), icon(item.media ? 'media' : 'text')),
    el('span', 'meeting-text', name, meta(item)));
  const tags = el('span', 'tags');
  if (item.partial) tags.append(status('partial'));
  if (item.status !== 'ready') tags.append(status(item.status));
  else if (!item.media) tags.append(el('span', 'type-label', t('transcriptOnly')));
  if (item.duration) tags.append(el('span', 'duration', clock(item.duration)));
  head.append(tags, icon('right'));
  result.append(head);
  for (const hit of item.hits || []) {
    const line = el('span', 'quote');
    if (hit.speaker) line.append(el('strong', '', annotated(speakerName(hit.speaker), query)), ' ');
    line.append(annotated(hit.text, query));
    result.append(button('hit', () => openMeeting(item.id, hit),
      el('span', 'time', icon(item.media ? 'play' : 'text'), clock(hit.start)), line));
  }
  return result;
}
async function loadArchive({ restore = false, quiet = false } = {}) {
  const key = ++requestId;
  clearTimeout(pollTimer);
  clearTimeout(searchTimer);
  const query = search.value.trim();
  const out = $('#results');
  const heading = $('#results-label');
  if (!quiet) heading.textContent = query ? t('searching') : t('loading');
  out.setAttribute('aria-busy', 'true');
  try {
    const data = await request('api/list?q=' + encodeURIComponent(query));
    if (key !== requestId) return;
    capabilitiesFrom(data);
    showDrafts(data.drafts || []);
    const firstUse = !query && !data.items.length;
    $('#search-form').hidden = firstUse;
    $('.list-heading').hidden = firstUse;
    heading.textContent = (query ? t('results') : t('recent')) + ' (' + data.items.length + ')';
    if (data.items.length) out.replaceChildren(...data.items.map(item => renderMeeting(item, query)));
    else if (query) out.replaceChildren(empty('search', t('noResults'), t('searchHelp'), button('secondary', clearSearch, t('clear'))));
    else {
      heading.textContent = t('empty');
      if (data.low_disk) out.replaceChildren(el('p', 'subtitle', t('low_disk')));
      else if (data.sample) out.replaceChildren(sampleRow());
      else out.replaceChildren(el('p', 'subtitle', t('firstRecording')));
    }
    if (restore) window.scrollTo(0, savedScroll);
    if (data.items.some(item => ['queued', 'transcribing'].includes(item.status))) later(() => loadArchive({ quiet: true }));
  } catch (error) {
    if (key !== requestId) return;
    heading.textContent = '';
    $('.list-heading').hidden = false;
    showFailure(out, error, () => loadArchive());
  } finally { if (key === requestId) out.removeAttribute('aria-busy'); }
}
function searchControls() {
  $('#clear').hidden = !search.value;
  $('kbd').hidden = !!search.value;
}
function clearSearch() {
  search.value = '';
  searchControls();
  search.focus();
  loadArchive();
}
search.addEventListener('input', () => {
  requestId++;
  clearTimeout(pollTimer);
  clearTimeout(searchTimer);
  searchControls();
  searchTimer = setTimeout(loadArchive, 240);
});
$('#search-form').addEventListener('submit', event => { event.preventDefault(); loadArchive(); });
$('#clear').onclick = clearSearch;
$('#refresh').onclick = () => loadArchive();

function makePlayer(item) {
  const box = el('div', 'player');
  if (!item.media) {
    box.append(el('div', 'no-media', icon('text'), t('noMedia')));
    return { box, media: null };
  }
  const media = label(el(item.type?.startsWith('audio/') ? 'audio' : 'video'), t('recordingLabel'));
  media.controls = true;
  media.playsInline = true;
  media.preload = 'metadata';
  media.src = 'api/media/' + encodeURIComponent(item.id);
  media.addEventListener('loadedmetadata', () => { media.classList.toggle('audio', !media.videoWidth); });
  media.addEventListener('error', () => {
    const message = el('p', 'notice error', t('mediaError'));
    message.setAttribute('role', 'alert');
    box.replaceChildren(message);
  }, { once: true });
  box.append(media);
  return { box, media };
}

function notesPanel(item, go) {
  const panel = el('details', 'notes');
  const size = matchMedia('(max-width: 760px)');
  const adapt = () => { panel.open = !size.matches; };
  adapt();
  size.addEventListener('change', adapt);
  const cleanup = new MutationObserver(() => {
    if (!panel.isConnected) {
      size.removeEventListener('change', adapt);
      cleanup.disconnect();
    }
  });
  cleanup.observe($('#item'), {childList:true});
  panel.append(el('summary', '', t('notes'), icon('down')), el('p', 'subtitle', t('extracts')));
  const missing = { summary: 'noNotes', decisions: 'noDecision', tasks: 'noTask' };
  const cited = new Set([...(item.notes?.decisions || []), ...(item.notes?.tasks || [])]);
  for (const kind of Object.keys(missing)) {
    let indices = item.notes?.[kind] || [];
    if (kind === 'summary') {
      indices = indices.filter(i => !cited.has(i));
      if (!indices.length || (cited.size && item.segments.length <= 8)) continue;
      indices = indices.slice(0, Math.min(6, Math.ceil(item.segments.length / 4)));
    }
    const section = el('section', 'note-group', el('h3', '', t(kind)));
    for (const index of indices) {
      const row = item.segments[index];
      if (!row || row.gap) continue;
      const source = button('source', () => go(index, true),
        el('span', 'time', icon(item.media ? 'play' : 'text'), clock(row.start)),
        el('span', 'quote', row.speaker && !/^Mluvčí [0-9]+$/.test(row.speaker) ? el('strong', '', speakerName(row.speaker) + ' ') : '', row.text));
      source.title = t('source');
      section.append(source);
    }
    if (section.childElementCount === 1) section.append(el('p', 'subtitle', t(missing[kind])));
    panel.append(section);
  }
  return panel;
}

function transcript(item, media, hit) {
  const pane = el('section', 'transcript');
  const list = el('div', 'segments');
  const segments = item.segments || [];
  const input = label(el('input'), t('findHere'));
  input.type = 'search';
  input.id = 'in-text';
  input.maxLength = 180;
  input.autocomplete = 'off';
  input.placeholder = t('findHere');
  const heading = fold((item.title || '') + ' ' + (item.firm || ''));
  const searchWords = search.value.trim().split(/\s+/);
  const spoken = searchWords.filter(word => !heading.includes(fold(word)));
  input.value = (spoken.length ? spoken : searchWords).join(' ');
  const counter = el('span', 'matches');
  counter.setAttribute('role', 'status');
  const before = label(button('icon', () => step(-1), icon('up')), t('prev'));
  const after = label(button('icon', () => step(1), icon('down')), t('next'));
  const toolbar = el('div', 'search-bar mini', icon('search'), input, counter, before, after);
  const title = el('h2', '', t('transcript'));
  pane.append(title, toolbar, list);

  let active, current = 0, matches = [], follow = true;
  // Playback only moves the desktop transcript pane. Reading elsewhere suspends it.
  for (const event of ['wheel', 'touchstart', 'pointerdown', 'keydown']) {
    list.addEventListener(event, () => { follow = false; }, { passive: true });
  }
  function activate(index) {
    if (index === active) return;
    list.children[active]?.removeAttribute('aria-current');
    active = index;
    list.children[index]?.setAttribute('aria-current', 'true');
  }
  function go(index, play = false) {
    const row = list.children[index];
    if (!row) return;
    activate(index);
    row.scrollIntoView({ block: 'center', inline: 'nearest' });
    follow = play;
    if (play) row.focus({ preventScroll: true });
    if (!media || !play) return;
    const seek = () => { media.currentTime = Math.max(0, segments[index].start || 0); };
    if (media.readyState) seek();
    else media.addEventListener('loadedmetadata', seek, { once: true });
    // Autoplay may be disallowed after navigating from search. Seeking still works.
    media.play().catch(() => {});
  }
  function step(direction) {
    if (!matches.length) return;
    current = (current + direction + matches.length) % matches.length;
    counter.textContent = (current + 1) + ' / ' + matches.length;
    go(matches[current]);
  }
  const rows = segments.map((segment, index) => {
    const time = clock(segment.start);
    const stamp = media
      ? label(button('time', () => go(index, true), icon('play'), time), t('play') + ' ' + time)
      : el('span', 'time', time);
    const content = el('div', 'spoken');
    if (segment.gap) {
      content.append(el('strong', '', icon('gap'), t('gap')));
      if (media) content.append(el('p', '', t('gapHelp')));
    } else {
      const speaker = el('strong');
      const line = el('p');
      line.lang = segment.lang || (item.language === 'auto' ? '' : item.language) || '';
      content.append(speaker, line);
    }
    const row = el('div', segment.gap ? 'segment gap' : 'segment', stamp, content);
    row.tabIndex = -1;
    return row;
  });
  list.append(...rows);
  function paint(initial = false) {
    const query = input.value.trim(), needle = fold(query), terms = needle.split(/\s+/);
    matches = [];
    rows.forEach((row, i) => {
      const seg = segments[i];
      if (seg.gap) return;
      row.querySelector('strong').replaceChildren(annotated(speakerName(seg.speaker), query),
        el('small','lang', seg.lang === 'und' ? '?' : (seg.lang || '').toUpperCase()));
      row.querySelector('p').replaceChildren(annotated(seg.text, query));
      const line = fold((seg.speaker || '') + ' ' + seg.text);
      if (needle && terms.every(term => line.includes(term))) matches.push(i);
    });
    before.hidden = after.hidden = matches.length < 2;
    counter.textContent = needle ? '0 / 0' : '';
    current = Math.max(0, matches.indexOf(hit?.index));
    if (matches.length) {
      counter.textContent = (current + 1) + ' / ' + matches.length;
      if (!initial) go(matches[current]);
    }
  }
  paint(true);
  input.oninput = () => paint();
  input.onkeydown = event => {
    if (event.key === 'Enter') { event.preventDefault(); step(event.shiftKey ? -1 : 1); }
  };
  if (!segments.length) pane.replaceChildren(title, el('p', 'subtitle', t('noSpeech')));
  if (media) media.ontimeupdate = () => {
    const at = media.currentTime;
    let lo = 0, hi = segments.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (segments[mid].start <= at) lo = mid + 1;
      else hi = mid;
    }
    const index = lo && segments[lo - 1].end >= at ? lo - 1 : -1;
    if (index === active) return;
    activate(index);
    if (!follow || index < 0 || list.scrollHeight <= list.clientHeight) return;
    const row = rows[index].getBoundingClientRect(), frame = list.getBoundingClientRect();
    if (row.top < frame.top || row.bottom > frame.bottom) list.scrollTop += row.top - frame.top - 24;
  };
  if (hit && segments.length) {
    const index = Number.isInteger(hit.index) ? hit.index : segments.findIndex(seg => seg.start === hit.start);
    requestAnimationFrame(() => { if (pane.isConnected) go(index, true); });
  }
  return { pane, go };
}

function renderItem(item, hit) {
  const out = $('#item');
  const heading = el('h1', '', item.title || t('untitled'));
  heading.id = 'detail-title';
  heading.tabIndex = -1;
  const header = el('div', 'detail-head', heading, meta(item, true));
  const { box, media } = makePlayer(item);
  if (item.partial) header.append(el('p', 'notice error', t('partialInfo')));
  if (item.segments?.some(s => s.estimated)) header.append(el('p', 'subtitle', t('voiceHelp')));
  const body = el('div', 'detail-body', box);
  if (item.status === 'ready') {
    const { pane, go } = transcript(item, media, hit);
    body.append(notesPanel(item, go), pane);
  } else {
    const state = el('section', 'task-state', status(item.status));
    if (item.status === 'failed') {
      if (t(item.error)) state.append(el('p', 'subtitle', t(item.error)));
      if (item.media) {
        const retry = button('secondary', async () => {
          retry.disabled = true;
          try {
            await request('api/retry/' + encodeURIComponent(item.id), {});
            if (retry.isConnected) loadItem(item.id);
          } catch (error) {
            retry.disabled = false;
            announce($('#global-error'), errorText(error));
          }
        }, icon('refresh'), t('retryTranscript'));
        state.append(retry);
      }
    } else state.append(el('p', 'subtitle', t('background')));
    body.append(state);
  }
  out.replaceChildren(header, body);
  if (item.status === 'ready') header.append(exportActions(item));
}

async function loadItem(id, quiet = false) {
  const key = ++requestId;
  clearTimeout(pollTimer);
  const out = $('#item');
  if (!quiet) out.replaceChildren(el('p', 'subtitle', t('loading')));
  try {
    const item = await request('api/item/' + encodeURIComponent(id));
    if (key !== requestId) return;
    if (!quiet || item.status !== openItem?.status) {
      const player = quiet && out.querySelector('audio,video');
      const position = player?.currentTime || 0;
      const resume = player && !player.paused;
      const focused = player && player === document.activeElement;
      renderItem(item, selectedHit);
      const next = out.querySelector('audio,video');
      if (player && next) {
        next.currentTime = position;
        if (resume) next.play().catch(() => {});
        if (focused) next.focus({preventScroll: true});
      }
      selectedHit = null;
    }
    openItem = item;
    if (['queued', 'transcribing'].includes(item.status)) later(() => loadItem(id, true), 1800);
  } catch (error) {
    if (key === requestId) showFailure(out, error, () => loadItem(id));
  }
}

const importer = $('#importer');
const fileInput = $('#file');
const fileArea = $('#file-area');
let upload;
const isJson = file => file && /\.json$/i.test(file.name);
function updateFile() {
  const file = fileInput.files[0];
  const error = file && (file.size === 0 ? 'invalid'
    : !isJson(file) && !capabilities.upload ? 'jsonOnly'
    : !/\.(json|mp4|m4a|webm|mp3|wav|ogg|flac|mov)$/i.test(file.name) ? 'formats'
    : file.size > (isJson(file) ? 16 * 1024 ** 2 : 1024 ** 3) ? 'too_large' : '');
  announce($('#import-error'), error ? t(error) : '');
  $('#file-label').textContent = file?.name || t('selectFile');
  $('#file-help').textContent = file ? t('changeFile') : t(capabilities.upload ? 'fileTypes' : 'jsonOnly');
  $('#language-field').hidden = !capabilities.upload || !!isJson(file);
  $('#submit-import').disabled = !!error || !file;
  return !!file && !error;
}
$('#open-import').onclick = () => {
  $('#import-form').reset();
  fileInput.accept = '.json,application/json' + (capabilities.upload ? ',.webm,.m4a,.mp4,.mov,.wav,.mp3,.ogg,.flac' : '');
  $('#upload-status').hidden = true;
  updateFile();
  importer.showModal();
};
fileInput.onchange = updateFile;
fileArea.ondragover = event => { event.preventDefault(); fileArea.classList.add('over'); };
fileArea.ondragleave = () => fileArea.classList.remove('over');
fileArea.ondrop = event => {
  event.preventDefault();
  fileArea.classList.remove('over');
  if (upload || !event.dataTransfer.files.length) return;
  fileInput.files = event.dataTransfer.files;
  if (fileInput.files.length !== 1) fileInput.value = '';
  updateFile();
};
function sendFile(file) {
  const params = new URLSearchParams({
    filename: file.name,
    title: $('#meeting-title').value.trim(),
    language: isJson(file) ? 'auto' : $('#language').value,
    firm: $('#firm').value.trim(),
  });
  const progress = $('#progress'), message = $('#progress-text');
  $('#upload-status').hidden = false;
  progress.value = 0;
  message.textContent = t('uploading');
  return new Promise((resolve, reject) => {
    const xhr = upload = new XMLHttpRequest();
    xhr.open('POST', 'api/import?' + params);
    xhr.setRequestHeader('X-Meetings', '1');
    xhr.setRequestHeader('Content-Type', 'application/octet-stream');
    xhr.responseType = 'json';
    xhr.upload.onprogress = event => {
      if (!event.lengthComputable) return;
      progress.value = Math.round(100 * event.loaded / event.total);
      message.textContent = progress.value === 100 ? t('saving') : t('uploading') + ' ' + progress.value + ' %';
    };
    xhr.onload = () => {
      try { resolve(checkResponse(xhr.status, xhr.response)); } catch (error) { reject(error); }
    };
    xhr.onerror = () => reject(new Error('network'));
    xhr.onabort = () => reject(new DOMException('Aborted', 'AbortError'));
    xhr.send(file);
  });
}
importer.addEventListener('close', () => { if (upload) upload.abort(); });
$('#import-form').onsubmit = async event => {
  event.preventDefault();
  if (upload || !updateFile()) return;
  $('#import-fields').disabled = $('#submit-import').disabled = true;
  try {
    const data = await sendFile(fileInput.files[0]);
    if (data.id == null) throw new Error('invalid');
    importer.close();
    search.value = '';
    searchControls();
    openMeeting(data.id);
  } catch (error) {
    if (error.name !== 'AbortError') announce($('#import-error'), error.message === 'conflict' ? t('uploadBusy') : errorText(error));
  } finally {
    upload = null;
    $('#upload-status').hidden = true;
    $('#import-fields').disabled = $('#submit-import').disabled = false;
  }
};

const permission = $('#permission');
function route() {
  const key = location.hash.slice(1);
  const previous = view;
  clearTimeout(pollTimer);
  clearTimeout(searchTimer);
  requestId++;
  if (permission.open) permission.close();
  if (importer.open) importer.close();
  announce($('#global-error'), '');
  view = /^item\/[^/]+$/.test(key) ? 'detail' : 'archive';
  for (const id of ['archive', 'detail']) $('#' + id).hidden = view !== id;
  $('#item video, #item audio')?.pause();
  $('#item').replaceChildren();
  openItem = null;
  window.scrollTo(0, 0);
  if (view === 'archive') loadArchive({ restore: previous === 'detail' });
  if (view === 'detail') {
    let id;
    try { id = decodeURIComponent(key.slice(5)); } catch {}
    if (!id || id === '.' || id === '..' || id.includes('/')) { location.replace('#archive'); return; }
    loadItem(id);
  }
  if (previous) $(view === 'detail' ? '#back' : '#' + view + '-title').focus({ preventScroll: true });
}

$('#back').onclick = () => { location.hash = 'archive'; };
$('#logout').onclick = async () => {
  if (window.voiceInMemory?.()) return;
  $('#logout').disabled = true;
  try {
    const response = await fetch('./logout', { method: 'POST', headers: { 'X-Meetings': '1' }, credentials: 'same-origin', redirect: 'manual' });
    if (!response.ok && response.type !== 'opaqueredirect' && response.status !== 401) throw new Error('unavailable');
    location.replace('./');
  } catch { announce($('#global-error'), t('network')); }
  finally { $('#logout').disabled = false; }
};
all('[data-close]').forEach(node => { node.onclick = () => node.closest('dialog').close(); });
all('[data-icon]').forEach(node => node.append(icon(node.dataset.icon)));
all('[data-locale]').forEach(node => {
  node.onclick = () => {
    if (locale === node.dataset.locale) return;
    locale = node.dataset.locale;
    try { localStorage.setItem('kestir.meetings.locale', locale); } catch {}
    translate();
    window.dispatchEvent(new Event('voice-locale'));
    if (view === 'archive') loadArchive();
    else if (openItem) {
      const old = $('#item video, #item audio');
      const at = old?.currentTime, playing = old && !old.paused;
      renderItem(openItem);
      const media = $('#item video, #item audio');
      if (media && at) media.currentTime = at;
      if (media && playing) media.play().catch(() => {});
    }
  };
});
document.addEventListener('keydown', event => {
  if (event.key !== '/' || event.metaKey || event.ctrlKey || event.altKey || $('dialog[open]')) return;
  if (event.target.matches('input, select, textarea, [contenteditable]')) return;
  const field = view === 'archive' ? search : view === 'detail' ? $('#in-text') : null;
  if (field) { event.preventDefault(); field.focus(); }
});
window.addEventListener('hashchange', route);
window.addEventListener('pageshow', event => { if (event.persisted) location.reload(); });
history.scrollRestoration = 'manual';
