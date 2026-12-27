"use strict";

(async () => {
  const [tab] = await chrome.tabs.query({active:true, lastFocusedWindow:true}).catch(() => []);
  const url = VoiceProtocol.room(tab?.url);
  const panel = VoicePanel.create({url, tabId:tab?.id, popup:true});
  panel.refresh();
})();
