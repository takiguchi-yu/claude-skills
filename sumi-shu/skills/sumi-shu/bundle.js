/* Sumi Shu の部品の JS。絞り込み（.filter）と目次（.toc）を動かす。どちらかを使うページだけ、body の最後に置いた script 要素に貼る */

/* Filter: 次の表を、1 列目の語で絞り込む。ボタンと件数は表から作る */
for (const box of document.querySelectorAll('.filter')) {
  const table = box.nextElementSibling?.querySelector('table');
  if (!table?.tHead) continue;
  const rows = [...table.tBodies[0].rows], heads = [...table.tHead.rows[0].cells], key = r => r.cells[0].textContent.trim();
  for (const name of ['', ...new Set(rows.map(key))]) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = `${name || 'すべて'} ${rows.filter(r => !name || key(r) === name).length}\u00a0件`;
    button.setAttribute('aria-pressed', !name);
    button.addEventListener('click', () => {
      // 最初に押したときの列の幅を割合で固定する。行が減っても列が動かない
      if (!heads[0].style.width) heads.map(h => h.offsetWidth / table.offsetWidth * 100 + '%').forEach((w, i) => heads[i].style.width = w);
      for (const b of box.children) b.setAttribute('aria-pressed', b === button);
      for (const r of rows) r.hidden = !!name && key(r) !== name;
    });
    box.append(button);
  }
}

/* Toc: いま読んでいる節を示す。読む位置の線を上端が越えた、最後の節を選ぶ */
{
  const target = a => document.getElementById(decodeURIComponent(a.hash.slice(1)));
  const links = [...document.querySelectorAll('.toc a')].filter(target);
  const top = a => target(a).getBoundingClientRect().top;
  const mark = () => {
    // 線は画面の上から 4 分の 1。ページの終わりが近づくにつれて下端まで下ろし、画面の上まで上がりきらない節にも順番を回す
    const room = document.documentElement.scrollHeight - innerHeight;
    const drop = innerHeight * 3 / 4;
    const line = innerHeight - drop * Math.min(1, (room - scrollY) / Math.min(room, drop));
    const chosen = links.find(a => a.hash === location.hash);
    // 選ばれた節が、飛んだ先の位置にある間はそれを示す
    const now = chosen && top(chosen) > -2 && top(chosen) < line ? chosen
      : scrollY && links.findLast(a => top(a) < line) || links[0];
    for (const a of links) a.setAttribute('aria-current', a === now);
  };
  for (const a of links) target(a).tabIndex = -1; // 目次から飛んだとき、キーボードの続きをその節から始める
  if (links.length) {
    for (const event of ['scroll', 'resize', 'hashchange']) addEventListener(event, mark);
    mark();
  }
}
