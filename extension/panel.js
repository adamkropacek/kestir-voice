"use strict";

globalThis.VoicePanel = (() => {
  const {canStop, room} = VoiceProtocol;
  const copy = {
    joining: ["Agent čeká na vstup", "Pokud vás Meet požádá o potvrzení, pusťte do schůzky hosta KESTIR Voice."],
    recording: ["Agent nahrává", "Nahrává se obraz a zvuk schůzky."],
    silent: ["Agent neslyší zvuk", "Ověřte v Meetu, že účastníci mluví a mají zapnutý mikrofon."],
    stopping: ["Agent ukončuje záznam", "Počkejte na potvrzení."],
    processing: ["Vzniká přepis", "Záznam se zpracovává na počítači."],
    ready: ["Záznam je připravený", "Najdete ho v aplikaci KESTIR Voice na počítači."],
    discarded: ["Nahrávání skončilo", "Agent záznam neuložil."],
    busy: ["Agent je na jiné schůzce", "Po jejím skončení můžete zkusit agenta připojit znovu."],
    failed: ["Agent hlásí chybu", "Podrobnosti najdete v aplikaci KESTIR Voice na počítači."],
    missing: ["Chybí propojení s počítačem", "Ověřte, že je na počítači nainstalované propojení pro toto rozšíření. Pak znovu zkontrolujte stav."],
    offline: ["Voice na počítači neodpovídá", "Spusťte aplikaci KESTIR Voice a znovu zkontrolujte stav."],
    incompatible: ["Verze Voice se liší", "Zkontrolujte, že rozšíření i propojení na počítači pocházejí ze stejné verze."],
    tab: ["Schůzka se změnila", "Vraťte se na kartu se schůzkou a otevřete rozšíření znovu."],
    host: ["Voice požadavek odmítl", "Zkontrolujte stav v aplikaci KESTIR Voice na počítači."],
    timeout: ["Voice zatím neodpověděl", "Před další akcí znovu zkontrolujte stav agenta."],
    noRoom: ["Otevřete schůzku v Meetu", "Až na kartě uvidíte konkrétní schůzku, otevřete rozšíření znovu."],
    skipped: ["Tentokrát bez agenta", "Pro tuto schůzku jste agenta odmítli. Připojit ho můžete ručně."],
    loading: ["Zjišťuji stav agenta…", ""]
  };

  const styles = `
    :host {
      all: initial !important;
      color-scheme: light !important;
      display: block !important;
      text-align: left !important;
      direction: ltr !important;
    }
    :host(.meet) {
      position: fixed !important;
      z-index: 2147483646 !important;
      right: max(12px,env(safe-area-inset-right)) !important;
      top: max(12px,env(safe-area-inset-top)) !important;
      width: min(348px, calc(100vw - 24px)) !important;
    }
    :host(.meet.small) { width: auto !important; max-width: calc(100vw - 24px) !important; }
    *, *::before, *::after { box-sizing: border-box; }
    section {
      color: #000;
      background: #fff;
      padding: 18px;
      font: 400 14px/1.45 KestirVoiceGeist, system-ui, sans-serif;
      letter-spacing: -.012em;
      -webkit-font-smoothing: antialiased;
      overflow-wrap: anywhere;
      max-height: 580px;
      overflow: auto;
      overscroll-behavior: contain;
    }
    :host(.meet) section {
      max-height: calc(100dvh - 24px);
      box-shadow: 0 1px 3px #0001, 0 10px 32px #0002;
      border: 1px solid #0001;
      border-radius: 18px;
    }
    header, footer, .actions, .status, .brand {
      display: flex;
      align-items: center;
    }
    header, footer { justify-content: space-between; gap: 8px; }
    .brand { gap: 6px; line-height: 1; font-size: 15px; }
    .brand img { border-radius: 5px; width: 23px; height: 23px; margin-right: 1px; }
    .brand b { font: 400 14px/1 KestirVoiceLogo, sans-serif; letter-spacing: .076em; }
    .brand span { color: #555; letter-spacing: -.025em; }
    .code { color: #636363; font-size: 12px; font-variant-numeric: tabular-nums; }
    h1 { font: inherit; margin: 15px 0 5px; font-size: 21px; line-height: 1.18; letter-spacing: -.04em; }
    p { margin: 0; color: #484848; text-wrap: pretty; }
    p + p { margin-top: 9px; }
    .consent { color: #282828; font-size: 13px; }
    .actions { margin-top: 16px; gap: 8px; flex-wrap: wrap; }
    button, a { color: inherit; cursor: pointer; font: inherit; font-size: 13px; }
    button {
      flex: 1 1 auto;
      background: #f3f3f3;
      padding: 10px 12px;
      min-height: 39px;
      line-height: 1.25;
      border-radius: 10px;
      border: none;
      transition: background-color .12s;
    }
    button:hover { background: #e8e8e8; }
    button.primary { background: #000; color: #fff; }
    button.primary:hover { background: #33383c; }
    button.discard { color: #8d223b; background: #f8e6ea; }
    button.discard:hover { background: #f1d2da; }
    button:disabled { opacity: .6; cursor: wait; }
    button:focus-visible, a:focus-visible { outline: 2px solid #3d2d4e; outline-offset: 3px; }
    .toggle { flex: 0 0 30px; border-radius: 50%; min-height: 30px; padding: 0; font-size: 18px; }
    .status { gap: 9px; }
    .status::before {
      content: "";
      flex: 0 0 9px;
      height: 9px;
      border-radius: 50%;
      background: #3d2d4e;
      box-shadow: 0 0 0 4px #ede7f5;
      margin-left: 4px;
    }
    .live::before { background: #193a29; box-shadow: 0 0 0 4px #dfeee4; }
    .warning::before { background: #a8304a; box-shadow: 0 0 0 4px #f8e6ea; }
    :host(.small) section { padding: 5px; border-radius: 999px; }
    button.compact { background: #fff; padding: 8px 11px; min-height: 34px; border-radius: 999px; }
    button.compact:hover { background: #f3f3f3; }
    footer { border-top: 1px solid #eaeaea; margin-top: 17px; padding-top: 13px; }
    footer a { text-underline-offset: 3px; text-decoration-color: #b6b6b6; }
    footer a:hover { text-decoration-color: #000; }
    footer span { color: #636363; font-size: 12px; }
    @media (max-width: 325px) {
      section { padding: 14px; }
      .actions { flex-direction: column; align-items: stretch; }
      .code { font-size: 11px; }
    }
    @media (prefers-reduced-motion: reduce) { button { transition: none; } }
  `;

  let fontsReady = false;
  function loadFonts() {
    if (fontsReady || !globalThis.FontFace || !document.fonts) return;
    fontsReady = true;
    const add = (name, file, options) => {
      const url = chrome.runtime.getURL("fonts/" + file + ".woff2");
      document.fonts.add(new FontFace(name, 'url("' + url + '")', {display:"swap", ...options}));
    };
    add("KestirVoiceGeist", "Geist-latin", {weight:"100 900", unicodeRange:"U+0000-00FF,U+2000-206F"});
    add("KestirVoiceGeist", "Geist-latin-ext", {weight:"100 900", unicodeRange:"U+0100-024F,U+0300-036F,U+1E00-1EFF"});
    add("KestirVoiceLogo", "KestirLogo", {});
  }

  function element(tag, label, cls) {
    const node = document.createElement(tag);
    if (label) node.textContent = label;
    if (cls) node.className = cls;
    return node;
  }

  function create({url, popup, tabId}) {
    const host = element("div");
    const shadow = host.attachShadow({mode:"closed"});
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(styles);
    shadow.adoptedStyleSheets = [sheet];
    const section = element("section");
    section.lang = "cs";
    section.setAttribute("aria-label", "KESTIR Voice");
    shadow.append(section);
    for (const type of ["keydown", "keyup", "keypress"]) {
      section.addEventListener(type, event => event.stopPropagation());
    }
    let timer, snapshot, previous, pending = false, disposed = false;
    let compact = false, forceRefresh = false, engaged = false;

    const current = () => !disposed && (popup || (room(location.href) === url && !document.hidden));
    const button = (label, cls, onPress, title) => {
      const node = element("button", label, cls);
      node.type = "button";
      if (title) {
        node.title = title;
        node.setAttribute("aria-label", title);
      }
      node.addEventListener("click", event => {
        if (!event.isTrusted || !current() || pending || !node.isConnected) return;
        onPress(event);
      });
      return node;
    };

    function detach() {
      if (host.parentNode) host.parentNode.removeChild(host);
    }

    function draw(state, force = false) {
      const key = JSON.stringify([state,compact]);
      if (!force && key === previous) return;
      previous = key;
      snapshot = state;

      const status = state.status;
      const active = canStop(status);
      const offer = status === "idle" || status === "failed" || status === "skipped";
      const autoPrompt = status === "idle" && state.prompt && state.mode !== "never";
      if (!popup && !active && !autoPrompt && !engaged) {
        detach();
        return;
      }
      if (active) engaged = true;
      if (!active && !autoPrompt && status === "idle") {
        engaged = false;
        if (!popup) { detach(); return; }
      }
      if (!active) compact = false;
      loadFonts();
      host.className = popup ? "popup" : compact ? "meet small" : "meet";
      const accent = status === "recording" ? "live" : status === "silent" || state.error ? "warning" : "";
      const [headline, detail] = copy[status] || copy.offline;
      const focus = shadow.activeElement?.textContent;
      section.replaceChildren();
      if (compact) {
        section.append(button(headline, "compact status " + accent, () => {
          compact = false; draw(state, true);
        }, "KESTIR Voice - " + headline + ". Rozbalit ovládání"));
      } else {
        const header = element("header");
        const brand = element("div", null, "brand");
        const icon = element("img");
        icon.src = chrome.runtime.getURL("icon.png");
        icon.alt = "";
        brand.append(icon, element("b", "KESTIR"), element("span", "Voice"));
        header.append(brand);
        if (!popup && active) {
          header.append(button("-", "toggle", () => { compact = true; draw(state); }, "Sbalit ovládání"));
        } else if (!popup && status !== "idle") {
          header.append(button("×", "toggle", () => {
            engaged = false; detach();
          }, "Zavřít oznámení"));
        } else if (url) {
          header.append(element("span", url.split("/").pop(), "code"));
        }
        section.append(header);
        const title = element("h1", status === "idle"
          ? (state.scheduled ? "Agent je naplánovaný" : "Připojit agenta k nahrávání?")
          : headline, active ? "status " + accent : "");
        title.setAttribute("aria-live", "polite");
        section.append(title);
        if (status !== "idle" && detail) section.append(element("p", detail));
        const actions = element("div", null, "actions");
        if (offer) {
          section.append(
            element("p", "Účastníci uvidí hosta KESTIR Voice. Záznam můžete zastavit i bez uložení."),
            element("p", "Kliknutím na „Připojit agenta“ potvrzujete, že všichni souhlasí s nahráváním obrazu a zvuku i s přepisem.", "consent")
          );
          actions.append(button("Připojit agenta", "primary", () => send("join")));
          if (status !== "skipped") actions.append(button("Tentokrát ne", "", () => send("skip")));
        } else if (active) {
          if (status !== "joining") actions.append(button("Ukončit a uložit", "primary", () => send("finish")));
          actions.append(button(status === "joining" ? "Zrušit připojení" : "Zastavit bez uložení",
            "discard", () => send("discard")));
        } else if (state.error || status === "busy") {
          actions.append(button("Zkontrolovat stav", "primary", () => send("status")));
        }
        if (actions.childElementCount) section.append(actions);
        if (popup) {
          const footer = element("footer");
          if (state.ok) footer.append(element("span", "Voice připojen"));
          section.append(footer);
        }
      }
      if (!host.isConnected) (popup ? document.body : document.documentElement).append(host);
      if (focus) {
        const controls = [...section.querySelectorAll("button,a")];
        (controls.find(node => node.textContent === focus) || controls[0])?.focus({preventScroll:true});
      }
    }

    let reading = false, revision = 0;
    async function send(action) {
      if (!current() || !url) return;
      if (pending || (reading && action === "status")) {
        if (action === "status") forceRefresh = true;
        return;
      }
      clearTimeout(timer);
      // A stop action takes precedence over a delayed status response.
      const turn = ++revision;
      pending = action !== "status";
      reading = !pending;
      const request = {action, url};
      if (popup) request.tabId = tabId;
      if (action === "join") request.consent = true;
      if (action === "finish" || action === "discard") request.id = snapshot.id;
      if (pending) {
        engaged = true;
        section.setAttribute("aria-busy","true");
        for (const node of section.querySelectorAll("button")) node.disabled = true;
      }
      let response;
      try {
        response = await chrome.runtime.sendMessage(request);
      } catch {
        response = {ok:false, error:"offline"};
      }
      if (turn !== revision || disposed) return;
      pending = reading = false;
      section.removeAttribute("aria-busy");
      for (const node of section.querySelectorAll("button")) node.disabled = false;
      if (!current()) return;
      if (!response?.ok) {
        const reason = response?.error || "offline";
        draw({status:reason, error:reason});
      } else if (action === "skip" && response.status === "idle") {
        engaged = false;
        draw({...response, status:"skipped"}, true);
      } else {
        draw(response);
      }
      if (forceRefresh) {
        forceRefresh = false;
        return send("status");
      }
      if (!response?.ok) {
        if (!popup && !engaged && response?.error !== "missing") timer = setTimeout(refresh, 45000);
        return;
      }
      const {status} = response;
      if (canStop(status) || status === "stopping" || status === "processing") {
        timer = setTimeout(refresh, status === "recording" ? 6000 : 3000);
      } else if (status === "idle" && response.scheduled && action !== "skip") {
        timer = setTimeout(refresh, 20000);
      }
    }

    function refresh() {
      if (!url) { draw({status:"noRoom"}); return; }
      if (popup && !snapshot) draw({status:"loading"});
      return send("status");
    }

    function destroy() {
      disposed = true;
      clearTimeout(timer);
      detach();
    }
    return {refresh, destroy};
  }

  return Object.freeze({create});
})();
