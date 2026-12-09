/* === GroupLe/MintManga bookmarks collector v7 ===
   Paste into DevTools Console (F12) on
   https://3.grouple.co/private/bookmarks

   v7 — исправлена пагинация (v6 терял закладки):
     • Число страниц берётся из "всего N" в .pagination-block, а не из
       видимых кнопок .step (которые показывают только 1,2,3,4,..,15).
     • После changePage() ждём появления строк polling'ом (до 12с),
       а не фиксированный sleep — DOM может грузиться медленно.
     • Пустая страница → retry, а не обрыв цикла.

   WHAT IT COLLECTS (per bookmark):
     bookmark_id, title, type, url, current_chapter, rating,
     genres (from screenshot tooltip), status_code, status_label,
     work_status (Завершён/Онгоинг), page number

   OUTPUT: bookmarks_ALL.json with {username, avatar, total, items}
*/
(async function(){
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  const STANDARD_TABS = [
    ['WATCHING',          'В процессе'],
    ['USER_DEFINED',      'Пользовательская 1'],
    ['USER_DEFINED_TWO',  'Пользовательская 2'],
    ['USER_DEFINED_THREE','Пользовательская 3'],
    ['REVIEWING',         'Пересматриваю'],
    ['PLANED',            'В планах'],
    ['ON_HOLD',           'Отложено'],
    ['COMPLETED',         'Готово'],
    ['FAVORITE',          'Любимое'],
    ['DROPPED',           'Брошено'],
  ];

  // Discover real tab labels from page nav
  const tabLabels = {};
  for (const [code, fallback] of STANDARD_TABS) {
    const navEl = document.querySelector('.bookmark-nav-' + code);
    tabLabels[code] = navEl ? navEl.textContent.trim() : fallback;
  }
  console.log('Discovered tab labels:', tabLabels);

  // ============================================================
  // STEP 1 — AVATAR + USERNAME
  // ============================================================
  let avatar = null;
  let username = 'user';
  try {
    const nameEl = document.querySelector('.user-name, .username, [class*="user-name"]');
    if (nameEl) username = nameEl.textContent.trim();
    const titleMatch = document.title.match(/(.+?)\s*[-–—]/);
    if (titleMatch && titleMatch[1].trim() !== 'GroupLe') username = titleMatch[1].trim();

    const avImg = document.querySelector('img.user-avatar, .avatar img, img[alt^="avatar"]');
    if (avImg && avImg.src) {
      avatar = avImg.src;
      console.log('✓ Avatar URL captured:', avatar);
    }
  } catch(e) { console.warn('Avatar collection failed:', e.message); }

  // ============================================================
  // STEP 2 — BOOKMARKS
  // ============================================================
  const all = [];
  const seenIds = new Set();

  function parseCurrentPage(status_code, status_label, page) {
    const rows = document.querySelectorAll('table tr.bookmark-row');
    let added = 0;
    rows.forEach(r => {
      const bid = (r.id || '').replace('b','');
      if (!bid || seenIds.has(bid)) return;

      const titleLink = r.querySelector('td:nth-of-type(2) a.site-element, td:nth-of-type(2) a[title]');
      const title = titleLink ? (titleLink.getAttribute('title') || titleLink.textContent.trim()) : '';
      const url = titleLink ? titleLink.href : '';
      const typeBadge = r.querySelector('td:nth-of-type(2) .badge');
      const type = typeBadge ? typeBadge.textContent.trim() : '';
      const chapLink = r.querySelector('td a.chapter-link');
      const chap = chapLink ? chapLink.textContent.trim() : null;

      // RATING (5 stars → 0.0-5.0)
      const starsFill = r.querySelector('.bookmark-row-stars-fill');
      let rating = null;
      if (starsFill) {
        const m = (starsFill.getAttribute('style')||'').match(/width:\s*(\d+)%/);
        if (m) rating = Math.round(parseInt(m[1]) / 20 * 10) / 10;
      }

      // GENRES (from screenshot tooltip data-desc)
      const shot = r.querySelector('a.screenshot');
      const genres = shot ? (shot.getAttribute('data-desc') || '') : '';

      // WORK STATUS
      let work_status = null;
      if (titleLink) {
        const cellText = titleLink.closest('td').textContent;
        if (/Заверш[ёе]н|Выпуск заверш/.test(cellText)) work_status = 'Завершён';
        else if (/онгоинг|выходит/i.test(cellText)) work_status = 'Онгоинг';
      }

      seenIds.add(bid);
      all.push({
        bookmark_id: bid, title, type, url,
        current_chapter: chap, rating, genres,
        status_code, status_label, work_status, page
      });
      added++;
    });
    return added;
  }

  // --- Надёжное определение числа страниц ---
  // Сайт показывает ".pagination-block" с текстом вида "1234..15 всего 715".
  // Берём последнее число — это суммарное число элементов во вкладке.
  // Число страниц = ceil(total / 50) (по 50 на странице).
  function getTabTotalFromPagination() {
    const blocks = document.querySelectorAll('.pagination-block');
    for (const b of blocks) {
      const txt = (b.textContent || '').replace(/\s+/g, ' ').trim();
      // "1234..15 всего 715" -> ищем "всего N"
      const m = txt.match(/всего\s+(\d+)/i);
      if (m) return parseInt(m[1]);
    }
    return null;
  }

  function getMaxPage() {
    // 1) точный путь: "всего N" -> ceil(N/50)
    const total = getTabTotalFromPagination();
    if (total && total > 0) {
      return Math.ceil(total / 50);
    }
    // 2) запасной: максимальный номер страницы из .step и onclick
    const steps = [...document.querySelectorAll('.step')]
      .map(s => parseInt(s.textContent)).filter(n => !isNaN(n) && n > 0);
    const onclicks = [...document.querySelectorAll('.step[onclick]')]
      .map(s => (s.getAttribute('onclick')||'').match(/changePage\((\d+)\)/))
      .filter(Boolean).map(m => parseInt(m[1]) + 1); // onclick changePage(N) = страница N+1
    return Math.max(1, ...steps, ...onclicks);
  }

  // Ждать, пока на странице появятся строки bookmark-row (или пока
  // счётчик не совпадёт с ожидаемым). Возвращает число найденных строк.
  async function waitForRows(timeoutMs) {
    const start = Date.now();
    let lastCount = -1, stableSince = 0;
    while (Date.now() - start < timeoutMs) {
      const n = document.querySelectorAll('table tr.bookmark-row').length;
      if (n > 0) {
        // ждём, что число стабильно (DOM догрузился)
        if (n === lastCount) {
          stableSince += 200;
          if (stableSince >= 600) return n;  // стабильно 3 раза подряд
        } else {
          stableSince = 0;
        }
        lastCount = n;
      }
      await sleep(200);
    }
    return document.querySelectorAll('table tr.bookmark-row').length;
  }

  async function fetchPage(page) {
    // до 4 попыток сменить страницу и дождаться строк
    for (let attempt = 1; attempt <= 4; attempt++) {
      try {
        rm_h.mainBookmarksList.changePage(page);
        const n = await waitForRows(12000);
        if (n > 0) return {ok: true, rows: n};
        console.warn(`    page ${page}: 0 rows after wait (attempt ${attempt})`);
      } catch(e) {
        console.warn(`    page ${page} threw: ${e.message} (attempt ${attempt})`);
      }
      if (attempt < 4) await sleep(attempt * 1500);
    }
    return {ok: false, rows: 0};
  }

  async function switchTabWithRetry(code, label, maxAttempts) {
    for (let attempt = 1; attempt <= maxAttempts; attempt++) {
      try {
        rm_h.mainBookmarksList.changeStatusTab(code);
        await sleep(2500 + attempt * 800);
        const activeNav = document.querySelector('.toggle-bookmark-status.active');
        const activeLabel = activeNav ? activeNav.textContent.trim() : '';
        if (activeLabel === label || activeNav?.classList.contains('bookmark-nav-' + code)) {
          const rowCount = document.querySelectorAll('table tr.bookmark-row').length;
          if (rowCount > 0) return {ok: true};
        }
        if (attempt < maxAttempts) {
          console.warn(`    [attempt ${attempt}/${maxAttempts}] '${label}' not ready, waiting...`);
          await sleep(2000);
        }
      } catch(e) {
        console.warn(`    [attempt ${attempt}/${maxAttempts}] changeStatusTab threw: ${e.message}`);
        if (attempt < maxAttempts) await sleep(attempt * 2000);
        else return {ok: false, error: e.message};
      }
    }
    return {ok: false};
  }

  async function collectTab(code, label) {
    const sw = await switchTabWithRetry(code, label, 4);
    if (!sw.ok) {
      console.warn(`  ✗ could not switch to '${label}'`);
      return 0;
    }
    const maxPage = getMaxPage();
    console.log(`  '${label}': maxPage=${maxPage}`);
    let tabCount = 0;
    let emptyStreak = 0;
    for (let page = 1; page <= maxPage; page++) {
      const res = await fetchPage(page);
      if (!res.ok) {
        // последняя страница иногда пустая — допустимо, продолжаем
        if (page === maxPage) { console.log(`    last page ${page} empty — ok`); break; }
        emptyStreak++;
        if (emptyStreak >= 2) {
          console.warn(`  2 пустые страницы подряд на '${label}' — стоп`);
          break;
        }
        continue;
      }
      emptyStreak = 0;
      const added = parseCurrentPage(code, label, page);
      tabCount += added;
      if (page % 5 === 0 || page === maxPage) {
        console.log(`    page ${page}/${maxPage}: +${added} (tab total ${tabCount})`);
      }
    }
    console.log(`  → '${label}': ${tabCount} bookmarks`);
    return tabCount;
  }

  // MAIN PASS
  const failedTabs = [];
  let tabIdx = 0;
  for (const [code, fallbackLabel] of STANDARD_TABS) {
    tabIdx++;
    const label = tabLabels[code];
    console.log(`\n[tab ${tabIdx}/${STANDARD_TABS.length}] ${label} (${code})`);
    const count = await collectTab(code, label);
    if (count === 0) {
      console.warn(`  ⚠ '${label}' yielded 0 — will retry in pass 2`);
      failedTabs.push([code, label]);
    }
  }

  // RETRY PASS
  if (failedTabs.length > 0) {
    console.log(`\n=== RETRY PASS: ${failedTabs.length} tab(s) ===`);
    for (const [code, label] of failedTabs) {
      console.log(`\n[retry] ${label} (${code})`);
      await sleep(3000);
      await collectTab(code, label);
    }
  }

  // dedup
  const dedup = all.filter((it, i, arr) => arr.findIndex(x => x.bookmark_id === it.bookmark_id) === i);

  // ============================================================
  // SAVE
  // ============================================================
  const payload = { username, avatar, total: dedup.length, items: dedup };
  const blob = new Blob([JSON.stringify(payload, null, 2)], {type:'application/json'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'bookmarks_ALL.json';
  a.click();

  // Summary
  const byStatus = {};
  dedup.forEach(it => { byStatus[it.status_label||'?'] = (byStatus[it.status_label||'?']||0) + 1; });
  console.log('\n=== DONE ===');
  console.log('Total bookmarks:', dedup.length);
  console.log('By status tab:', byStatus);
  console.log('Avatar:', avatar ? 'captured' : 'not found');
  console.log('File bookmarks_ALL.json downloaded.');

  // Сверка с числом на сайте
  try {
    rm_h.mainBookmarksList.changeStatusTab('ALL');
    await sleep(2500);
    const expected = getTabTotalFromPagination();
    if (expected) {
      console.log(`Expected total (site "всего N"): ${expected}`);
      if (dedup.length < expected) {
        console.warn(`⚠ СОБРАНО ${dedup.length} ИЗ ${expected}! Не хватает ${expected - dedup.length}.`);
        console.warn('  Перезапусти скрипт — вкладки с 0 будут собраны заново (дубли не появятся).');
      } else {
        console.log('✓ Все закладки собраны.');
      }
    }
  } catch(e) {}
})();
