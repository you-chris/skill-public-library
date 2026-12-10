/* The desk: behaviour shared by every day's page. Data comes from archive.js (every item ever shown) and days.js (date -> page). */
(function () {
  const $ = id => document.getElementById(id);
  const TODAY = document.body.dataset.date;
  const ARCHIVE = window.DESK_ARCHIVE || [];
  const DAYS = window.DESK_DAYS || {};
  const cards = [...document.querySelectorAll('.card')];
  const navb = [...document.querySelectorAll('#nav .pill[data-f]')];
  const q = $('q'), d = $('d'), clr = $('clr'), brief = $('brief'), empty = $('empty'), nav = $('nav');
  let f = 'all';

  const fmt = (iso, o) => new Date(iso + 'T12:00:00').toLocaleDateString('en-US', o);
  const monthDay = iso => fmt(iso, { month: 'short', day: 'numeric' });
  const esc = t => String(t).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  /* past-day chips: each is a link to that day's page */
  const counts = {};
  ARCHIVE.forEach(x => counts[x.d] = (counts[x.d] || 0) + 1);
  const past = Object.keys(DAYS).filter(x => x < TODAY).sort().reverse().slice(0, 6);
  const chip = (iso, n, on) => (on ? '<span class="day on">' : '<a class="day" href="' + esc(DAYS[iso]) + '">') +
    fmt(iso, { weekday: 'short' }) + ' ' + fmt(iso, { month: 'short' }) + ' ' + new Date(iso + 'T12:00:00').getDate() +
    '<small>' + n + '</small>' + (on ? '</span>' : '</a>');
  $('daysrow').innerHTML = 'Past days ' + chip(TODAY, cards.length, true) + past.map(x => chip(x, counts[x] || '', false)).join('');

  /* term search looks at every card on this page and every earlier day in the archive */
  function matchWords(hay, qq) { return qq.split(/\s+/).every(w => hay.includes(w)); }
  function archiveHay(x) {
    return (x.t + ' ' + x.s + ' ' + (x.g || []).join(' ') + ' ' + x.d + ' ' + monthDay(x.d) + ' ' + fmt(x.d, { weekday: 'long', month: 'long' })).toLowerCase();
  }
  function apply() {
    const qq = q.value.toLowerCase().trim();
    const searching = !!qq;
    let n = 0;
    cards.forEach(c => {
      const t = (c.textContent + ' ' + (c.dataset.t || '')).toLowerCase();
      const ok = (searching || f === 'all' || c.dataset.k === f) && (!qq || matchWords(t, qq));
      c.classList.toggle('hidden', !ok);
      if (ok) n++;
    });
    document.querySelectorAll('.sec[data-sec]').forEach(h => {
      const any = cards.some(c => c.dataset.k === h.dataset.sec && !c.classList.contains('hidden'));
      h.classList.toggle('hidden', !any);
      h.nextElementSibling.classList.toggle('hidden', !any);
    });
    const hits = searching ? ARCHIVE.filter(x => x.d !== TODAY && matchWords(archiveHay(x), qq)) : [];
    const arch = $('archSec');
    arch.classList.toggle('hidden', !hits.length);
    if (hits.length) {
      const shown = hits.slice(0, 40);
      $('archNote').textContent = hits.length + (hits.length === 1 ? ' match' : ' matches') + ' in earlier briefs';
      $('archList').innerHTML = shown.map(x => {
        const day = DAYS[x.d] ? '<a href="' + esc(DAYS[x.d]) + '" style="color:inherit">' + monthDay(x.d) + '</a>' : monthDay(x.d);
        return '<div class="arow"><div class="ad">' + day + '</div><div class="at"><a href="' + esc(x.u) + '">' + esc(x.t) +
          '</a><div class="am">' + esc(x.s) + ' · ' + (x.g || []).map(esc).join(', ') + '</div></div></div>';
      }).join('') + (hits.length > shown.length ? '<div class="more-note">' + (hits.length - shown.length) + ' more. Narrow the search to see them.</div>' : '');
    }
    empty.classList.toggle('hidden', n > 0 || hits.length > 0);
    empty.textContent = 'No items match in any day.';
    brief.classList.toggle('hidden', !(f === 'all' && !searching));
    nav.classList.toggle('dim', searching);
  }
  navb.forEach(b => b.onclick = () => {
    navb.forEach(x => x.classList.remove('on'));
    b.classList.add('on'); f = b.dataset.f; q.value = ''; apply(); window.scrollTo({ top: 0 });
  });
  q.oninput = apply;
  clr.onclick = () => { q.value = ''; d.value = ''; apply(); };

  /* "Go to day" opens that day's page. It is a jump, not a filter. */
  d.onchange = e => {
    const v = e.target.value, msg = $('dayMsg');
    if (!v) return;
    if (v === TODAY) { window.scrollTo({ top: 0, behavior: 'smooth' }); return; }
    if (DAYS[v]) { location.href = DAYS[v]; return; }
    msg.textContent = 'No brief on ' + monthDay(v) + '. A brief exists only on days the task ran.';
    msg.classList.remove('hidden');
    setTimeout(() => msg.classList.add('hidden'), 4500);
  };

  /* typeface picker */
  const FONTS = {
    fraunces: ['"Fraunces",Georgia,serif', 800, '"DM Sans",system-ui,sans-serif'],
    dmserif: ['"DM Serif Display",Georgia,serif', 400, '"DM Sans",system-ui,sans-serif'],
    young: ['"Young Serif",Georgia,serif', 400, '"Inter",system-ui,sans-serif'],
    bric: ['"Bricolage Grotesque",system-ui,sans-serif', 800, '"Inter",system-ui,sans-serif'],
    georgia: ['Georgia,serif', 700, 'system-ui,sans-serif']
  };
  $('font').onchange = e => {
    const [a, w, b] = FONTS[e.target.value], s = document.documentElement.style;
    s.setProperty('--display', a); s.setProperty('--dw', w); s.setProperty('--body', b);
  };

  /* details expand in place */
  document.querySelectorAll('.more').forEach(b => b.onclick = () => {
    const xp = b.closest('.card').querySelector('.xp');
    const open = xp.classList.toggle('open');
    b.textContent = open ? 'Details −' : 'Details +';
    b.setAttribute('aria-expanded', open);
  });

  /* brief: an item scrolls to its card, a column title scrolls to its section */
  function flash(el) { el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash'); }
  function go(el) { if (!el) return; el.scrollIntoView({ behavior: 'smooth', block: 'start' }); setTimeout(() => flash(el), 500); }
  document.querySelectorAll('#brief li[data-go]').forEach(li => {
    li.tabIndex = 0; li.setAttribute('role', 'link');
    const t = () => go(document.getElementById(li.dataset.go));
    li.onclick = t; li.onkeydown = e => { if (e.key === 'Enter') t(); };
  });
  document.querySelectorAll('#brief h5[data-sec]').forEach(h => {
    h.tabIndex = 0; h.setAttribute('role', 'link');
    const t = () => go(document.querySelector('.sec[data-sec="' + h.dataset.sec + '"]'));
    h.onclick = t; h.onkeydown = e => { if (e.key === 'Enter') t(); };
  });
  apply();
})();
