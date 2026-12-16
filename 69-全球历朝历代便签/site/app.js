/* 前端只做一件事：**把年份映射到视频时间**，并显示对应的两行文字。
 *
 * 为什么不做成"网页里画地图"：
 *   疆域数据（historical-basemaps / jiangshan-map）都是 GPL-3.0。
 *   把 GeoJSON 放进静态资源、随网页发给浏览器 = 再分发，会触发 GPL 的传染性条款。
 *   所以地图**只存在于预渲染的视频里**，前端拿到的只有本项目自己写的年表文字。
 *   这条取舍在 README「为什么前端不画地图」里有完整说明。
 */

const VIDEO_SRC = '全球疆域演变.mp4';   // 把成片放到 site/ 下，或改成 out/ 的相对路径

const $ = id => document.getElementById(id);
const film = $('film'), slider = $('slider'), playBtn = $('play');

let rows = [], duration = 900, dragging = false;

// ---------------------------------------------------------------- 载入
fetch('timeline.json')
  .then(r => r.json())
  .then(data => {
    rows = data.rows;
    duration = data.meta.duration;
    $('total').textContent = mmss(duration);
    buildChapters(data.chapters);
    buildTicks(data.meta.yearStart, data.meta.yearEnd);
    paint(0);
  })
  .catch(() => { /* timeline 缺失时下面照常工作，只是没有文字 */ });

film.src = VIDEO_SRC;
film.addEventListener('error', () => $('fallback').classList.add('on'));
film.addEventListener('loadedmetadata', () => {
  duration = film.duration || duration;
  $('total').textContent = mmss(duration);
  paint(film.currentTime);
});
film.addEventListener('timeupdate', () => {
  if (!dragging) { slider.value = Math.round(film.currentTime / duration * 1000); paint(film.currentTime); }
});

// ---------------------------------------------------------------- 拖动
slider.addEventListener('input', () => {
  dragging = true;
  const t = slider.value / 1000 * duration;
  $('clock').textContent = mmss(t);
  paint(t);
});
slider.addEventListener('change', () => {
  const t = slider.value / 1000 * duration;
  // 用 seek 而不是播放：拖动时立刻看到那一帧
  if (film.readyState >= 1) film.currentTime = t;
  dragging = false;
});

playBtn.addEventListener('click', () => {
  if (film.paused) { film.play(); playBtn.textContent = '❚❚'; }
  else { film.pause(); playBtn.textContent = '▶'; }
});
film.addEventListener('ended', () => { playBtn.textContent = '▶'; });

// 空格播放/暂停，左右键微调
addEventListener('keydown', e => {
  if (e.code === 'Space') { e.preventDefault(); playBtn.click(); }
  if (e.code === 'ArrowRight') { film.currentTime = Math.min(duration, film.currentTime + 5); }
  if (e.code === 'ArrowLeft') { film.currentTime = Math.max(0, film.currentTime - 5); }
});

// ---------------------------------------------------------------- 渲染
function paint(t) {
  $('clock').textContent = mmss(t);
  if (!rows.length) return;

  // 找到覆盖 t 的那一行；用二分，116 行虽小但滚动时会被高频调用
  let lo = 0, hi = rows.length - 1, k = 0;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (rows[mid].t1 <= t) lo = mid + 1;
    else if (rows[mid].t0 > t) hi = mid - 1;
    else { k = mid; break; }
    k = Math.min(Math.max(lo, 0), rows.length - 1);
  }
  const r = rows[k];
  if (!r) return;

  // 年份在段内线性推进 —— 与视频里的读数同一条曲线
  const p = r.t1 > r.t0 ? Math.min(1, Math.max(0, (t - r.t0) / (r.t1 - r.t0))) : 0;
  const y = Math.round(r.y0 + (r.y1 - r.y0) * p);
  $('year').textContent = y < 0 ? `前 ${-y}` : `${y}`;
  $('cn').textContent = r.china;
  $('wd').textContent = r.world;

  // 章节条
  const chs = $('chapters').children;
  for (let i = 0; i < chs.length; i++) {
    const a = +chs[i].dataset.from, b = +chs[i].dataset.to;
    chs[i].className = (y >= a && y < b) ? 'cur' : (y >= b ? 'done' : '');
  }
}

function buildChapters(chapters) {
  const box = $('chapters');
  box.innerHTML = '';
  for (const c of chapters) {
    const i = document.createElement('i');
    i.dataset.from = c.from;
    i.dataset.to = c.to;
    i.title = c.name;
    box.appendChild(i);
  }
}

function buildTicks(y0, y1) {
  const box = $('ticks');
  box.innerHTML = '';
  const marks = [-1600, -1000, -500, 1, 500, 1000, 1500, 1912];
  for (const m of marks) {
    if (m < y0 || m > y1 + 1) continue;
    const s = document.createElement('span');
    s.textContent = m < 0 ? `前${-m}` : `${m}`;
    box.appendChild(s);
  }
}

function mmss(s) {
  s = Math.max(0, Math.round(s));
  const m = Math.floor(s / 60);
  return `${m}:${String(s % 60).padStart(2, '0')}`;
}
