'use strict';

Object.assign(words, {
  local: ['Ukládá se na tomto počítači', 'Stored on this computer'],
  newRecording: ['Nahrát schůzku', 'Record a meeting'],
  meetLink: ['Vložte odkaz na Google Meet', 'Paste a Google Meet link'],
  join: ['Připojit Voice', 'Connect Voice'],
  joinTitle: ['Připojit Voice jako hosta', 'Join as a guest'],
  joinConfirm: ['Požádat o vstup', 'Request to join'],
  joinInfo: ['Hostitel musí vpustit hosta KESTIR Voice. Po přijetí se zaznamená obraz i zvuk schůzky. Přepis začne po skončení.', 'The host must admit KESTIR Voice. Once admitted, it records meeting video and audio. Transcription starts after the call.'],
  recordTab: ['Nahrát kartu Chromu', 'Record a Chrome tab'],
  tabMode: ['Co nahrávat z karty', 'What to record from the tab'],
  videoMode: ['Obraz a zvuk', 'Video and audio'],
  audioMode: ['Jen zvuk', 'Audio only'],
  microphone: ['Přidat můj hlas z mikrofonu', 'Include my microphone'],
  tabInfo: ['Vyberte kartu s hovorem a zapněte sdílení zvuku. Voice snímá obraz jen z vybrané karty. Kameru nezapíná.', 'Choose the meeting tab and share its audio. Voice captures video only from that tab. It does not turn on your camera.'],
  audioInfo: ['Vyberte kartu s hovorem a zapněte sdílení zvuku. Voice obraz karty neukládá.', 'Choose the meeting tab and share its audio. Voice does not save the tab’s video.'],
  micInfo: ['Mikrofon se nahrává, i když se ve schůzce ztlumíte.', 'Your microphone is recorded even when you mute yourself in the meeting.'],
  consentVideo: ['Potvrzuji, že všichni účastníci souhlasí se záznamem obrazu a zvuku vybrané karty a s přepisem.', 'I confirm that everyone consents to recording video and audio from the selected tab and to transcription.'],
  consentVideoMic: ['Potvrzuji, že všichni účastníci souhlasí se záznamem obrazu a zvuku vybrané karty, se záznamem mého hlasu z mikrofonu a s přepisem.', 'I confirm that everyone consents to recording video and audio from the selected tab, recording my microphone and transcribing the meeting.'],
  consentAudio: ['Potvrzuji, že všichni účastníci souhlasí s nahráváním zvuku vybrané karty a s přepisem.', 'I confirm that everyone consents to recording audio from the selected tab and to transcription.'],
  consentAudioMic: ['Potvrzuji, že všichni účastníci souhlasí se záznamem zvuku z vybrané karty i z mého mikrofonu a s přepisem.', 'I confirm that everyone consents to recording audio from the selected tab and my microphone and to transcription.'],
  tabOnly: ['Zvuk vybrané karty', 'Audio from the selected tab'],
  tabVideo: ['Obraz a zvuk vybrané karty', 'Video and audio from the selected tab'],
  tabSelect: ['Vybrat kartu', 'Choose tab'],
  tabTitle: ['Hovor v Chromu', 'Chrome call'],
  focusTab: ['Přepněte se do karty Voice a znovu klikněte na Vybrat kartu.', 'Return to the Voice tab and click Choose tab again.'],
  tabError: ['Nahrávání se nezdařilo. Zkontrolujte oprávnění Chromu a zkuste znovu vybrat kartu.', 'Could not record. Check Chrome permissions and select the tab again.'],
  noTabAudio: ['Vyberte kartu Chromu a povolte sdílení jejího zvuku.', 'Choose a Chrome tab and enable tab audio sharing.'],
  permissionDenied: ['Sdílení nebylo povoleno. Zkuste to znovu nebo zrušte nahrávání.', 'Sharing was not allowed. Try again or cancel.'],
  tabUnavailable: ['Pro záznam z karty otevřete Voice v Chromu na počítači.', 'Open Voice in desktop Chrome to record a tab.'],
  tab_busy: ['V jiné kartě Voice už probíhá nahrávání. Ukončete ho tam.', 'Voice is recording in another tab. Stop it there.'],
  invalid_meeting: ['Použijte odkaz ve tvaru https://meet.google.com/abc-defg-hij.', 'Use a link like https://meet.google.com/abc-defg-hij.'],
  admission_denied: ['Host nedostal přístup. Zkuste nahrát zvuk z karty s hovorem.', 'The guest was not admitted. Try recording audio from the meeting tab.'],
  timeout: ['Vypršel čas pro vstup. Zkontrolujte schůzku nebo nahrajte zvuk z karty.', 'Joining timed out. Check the meeting or record the tab instead.'],
  capture_timeout: ['Host vstoupil, ale Chrome nespustil záznam včas. Nahrajte přímo kartu s hovorem.', 'The guest joined but Chrome did not start recording in time. Record the meeting tab directly.'],
  unexpected_navigation: ['Google přesměroval hosta mimo schůzku. Zkontrolujte odkaz a přístup hostů nebo nahrajte kartu s hovorem.', 'Google redirected the guest away from the meeting. Check the link and guest access or record the meeting tab.'],
  join_failed: ['Záznam z Meetu se nepodařilo uložit. Zkontrolujte odkaz a přístup hostů. Můžete nahrát zvuk z karty.', 'No Meet recording was saved. Check the link and guest access, or record tab audio.'],
  joining: ['Voice čeká na vpuštění do schůzky', 'Voice is waiting to be admitted'],
  recording: ['Nahrávám', 'Recording'],
  leaveOpen: ['Nechte kartu Voice otevřenou až do uložení.', 'Keep Voice open until saved.'],
  guestRecording: ['Voice zaznamenává obraz a zvuk.', 'Voice is recording video and audio.'],
  finish: ['Ukončit a uložit', 'Finish and save'],
  discarded: ['Záznam se neuložil.', 'Recording discarded.'],
  processing: ['Ukládám záznam…', 'Saving recording…'],
  retrySave: ['Zkusit uložit znovu', 'Retry save'],
  save_pending: ['Záznam čeká na uložení. Otevřete archiv a zkuste uložení znovu.', 'Recording not saved yet. Open the archive to retry.'],
  recoveredTab: ['Nahrávání se přerušilo. Můžete uložit zachycenou část.', 'Recording stopped unexpectedly. You can save the captured portion.'],
  recoveredGuest: ['Záznam z Meetu čeká na uložení do archivu. Do té doby zůstane na počítači jako nešifrovaný dočasný soubor.', 'The Meet recording is waiting to be saved. Until then it remains on this computer as an unencrypted temporary file.'],
  recover: ['Uložit do archivu', 'Save to archive'],
  discardDraft: ['Zahodit záznam', 'Discard recording'],
  discardConfirm: ['Opravdu chcete trvale zahodit tento neuložený záznam?', 'Permanently discard this unsaved recording?'],
  noBackup: ['Průběžné ukládání se zastavilo. Nechte Voice otevřený až do uložení.', 'Recovery copies have stopped. Keep Voice open until you save.'],
  rescue: ['Stáhnout záznam', 'Download recording'],
  unsaved: ['Záznam se nepodařilo uložit do archivu. Před zavřením ho uložte nebo stáhněte.', 'The recording could not be saved to the archive. Save or download it before closing.'],
  expired: ['Přihlášení vypršelo. Znovu otevřete Voice přes ikonu aplikace.', 'Session expired. Reopen Voice from its desktop icon.'],
  network: ['Spojení s aplikací na počítači se přerušilo. Zkontrolujte, zda Voice běží.', 'Lost connection to the desktop app. Check that Voice is running.'],
  busy: ['Probíhá jiné nahrávání. Nejprve ho ukončete.', 'Another recording is in progress. Finish it first.'],
  archived: ['Záznam je v archivu', 'Recording saved'],
  open: ['Otevřít záznam', 'Open recording'],
  sample: ['Přepsat ukázku', 'Transcribe sample'],
  firstRecording: ['Nahrajte první schůzku nebo importujte soubor s nahrávkou či přepisem.', 'Record your first meeting or import a recording or transcript.'],
  sampleTitle: ['Ukázka hovoru v češtině a angličtině', 'Czech and English sample call'],
  sampleInfo: ['Krátká ukázka umělé řeči. Přepis proběhne na tomto počítači.', 'A short synthetic recording. Transcribed on this computer.'],
  exportText: ['Stáhnout přepis', 'Download transcript'],
  exportJSON: ['Exportovat JSON', 'Export JSON'],
  tabLimit: ['Nejvýše 3 hodiny nebo 240 MiB.', 'Up to 3 hours or 240 MiB.'],
  tabVideoLimit: ['Nejvýše 3 hodiny nebo 900 MiB.', 'Up to 3 hours or 900 MiB.'],
  forget: ['Zavřít bez uložení', 'Close without saving'],
  aborted: ['Záznam se přerušil. Ukládám zachycenou část.', 'Recording interrupted. Saving the recorded portion.'],
});
paths.download = 'M12 3v12m-5-5 5 5 5-5 M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4';
paths.lock = 'M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 14v3';

function download(blob, title, ext) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = (title.replace(/[^\p{L}\p{N} _.-]/gu, '_').slice(0, 76) || 'KESTIR Voice') + '.' + ext;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 60000);
}

function exportActions(item) {
  const {title, date, segments, notes} = item;
  function textFile() {
    const lines = [title, formatDate(date), item.firm || ''];
    if (item.partial) lines.push(t('partialInfo'));
    const line = row => '[' + clock(row.start) + '] ' + (row.gap ? t('gap') :
      [speakerName(row.speaker), row.text].filter(Boolean).join(' - '));
    for (const key of ['decisions', 'tasks']) {
      if (notes[key]?.length) lines.push('', t(key), ...notes[key].map(i => line(segments[i])));
    }
    lines.push('', t('transcript'), ...segments.map(line));
    download(new Blob([lines.join('\n') + '\n'], {type: 'text/plain;charset=utf-8'}), title, 'txt');
  }
  function jsonFile() {
    const doc = {title, date, partial: !!item.partial, segments, notes};
    download(new Blob([JSON.stringify(doc, null, 2)], {type: 'application/json'}), title, 'json');
  }
  return el('div', 'exports', button('secondary', textFile, icon('download'), t('exportText')),
    button('plain', jsonFile, t('exportJSON')));
}

async function saveRecording(blob, filename, title, language, partial = false) {
  const query = new URLSearchParams({filename, title, language, partial: partial ? '1' : '0'});
  if (filename === 'voice-tab.webm' || filename === 'voice-tab-video.webm') query.set('tab', '1');
  let res;
  try {
    res = await fetch('api/import?' + query, {
      method: 'POST', mode: 'same-origin', redirect: 'error', body: blob,
      headers: {'Content-Type': 'application/octet-stream', 'X-Meetings': '1'},
    });
  } catch { throw new Error('network'); }
  const doc = checkResponse(res.status, await res.json().catch(() => null));
  if (!doc.id) throw new Error('invalid');
  return doc.id;
}

function showDrafts(drafts) {
  const container = $('#drafts');
  container.hidden = !drafts.length;
  container.replaceChildren();
  for (const draft of drafts) {
    const error = el('p', 'notice error');
    error.hidden = true;
    error.setAttribute('role','alert');
    const actions = el('div', 'live-actions');
    const run = async action => {
      if (action === 'discard_draft' && !window.confirm(t('discardConfirm'))) return;
      actions.querySelectorAll('button').forEach(b => b.disabled = true);
      try {
        const result = await request('api/live', {action, id:draft.id});
        if (result.id) openMeeting(result.id);
        else await loadArchive();
        window.dispatchEvent(new Event('voice-recovered'));
      } catch (e) {
        actions.querySelectorAll('button').forEach(b => b.disabled = false);
        announce(error, errorText(e));
      }
    };
    actions.append(button('primary', () => run('recover'), t('recover')),
      button('plain', () => run('discard_draft'), t('discardDraft')));
    const label = draft.filename === 'meeting.webm' ? 'recoveredGuest' : 'recoveredTab';
    const info = el('div', 'live-info', el('h3', '', draft.title || t('tabTitle')),
      el('p','subtitle', formatDate(draft.date) + ' · ' + t(label)), error);
    container.append(el('div', 'sample', info, actions));
  }
}

function sampleRow() {
  const run = button('secondary', async () => {
    run.disabled = true;
    try {
      const file = await fetch('sample.wav', {mode: 'same-origin'});
      if (!file.ok) throw new Error('unavailable');
      const id = await saveRecording(await file.blob(), 'sample.wav', t('sampleTitle'), 'auto');
      if (run.isConnected) openMeeting(id);
    } catch (error) {
      run.disabled = false;
      announce($('#global-error'), errorText(error));
    }
  }, icon('media'), t('sample'));
  return el('div', 'sample', el('div', '', el('h3', '', t('sampleTitle')), el('p', 'subtitle', t('sampleInfo'))), run);
}

(() => {
  const form = $('#permission-form'), consent = $('#consent'), confirm = $('#confirm');
  const box = $('#ongoing'), address = $('#meet'), tabButton = $('#start-tab');
  const video = $('#tab-video'), audio = $('#tab-audio'), mic = $('#mic');
  const api = body => request('api/live', body);
  let mode, url, remote = {status: 'idle'}, tab, waiting = false, timer, sequence = 0;
  window.voiceInMemory = () => Boolean(tab);
  window.addEventListener('beforeunload', e => {
    if (tab) { e.preventDefault(); e.returnValue = true; }
  });
  const active = s => ['recording','joining','silent','stopping','processing','tab_busy'].includes(s);
  function paint() {
    const data = tab || remote, s = data.status;
    const locked = !!tab || active(s);
    $('#start').hidden = locked;
    $('#logout').disabled = locked || waiting;
    box.hidden = s === 'idle';
    box.replaceChildren();
    if (box.hidden) return;
    const heading = el('h2', '', data.title || t('newRecording'));
    const info = el('div', 'live-info', heading);
    const actions = el('div', 'live-actions');
    const message = el('p', 'subtitle');
    message.setAttribute('role','status');
    box.classList.toggle('is-recording', ['recording', 'silent'].includes(s));
    if (s === 'recording' || s === 'silent') {
      heading.prepend(el('span', 'record-light'));
      if (tab) {
        message.append(t(tab.video ? 'tabVideo' : 'tabOnly') + '. ',
          tab.mic ? t('micInfo') + ' ' : '', t('leaveOpen'));
      } else message.append(t(s === 'silent' ? 'silent' : 'guestRecording'));
      if (tab) heading.append(el('span', 'elapsed', clock((Date.now() - tab.started) / 1000)));
      const finish = button('primary', () => tab ? tab.handle.stop() : change('finish'), icon('stop'), t('finish'));
      finish.id = 'finish';
      actions.append(finish);
    } else if (s === 'unsaved') {
      message.textContent = t('unsaved') + ' ' + errorText(data.failure);
      actions.append(button('primary', saveTab, t('retrySave')),
        button('secondary', () => download(tab.blob, tab.title, 'webm'), t('rescue')));
    } else if (s === 'ready') {
      message.textContent = t('archived');
      actions.append(button('primary', () => { openMeeting(data.item); change('dismiss'); }, t('open')));
    } else if (s === 'failed') {
      message.textContent = t(data.error) || t('join_failed');
    } else {
      message.textContent = data.partial ? t('aborted') : t(s);
    }
    if (['recording','joining','silent','unsaved'].includes(s) || (!tab && s === 'processing')) {
      const stop = button('secondary stop', () => tab ? discardTab() : change('discard'), t(s === 'unsaved' ? 'forget' : 'stop'));
      stop.id = 'discard';
      actions.append(stop);
    } else if (!locked) {
      actions.append(label(button('icon', () => change('dismiss'), icon('close')), t('close')));
    }
    if (waiting) actions.querySelectorAll('button').forEach(b => b.disabled = true);
    info.append(message);
    box.append(info, actions);
  }

  function showRemote(data) {
    const changed = JSON.stringify(data) !== JSON.stringify(remote);
    remote = data;
    if (tab || !changed) return;
    paint();
    if ((data.status === 'ready' || data.error === 'save_pending' || data.status === 'idle') && view === 'archive') loadArchive({quiet: true});
  }
  function plan() {
    clearTimeout(timer);
    if (!tab) timer = setTimeout(poll, active(remote.status) ? 1400 : 12000);
  }
  async function poll() {
    if (tab || waiting) return;
    const key = ++sequence;
    try {
      const data = await api();
      if (key !== sequence) return;
      showRemote(data);
      announce($('#live-connection'), '');
    } catch (error) {
      if (key === sequence) announce($('#live-connection'), errorText(error));
    } finally { if (key === sequence) plan(); }
  }
  async function change(action) {
    if (waiting || tab) return;
    ++sequence;
    waiting = true;
    paint();
    try {
      showRemote(await api({action, id:remote.id}));
      announce($('#live-connection'), '');
    } catch (error) { announce($('#live-connection'), errorText(error)); }
    finally { waiting = false; paint(); plan(); }
  }

  function describeCapture() {
    const isTab = mode === 'tab';
    $('#event-title').textContent = isTab ? t(video.checked ? 'tabVideoLimit' : 'tabLimit') : url;
    $('#capture-explainer').textContent = isTab ?
      [t(video.checked ? 'tabInfo' : 'audioInfo'), mic.checked && t('micInfo'), t('leaveOpen')].filter(Boolean).join(' ') :
      t('joinInfo');
    $('#consent-text').textContent = t(isTab ?
      (video.checked ? 'consentVideo' : 'consentAudio') + (mic.checked ? 'Mic' : '') : 'consent');
  }
  function openForm(kind) {
    if (tab || waiting || active(remote.status)) return;
    mode = kind;
    form.reset();
    confirm.disabled = true;
    $('#include-mic').hidden = $('#tab-mode').hidden = kind !== 'tab';
    if (kind === 'tab') {
      video.disabled = !VoiceTab.available(true);
      audio.disabled = !VoiceTab.available(false);
      (video.disabled ? audio : video).checked = true;
    }
    describeCapture();
    $('#permission-title').textContent = t(kind === 'tab' ? 'recordTab' : 'joinTitle');
    confirm.textContent = t(kind === 'tab' ? 'tabSelect' : 'joinConfirm');
    announce($('#live-error'), '');
    permission.showModal();
  }
  address.oninput = () => { announce($('#meet-error'), ''); address.removeAttribute('aria-invalid'); };
  $('#meet-form').onsubmit = e => {
    e.preventDefault();
    let raw = address.value.trim();
    if (/^[a-z]{3}-[a-z]{4}-[a-z]{3}$/i.test(raw)) raw = 'meet.google.com/' + raw;
    if (/^meet\.google\.com\//i.test(raw)) raw = 'https://' + raw;
    const match = /^https:\/\/meet\.google\.com\/(?:meet\/)?([a-z]{3}-[a-z]{4}-[a-z]{3})\/?(?:\?[^#\s]*)?$/i.exec(raw);
    if (!match) {
      announce($('#meet-error'), t('invalid_meeting'));
      address.setAttribute('aria-invalid', 'true');
      address.focus();
      return;
    }
    url = 'https://meet.google.com/' + match[1].toLowerCase();
    address.value = url;
    openForm('join');
  };
  tabButton.onclick = () => {
    if (!VoiceTab.available(true) && !VoiceTab.available(false)) return announce($('#meet-error'), t('tabUnavailable'));
    openForm('tab');
  };
  video.onchange = audio.onchange = mic.onchange = () => {
    consent.checked = false;
    confirm.disabled = true;
    describeCapture();
  };
  consent.onchange = () => { confirm.disabled = !consent.checked || waiting; };
  permission.oncancel = e => { if (waiting) e.preventDefault(); };

  function release(session, clear = true) {
    clearInterval(session.heartbeat);
    clearInterval(session.tick);
    if (session.lease) {
      session.writes.then(() => api({action:'release',lease:session.lease,clear})).catch(() => {});
    }
    tab = null;
    remote = {status:'idle'};
    announce($('#live-connection'), '');
    paint();
    plan();
  }
  function discardTab() {
    if (tab.handle) { tab.discarded = true; tab.handle.discard(); }
    else if (tab.status === 'unsaved') release(tab);
  }
  // The backend writes fragments in order. Never append after a failed write.
  function checkpoint(session, data) {
    session.writes = session.writes.then(async () => {
      if (session.discarded || session.backupFailed) return;
      const res = await fetch('api/checkpoint', {method:'POST', mode:'same-origin', redirect:'error', body:data,
        headers:{'X-Meetings':'1', 'X-Voice-Lease':session.lease, 'X-Voice-Index':String(session.index++)}});
      checkResponse(res.status, await res.json().catch(() => null));
    }).catch(error => {
      session.backupFailed = true;
      if (tab !== session) return;
      announce($('#live-connection'), t('noBackup'));
      if (error.message === 'conflict') session.handle?.interrupt();
    });
  }
  async function saveTab() {
    const session = tab;
    if (!session?.blob || session.status === 'processing') return;
    session.status = 'processing';
    paint();
    try {
      await session.writes;
      const filename = session.video ? 'voice-tab-video.webm' : 'voice-tab.webm';
      const id = await saveRecording(session.blob, filename, session.title, session.language, session.partial);
      release(session);
      search.value = '';
      searchControls();
      openMeeting(id);
    } catch (error) {
      session.failure = error;
      session.status = 'unsaved';
      paint();
    }
  }
  async function beginTab(details) {
    const session = tab = {...details, status:'starting', video:video.checked, mic:mic.checked, title:details.title || t('tabTitle'),
      writes:Promise.resolve(), index:0};
    try {
      const {lease} = await api({action:'tab', consent:true, video:session.video, language:session.language, title:session.title});
      session.lease = lease;
      if (!permission.open) throw new Error('permissionDenied');
      session.heartbeat = setInterval(async () => {
        try { await api({action:'renew',lease}); }
        catch (error) {
          if (tab === session) {
            announce($('#live-connection'), errorText(error) + ' ' + t('leaveOpen'));
            if (error.message === 'conflict') session.handle?.interrupt();
          }
        }
      }, 20000);
      session.handle = await VoiceTab.start({video:session.video, mic:session.mic,
        onChunk:data => checkpoint(session, data), onEnd(blob, reason) {
        if (tab !== session) return;
        session.handle = null;
        clearInterval(session.tick);
        if (!blob) {
          release(session, !!session.discarded);
          if (reason !== 'discarded') announce($('#global-error'), t('tabError'));
          return;
        }
        session.blob = blob;
        session.partial = ['error', 'limit', 'ended'].includes(reason);
        saveTab();
      }});
      session.started = Date.now();
      session.status = 'recording';
      session.tick = setInterval(() => {
        const node = $('.elapsed');
        if (node) node.textContent = clock((Date.now() - session.started) / 1000);
      }, 1000);
    } catch (error) {
      release(session);
      throw error;
    }
  }
  form.onsubmit = async e => {
    e.preventDefault();
    if (waiting || !consent.checked || tab) return;
    waiting = true;
    ++sequence;
    const details = {title:$('#live-title').value.trim(),language:$('#event-language').value};
    announce($('#live-error'), '');
    $('#permission-fields').disabled = true;
    form.querySelectorAll('button').forEach(b => b.disabled = true);
    try {
      if (mode === 'tab') await beginTab(details);
      else {
        showRemote(await api({...details,action:'join',url,consent:true}));
        address.value = '';
      }
      permission.close();
      window.scrollTo(0,0);
    } catch (error) {
      announce(permission.open ? $('#live-error') : $('#global-error'), errorText(error));
    } finally {
      waiting = false;
      $('#permission-fields').disabled = false;
      form.querySelectorAll('button').forEach(b => b.disabled = false);
      confirm.disabled = !consent.checked;
      paint();
      plan();
    }
  };
  window.addEventListener('voice-locale', () => {
    $('.on-device').prepend(icon('lock'));
    if (!$('#meet-error').hidden) announce($('#meet-error'), t(address.hasAttribute('aria-invalid') ? 'invalid_meeting' : 'tabUnavailable'));
    paint();
  });
  window.addEventListener('pagehide', () => {
    if (!tab?.lease) return;
    // Keep confirmed fragments when the page is reloaded or the tab disappears.
    const body = JSON.stringify({action:'release', lease:tab.lease, clear:!!tab.discarded});
    fetch('api/live', {method:'POST', headers:postHeaders, keepalive:true, body, mode:'same-origin'}).catch(() => {});
    tab = null;
  });
  window.addEventListener('voice-recovered', poll);
  window.addEventListener('focus', poll);
  window.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
  translate();
  $('.on-device').prepend(icon('lock'));
  route();
  poll();
})();

// Two interlaced ribbons drawn with the same stroke width at every viewport.
(() => {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 510 280');
  svg.setAttribute('preserveAspectRatio', 'none');
  for (let i=0; i<56; i++) {
    const f=i/55, path=document.createElementNS(ns, 'path');
    let d='';
    for (let x=0; x<=514; x+=2) {
      const bell = (center, width) => Math.exp(-(((x-center)/width)**2));
      const y = 142 + (f-.5)*8 + 34*bell(94+64*f,43) - (72+44*f)*bell(197+132*f,55+8*f)
        + (105-46*f)*bell(300-119*f,54) + (40+70*f)*bell(421+28*f,64) - 87*bell(537-119*f,45);
      d+=(x ? 'L' : 'M')+x+' '+y.toFixed(1);
    }
    path.setAttribute('d', d);
    path.setAttribute('fill', 'none');
    path.setAttribute('stroke', i<28 ? '#ad91d3' : '#e5d7fa');
    path.setAttribute('opacity', String(.38+.45*Math.abs(2*f-1)));
    path.setAttribute('stroke-width', '1');
    svg.append(path);
  }
  $('.sound-print').append(svg);
})();
