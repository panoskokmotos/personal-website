/* Theme behaviour (all pages): day/night, language switch, menu, lazy chat, and live Givelink counts
   ([data-stat], [data-total], .np-count) from assets/givelink-stats.json. */
(function () {
  // Clean URLs: /about rather than /about.html (GitHub Pages serves both; show the clean one).
  if (/\.html$/.test(location.pathname)) { const clean = location.pathname.replace(/\/index\.html$/, '/').replace(/\.html$/, ''); try { history.replaceState(null, '', clean + location.search + location.hash); } catch (e) {} }

  // Day/night: bright by default; a visitor's choice is remembered (script.js sets 'light' on load, so re-apply here).
  window.setSiteTheme = function (t) {
    document.documentElement.setAttribute('data-theme', t);
    try { localStorage.setItem('site_theme', t); } catch (e) {}
    document.querySelectorAll('.theme-toggle').forEach(b => { b.textContent = t === 'dark' ? '☀' : '☾'; b.setAttribute('aria-label', t === 'dark' ? 'Switch to day' : 'Switch to night'); });
    try { if (window.posthog && posthog.capture) posthog.capture('theme_toggle', { theme: t }); } catch (e) {}
  };
  let saved = null; try { saved = localStorage.getItem('site_theme'); } catch (e) {}
  if (saved) document.documentElement.setAttribute('data-theme', saved);
  const controls = document.querySelector('.nav-controls');
  if (controls && !controls.querySelector('.theme-toggle')) {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'theme-toggle';
    const cur = document.documentElement.getAttribute('data-theme');
    b.textContent = cur === 'dark' ? '☀' : '☾'; b.setAttribute('aria-label', cur === 'dark' ? 'Switch to day' : 'Switch to night');
    b.addEventListener('click', () => window.setSiteTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark'));
    controls.insertBefore(b, controls.firstChild);
  }


  // Live counts: set data-target before the counter animation reads it (counters start on scroll).
  const stats = document.querySelectorAll('[data-stat]');
  if (stats.length || document.querySelector('.np-count, [data-total]')) {
    fetch('/assets/givelink-stats.json').then(r => r.json()).then(s => {
      const k = { peopleK: s.people, productsK: s.products, donationsK: s.donations };
      stats.forEach(el => { const v = k[el.dataset.stat]; if (v) el.dataset.target = Math.floor(v / 1000); });
      const lang = document.documentElement.lang === 'el' ? 'el-GR' : 'en-US';
      document.querySelectorAll('[data-total]').forEach(e => { const v = s[e.dataset.total]; if (v) e.textContent = (Math.floor(v / 100) * 100).toLocaleString(lang) + '+'; });
      document.querySelectorAll('.np-count').forEach(e => { if (s.liveNonprofits) e.textContent = s.liveNonprofits; });
    }).catch(() => {});
  }

  // "More" menu in the nav.
  document.querySelectorAll('.nav-more-btn').forEach(btn => {
    const li = btn.closest('.nav-more');
    btn.addEventListener('click', e => { e.stopPropagation(); const open = li.classList.toggle('open'); btn.setAttribute('aria-expanded', String(open)); });
  });
  document.addEventListener('click', () => document.querySelectorAll('.nav-more.open').forEach(li => { li.classList.remove('open'); li.querySelector('.nav-more-btn').setAttribute('aria-expanded', 'false'); }));

  // Language switch (EN / EL) next to the day/night button.
  const navc = document.querySelector('.nav-controls');
  if (navc && !navc.querySelector('.lang-switch')) {
    const el = document.documentElement.lang === 'el';
    const path = location.pathname.replace(/\.html$/, '').replace(/\/index$/, '/');
    const toEl = { '/': '/el', '/work': '/el-work', '/about': '/el-about' }, toEn = { '/el': '/', '/el-work': '/work', '/el-about': '/about' };
    const a = document.createElement('a'); a.className = 'lang-switch'; a.href = el ? (toEn[path] || '/') : (toEl[path] || '/el'); a.textContent = el ? 'EN' : 'EL'; a.lang = el ? 'en' : 'el';
    // Only About, Work and the homepage are translated; elsewhere the switch goes to the other homepage, so say so.
    const paired = el ? path in toEn : path in toEl;
    a.title = el ? (paired ? 'English' : 'English homepage') : (paired ? 'Ελληνικά' : 'Ελληνική αρχική (αυτή η σελίδα υπάρχει μόνο στα αγγλικά)');
    a.setAttribute('aria-label', a.textContent + ' – ' + a.title);
    navc.insertBefore(a, navc.firstChild);
  }

  // Funnel tracking: every booking-link click (TidyCal) and Work page CTA.
  document.addEventListener('click', ev => {
    const a = ev.target.closest && ev.target.closest('a[href*="tidycal.com"], a[href="/work"]');
    if (!a) return;
    try { if (window.posthog && posthog.capture) posthog.capture(a.href.includes('tidycal') ? 'booking_click' : 'work_page_click', { from: location.pathname, label: a.textContent.trim().slice(0, 40) }); } catch (e) {}
  }, true);

  // Side chat loads when the browser is idle, or right away if someone opens it first.
  if (window.__lazyChat) {
    let loaded = false;
    const loadChat = (then) => { if (loaded) { if (then) then(); return; } loaded = true; const s = document.createElement('script'); s.src = window.__lazyChat; s.onload = () => { if (then) then(); }; document.body.appendChild(s); };
    const t = document.getElementById('chatToggle');
    if (t) t.addEventListener('click', function first(ev) { if (loaded) return; ev.preventDefault(); ev.stopImmediatePropagation(); t.removeEventListener('click', first, true); loadChat(() => t.click()); }, true);
    const idle = window.requestIdleCallback || (cb => setTimeout(cb, 2500));
    addEventListener('load', () => idle(() => loadChat(), { timeout: 4000 }));
  }

  // Book section appears only once its store link is set (data-book-url on #book).
  const book = document.getElementById('book');
  if (book && book.dataset.bookUrl) { book.querySelector('.book-link').href = book.dataset.bookUrl; book.hidden = false; }
  document.querySelectorAll('[data-book-link]').forEach(a => { const u = (document.getElementById('book') || {}).dataset ? document.getElementById('book').dataset.bookUrl : ''; if (u) { a.href = u; a.hidden = false; } });
})();
