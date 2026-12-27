// The caller obtains consent before start(). Only a chosen browser tab may
// be shared. The UI explicitly requests video and, separately, microphone audio.
(() => {
  'use strict';

  const audioType = 'audio/webm;codecs=opus';
  const videoType = 'video/webm;codecs=vp8,opus';
  const maxTime = 3 * 60 * 60 * 1000;
  let busy = false;

  function available(video = false) {
    return Boolean(window.isSecureContext && navigator.mediaDevices?.getDisplayMedia &&
      window.MediaRecorder?.isTypeSupported?.(video ? videoType : audioType));
  }

  async function start({ video: withVideo = false, mic = false, onEnd, onChunk } = {}) {
    if (typeof withVideo !== 'boolean' || !available(withVideo) || busy || typeof onEnd !== 'function') throw new Error('tabError');
    const mimeType = withVideo ? videoType : audioType;
    const maxBytes = withVideo ? 900 * 1024 * 1024 : 240 * 1024 * 1024;
    // Leave room for MediaRecorder's final dataavailable after stop().
    const flushReserve = withVideo ? 2 * 1024 * 1024 : 256 * 1024;
    let truncated = false;
    busy = true;
    const tracks = new Set();
    const chunks = [];
    let context, recorder, timer, watchdog, started;
    let bytes = 0, reason = '', finished = false;

    function release() {
      clearTimeout(timer);
      window.removeEventListener('pagehide', abandon);
      for (const track of tracks) {
        track.removeEventListener('ended', ended);
        track.stop();
      }
      tracks.clear();
      if (context) {
        context.close().catch(() => {});
        context = null;
      }
    }

    function finish() {
      if (finished) return;
      finished = true;
      clearTimeout(watchdog);
      release();
      busy = false;
      const blob = reason !== 'discarded' && bytes ? new Blob(chunks, { type: mimeType }) : null;
      chunks.length = 0;
      if (!blob && reason !== 'discarded') reason = 'error';
      onEnd(blob, reason || 'ended');
    }

    function stop(why) {
      if (finished) return;
      if (why === 'discarded') {
        chunks.length = 0;
        bytes = 0;
      }
      if (reason) {
        if (why === 'discarded' || (why === 'error' && reason !== 'discarded')) reason = why;
        return;
      }
      reason = why;
      // Stop the inputs immediately, even if the encoder fails to flush.
      try {
        if (recorder.state !== 'inactive') recorder.stop();
      } catch {
        if (why !== 'discarded') reason = 'error';
      } finally {
        release();
      }
      watchdog = setTimeout(() => {
        if (reason !== 'discarded') reason = 'error';
        finish();
      }, 5000);
    }

    function ended() { stop('ended'); }
    function abandon() { stop('discarded'); }

    try {
      // Chrome requires a display track even for audio-only sharing.
      const display = await navigator.mediaDevices.getDisplayMedia({
        video: {
          displaySurface: 'browser', width: { ideal: 1280, max: 1280 },
          height: { ideal: 720, max: 720 }, frameRate: { ideal: 12, max: 12 }
        },
        audio: { suppressLocalAudioPlayback: false },
        selfBrowserSurface: 'exclude', surfaceSwitching: 'exclude',
        systemAudio: 'exclude', monitorTypeSurfaces: 'exclude'
      });
      display.getTracks().forEach(track => tracks.add(track));
      const [video] = display.getVideoTracks();
      const [audio] = display.getAudioTracks();
      if (video?.getSettings().displaySurface !== 'browser' || !audio ||
          audio.readyState !== 'live') throw new Error('noTabAudio');
      if (!withVideo) video.enabled = false;
      let output = new MediaStream([audio]);
      if (mic === true) {
        // A permission prompt can outlive the shared tab. Reject immediately
        // and stop a microphone granted later, before it connects to the mix.
        let cancel;
        const closed = new Promise((_, reject) => {
          cancel = () => reject(new Error('tabError'));
        });
        const sharing = display.getTracks();
        sharing.forEach(track => track.addEventListener('ended', cancel));
        window.addEventListener('pagehide', cancel);
        try {
          const request = navigator.mediaDevices.getUserMedia({
            audio: { echoCancellation: true, noiseSuppression: true }, video: false
          }).then(stream => {
            for (const track of stream.getTracks()) {
              if (finished) track.stop();
              else tracks.add(track);
            }
            return stream;
          });
          const input = await Promise.race([request, closed]);
          if (input.getAudioTracks().length !== 1) throw new Error('tabError');
          context = new AudioContext();
          const mix = context.createMediaStreamDestination();
          mix.stream.getTracks().forEach(track => tracks.add(track));
          for (const stream of [output, input]) {
            const gain = context.createGain();
            gain.gain.value = 0.5;
            context.createMediaStreamSource(stream).connect(gain).connect(mix);
          }
          await Promise.race([context.resume(), closed]);
          output = mix.stream;
        } finally {
          sharing.forEach(track => track.removeEventListener('ended', cancel));
          window.removeEventListener('pagehide', cancel);
        }
      }
      for (const track of tracks) {
        if (track.readyState !== 'live') throw new Error('tabError');
        track.addEventListener('ended', ended);
      }
      const options = { mimeType, audioBitsPerSecond: 96000 };
      if (withVideo) {
        output = new MediaStream([video, ...output.getAudioTracks()]);
        options.videoBitsPerSecond = 550000;
      }
      recorder = new MediaRecorder(output, options);
      recorder.ondataavailable = ({ data }) => {
        if (finished || truncated || reason === 'discarded' || !data.size) return;
        if (bytes + data.size > maxBytes) {
          // A delayed chunk can exceed the reserve. Never append a tail after a gap.
          truncated = true;
          if (reason) reason = 'limit';
          else stop('limit');
          return;
        }
        chunks.push(data);
        bytes += data.size;
        onChunk?.(data);
        if (bytes >= maxBytes - flushReserve || Date.now() - started >= maxTime) stop('limit');
      };
      recorder.onerror = () => stop('error');
      recorder.onstop = finish;
      started = Date.now();
      recorder.start(1000);
      timer = setTimeout(() => stop('limit'), maxTime);
      window.addEventListener('pagehide', abandon, { once: true });
      return { stop: () => stop('stopped'), interrupt: () => stop('error'), discard: abandon };
    } catch (error) {
      finished = true;
      release();
      busy = false;
      if (error.message === 'noTabAudio') throw error;
      if (error.name === 'InvalidStateError') throw new Error('focusTab');
      const denied = ['NotAllowedError', 'AbortError', 'SecurityError'].includes(error.name);
      throw new Error(denied ? 'permissionDenied' : 'tabError');
    }
  }

  window.VoiceTab = Object.freeze({ available, start });
})();
