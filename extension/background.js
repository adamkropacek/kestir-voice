"use strict";
importScripts("protocol.js");

const protocol = globalThis.VoiceProtocol;
const denied = {ok:false, error:"tab"};
const host = "co.kestir.voice.local";

async function dispatch(raw, sender) {
  if (sender.id !== chrome.runtime.id || (sender.documentLifecycle && sender.documentLifecycle !== "active")) {
    return denied;
  }

  const popup = sender.url === chrome.runtime.getURL("popup.html") && !sender.tab
    && sender.origin === "chrome-extension://" + chrome.runtime.id;
  const message = protocol.request(raw, popup);
  if (!message) return denied;

  let current;
  try {
    if (popup) {
      [current] = await chrome.tabs.query({active:true, lastFocusedWindow:true});
      if (!current?.active || current.id !== raw.tabId) return denied;
    } else {
      if (sender.origin !== protocol.origin || sender.frameId !== 0 || !Number.isInteger(sender.tab?.id)
          || sender.tab.id < 0 || protocol.room(sender.url) !== message.url
          || protocol.room(sender.tab.url) !== message.url) return denied;
      current = await chrome.tabs.get(sender.tab.id);
      if (current?.id !== sender.tab.id) return denied;
    }
    if (protocol.room(current.url) !== message.url || current.pendingUrl || current.discarded
        || (message.action !== "status" && !current.active)) return denied;
  } catch {
    return denied;
  }

  let timer;
  try {
    const timeout = new Promise(resolve => {
      timer = setTimeout(() => resolve({ok:false, error:"timeout"}), 10000);
    });
    const native = chrome.runtime.sendNativeMessage(host, message).then(protocol.reply);
    const result = await Promise.race([native, timeout]);
    if (popup && result.ok && message.action !== "status") {
      // A loaded tab can update immediately. A tab predating installation may have no listener.
      chrome.tabs.sendMessage(current.id, {refresh:message.url}, {frameId:0}).catch(() => {});
    }
    return result;
  } catch (error) {
    const missing = /not found|forbidden|not registered|not allowed/i.test(String(error?.message));
    return {ok:false, error:missing ? "missing" : "offline"};
  } finally {
    clearTimeout(timer);
  }
}

chrome.runtime.onMessage.addListener((message, sender, respond) => {
  dispatch(message, sender).then(respond, () => respond({ok:false, error:"offline"}));
  return true;
});
