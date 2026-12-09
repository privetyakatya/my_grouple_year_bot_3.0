/* === privetyakatya tweets auto-collector ===
   Paste into DevTools Console (F12) on https://2.mintmanga.one/internal/user/twitts
   Fetches every 500-tweet page, downloads tweets_ALL.json when done.
*/
(async function(){
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const all = [];
  // First, find total tweet count from the page (look for "Всего N" or count pages)
  let total = 0;
  const bodyText = document.body.innerText;
  let m = bodyText.match(/всего\s+(\d+)/i);
  if (m) total = parseInt(m[1]);
  // Or estimate from pagination links
  if (!total) {
    const offsets = [...document.querySelectorAll('a[href*="offset="]')].map(a => parseInt((a.href.match(/offset=(\d+)/)||[])[1]||0));
    const maxOffset = Math.max(0, ...offsets);
    total = maxOffset + 500; // approximate
  }
  console.log('Estimated total tweets:', total);
  const pages = Math.ceil(total / 500);
  console.log('Pages to fetch:', pages);
  for (let p = 0; p < pages; p++) {
    const offset = p * 500;
    console.log(`Fetching page ${p+1}/${pages} (offset=${offset})...`);
    let html;
    try {
      const resp = await fetch(`/internal/user/twitts?offset=${offset}`, {credentials: 'include'});
      html = await resp.text();
    } catch(e) { console.warn('fetch failed at offset', offset, e); continue; }
    // parse tweets from the returned HTML
    const doc = new DOMParser().parseFromString(html, 'text/html');
    const rows = doc.querySelectorAll('table tr');
    let added = 0;
    rows.forEach(r => {
      const text = r.textContent.replace(/\s+/g, ' ').trim();
      const tm = text.match(/^(.+?)\s+(\d+)\s*[-–]\s*(\d+)\s+(.+?)\s+(\d{2}\.\d{2}\.\d{4})\s*$/);
      if (tm) {
        all.push({work: tm[1].trim(), vol: tm[2], chap: tm[3], comment: tm[4].trim(), date: tm[5], offset});
        added++;
      }
    });
    console.log(`  offset ${offset}: ${added} tweets (total ${all.length})`);
    await sleep(800);
  }
  // dedupe
  const seen = new Set(); const dedup = [];
  for (const t of all) { const k = t.date+'|'+t.work+'|'+t.comment.slice(0,40); if (!seen.has(k)) { seen.add(k); dedup.push(t); } }
  const blob = new Blob([JSON.stringify({username:'privetyakatya', total: dedup.length, tweets: dedup}, null, 2)], {type:'application/json'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'tweets_ALL.json';
  a.click();
  console.log('DONE. Total tweets:', dedup.length, '— file tweets_ALL.json downloaded.');
})();
