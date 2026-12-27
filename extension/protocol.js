"use strict";

globalThis.VoiceProtocol = (() => {
  const origin = "https://meet.google.com";
  const modes = new Set(["ask", "all", "selected", "never"]);
  const states = new Set(["idle", "joining", "recording", "silent", "stopping",
    "processing", "ready", "failed", "discarded", "busy"]);
  const controls = new Set(["joining", "recording", "silent"]);
  const validId = id => typeof id === "string" && /^[a-zA-Z0-9._:-]{1,160}$/.test(id);

  // The host receives only the room code. Account, referral and login parameters stay in Chrome.
  function room(input) {
    if (typeof input !== "string" || !input.startsWith(origin + "/")) return null;
    const match = input.match(/^https:\/\/meet\.google\.com\/([a-z]{3}-[a-z]{4}-[a-z]{3})\/?(?:[?#][^\s]*)?$/);
    return match ? origin + "/" + match[1] : null;
  }

  function request(raw, popup) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
    const {action, url, consent, id, tabId} = raw;
    if (!url || room(url) !== url) return null;
    const message = {action, url};
    switch (action) {
      case "join":
        if (consent !== true) return null;
        message.consent = true;
        break;
      case "finish":
      case "discard":
        if (!validId(id)) return null;
        message.id = id;
        break;
      case "skip":
      case "status":
        break;
      default:
        return null;
    }
    if (popup && (!Number.isInteger(tabId) || tabId < 0)) return null;
    if (Object.keys(raw).some(key => !Object.hasOwn(message, key) && !(popup && key === "tabId"))) return null;
    return message;
  }

  function reply(raw) {
    // Don't pass native diagnostics, paths, or any unrelated fields into a Meet renderer.
    if (raw?.ok === false) {
      const error = raw.error === "offline" ? "offline"
        : raw.error === "busy" ? "busy"
        : raw.error === "forbidden" ? "missing" : "host";
      return {ok:false, error};
    }
    if (raw?.ok !== true || !states.has(raw.status) || !modes.has(raw.mode)
        || typeof raw.prompt !== "boolean" || typeof raw.scheduled !== "boolean"
        || (controls.has(raw.status) && !validId(raw.id))) {
      return {ok:false, error:"incompatible"};
    }
    const {mode, status, prompt, scheduled} = raw;
    const value = {ok:true, mode, status, prompt, scheduled};
    if (validId(raw.id)) value.id = raw.id;
    return value;
  }

  return Object.freeze({origin, room, request, reply, canStop: status => controls.has(status)});
})();
