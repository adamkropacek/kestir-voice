(async () => {
  const ticket = location.hash.slice(1);
  if (!/^\d{10}-[0-9a-f]{32}-[0-9a-f]{64}$/.test(ticket)) return;
  history.replaceState(null, '', './');
  document.querySelector('#login').textContent = 'Přihlašuji…';
  try {
    const res = await fetch('./login',{method:'POST',headers:{'X-Meetings':'1','Content-Type':'application/json'},body:JSON.stringify({ticket})});
    if (res.ok) return location.replace('./');
  } catch {}
  document.querySelector('#login').textContent = 'Přihlášení vypršelo. Otevřete KESTIR Voice přes ikonu aplikace.';
})();
