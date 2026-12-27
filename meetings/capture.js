// Runs on an isolated local control page. No page binding is exposed to Meet.
(() => {
  let stream, recorder, failed = false, closing = false, queued = 0, seq = 0
  let analyzer, samples, lastSound, context, source
  function silentFor() {
    if (!analyzer) return 0
    analyzer.getFloatTimeDomainData(samples)
    if (samples.some(v => Math.abs(v) > 0.0001)) lastSound = performance.now()
    return (performance.now() - lastSound) / 1000
  }

  let pending = Promise.resolve(), stopped, last = 0

  function fail() {
    failed = true
    if (recorder && recorder.state === 'recording') recorder.stop()
    stream?.getTracks().forEach(track => track.stop())
  }

  async function begin() {
    stream = await navigator.mediaDevices.getDisplayMedia({
      video: {displaySurface: 'browser', frameRate: {ideal: 15, max: 15}},
      audio: {suppressLocalAudioPlayback: true, echoCancellation: false,
              noiseSuppression: false, autoGainControl: false},
      selfBrowserSurface: 'exclude', surfaceSwitching: 'exclude',
      systemAudio: 'exclude', monitorTypeSurfaces: 'exclude'
    })
    if (stream.getVideoTracks().length !== 1 || stream.getAudioTracks().length !== 1 ||
        stream.getVideoTracks()[0].getSettings().displaySurface !== 'browser') {
      fail()
      throw Error('missing tab media')
    }
    for (const track of stream.getTracks()) {
      track.addEventListener('ended', () => { if (!closing) fail() })
    }
    // Observe the captured tab only, never connect monitoring to an output.
    try {
      context = new AudioContext()
      source = context.createMediaStreamSource(stream)
      analyzer = context.createAnalyser()
      analyzer.fftSize = 8192
      samples = new Float32Array(analyzer.fftSize)
      source.connect(analyzer)
      lastSound = performance.now()
      context.resume().catch(() => { analyzer = null })
    } catch { analyzer = null }
    recorder = new MediaRecorder(stream, {
      mimeType: 'video/webm;codecs=vp8,opus',
      videoBitsPerSecond: 1500000, audioBitsPerSecond: 96000
    })
    recorder.onerror = fail
    stopped = new Promise(resolve => { recorder.onstop = resolve })
    recorder.ondataavailable = ({data}) => {
      if (!data.size || failed) return
      queued += data.size
      if (queued > 12 * 1024 * 1024 || data.size > 6 * 1024 * 1024) return fail()
      pending = pending.then(async () => {
        if (failed) return
        const url = await new Promise((resolve, reject) => {
          const reader = new FileReader()
          reader.onload = () => resolve(reader.result)
          reader.onerror = reject
          reader.readAsDataURL(data)
        })
        await window.persistChunk(seq++, url.slice(url.lastIndexOf(',') + 1))
        queued -= data.size
        last = performance.now()
      }).catch(fail)
    }
    last = performance.now()
    recorder.start(1000)
  }

  async function finish() {
    closing = true
    if (recorder.state === 'recording') recorder.stop()
    stream.getTracks().forEach(track => track.stop())
    await stopped
    await pending
    return !failed && seq > 0
  }

  window.capture = {
    begin, finish, silentFor,
    healthy: () => !failed && recorder.state === 'recording' && performance.now() - last < 15000
  }
})()
