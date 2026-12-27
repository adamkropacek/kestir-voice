"use strict";

(() => {
  if (window !== window.top) return;
  let url = null;
  let panel;

  // pushState and replaceState in Meet run in a different JS world.
  // Read only the URL, without inspecting its DOM or patching its history methods.
  function sync(force = false) {
    if (!chrome.runtime?.id) {
      panel?.destroy();
      clearInterval(watch);
      return;
    }
    const next = VoiceProtocol.room(location.href);
    if (next !== url) {
      panel?.destroy();
      url = next;
      panel = url ? VoicePanel.create({url, popup:false}) : null;
      force = true;
    }
    if (force && !document.hidden) panel?.refresh();
  }

  const watch = setInterval(sync, 900);
  window.addEventListener("popstate", () => sync());
  window.addEventListener("pageshow", () => sync(true));
  document.addEventListener("visibilitychange", () => sync(true));
  chrome.runtime.onMessage.addListener((message, sender) => {
    if (sender.id === chrome.runtime.id && !sender.tab && message?.refresh === url) sync(true);
  });
  sync();
})();
