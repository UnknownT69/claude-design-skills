// Run in the reel's tab. Lays frames of the playing video out on one stamped sheet over the
// page, ready for a single screenshot. Nothing is downloaded or sent anywhere.
// FROM and TO are seconds; TO = 0 means the end. Run again with a shorter range for detail.
const FROM = 0, TO = 0, COUNT = 20;
document.getElementById('reel-sheet')?.remove();
const v = [...document.querySelectorAll('video')].filter(x => x.duration > 0)
  .sort((a, b) => b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight)[0];
if (!v) throw new Error('No video on this page yet. Wait a few seconds and try again.');
v.pause();
const end = Math.min(TO || v.duration, v.duration) - 0.3, len = end - FROM;
const times = FROM === 0 && len > 8 ? [0.1, 1, 2, 3] : [];  // look closely at the hook
const first = times.length ? 3 : FROM, left = COUNT - times.length;
for (let i = 1; i <= left; i++) times.push(first + (end - first) * i / left);
// Pick the number of columns that gives the biggest frames in this window
const shape = v.videoHeight / v.videoWidth, W = innerWidth - 20, H = innerHeight - 4;
let cols = 1, w = 0;
for (let c = 1; c <= COUNT; c++) {
  const size = Math.min(W / c, H / Math.ceil(COUNT / c) / shape);
  if (size > w) { w = size; cols = c; }
}
const S = 2, h = w * shape, canvas = document.createElement('canvas');
canvas.width = cols * w * S; canvas.height = Math.ceil(COUNT / cols) * h * S;
canvas.style.cssText = `display:block;width:${cols * w}px`;
const g = canvas.getContext('2d');
g.scale(S, S); g.font = '13px sans-serif';
const seek = t => new Promise(done => {
  const stop = setTimeout(done, 3000);
  v.addEventListener('seeked', () => { clearTimeout(stop); setTimeout(done, 60); }, { once: true });
  v.currentTime = t;
});
for (let i = 0; i < COUNT; i++) {
  await seek(times[i]);
  const x = i % cols * w, y = Math.floor(i / cols) * h;
  g.drawImage(v, x, y, w, h);
  g.fillStyle = '#000'; g.fillRect(x, y, 44, 17);
  g.fillStyle = '#ff0'; g.fillText(v.currentTime.toFixed(1) + 's', x + 3, y + 13);
}
const sheet = document.createElement('div');
sheet.id = 'reel-sheet';
sheet.style.cssText = 'position:fixed;inset:0;z-index:2147483647;background:#222';
sheet.append(canvas);
document.documentElement.append(sheet);
`${COUNT} frames, reel is ${v.duration.toFixed(1)}s, ${v.videoWidth}x${v.videoHeight}`;
