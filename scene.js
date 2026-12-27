// Plays the rendered film (render/scene.py) by scroll position: each frame is a place in the page, not a moment in time.
const { min, max, round, floor, abs, exp } = Math, clamp = (v, a, b) => min(b, max(a, v)), step = (x, a, b) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const NAMES = ['ReentrancyBank', 'balances', 'deposit()', 'withdraw()', 'withdrawAll()', '_pay()', '_clear()'];

export async function start({ stage, journey, chapters, onChapter }) {
  const tall = innerWidth < 1024 && innerHeight > innerWidth, dir = tall ? 'frames/tall/' : 'frames/wide/', get = async name => { const r = await fetch(dir + name); if (!r.ok) throw new Error(`${dir}${name}: ${r.status}`); return r; };
  const { last, count, sides, labels, version = '' } = await (await get('labels.json?' + Date.now())).json();   // the manifest is never cached; the frames carry its version
  const scrolled = () => { const r = journey.getBoundingClientRect(); return clamp(-r.top / (r.height / chapters), 0, last); };
  const index = s => round(s / last * (count - 1));

  // every frame stays in memory compressed; only those around the reader are decoded (a decoded one takes about 6 MB)
  const files = new Array(count), shown = new Map(), busy = new Set(), KEEP = 12;
  const load = async i => { files[i] ??= await (await get(`${String(i).padStart(4, '0')}.webp?${version}`)).blob(); };
  const decode = async i => {
    if (!files[i] || shown.has(i) || busy.has(i)) return;
    busy.add(i); try { shown.set(i, await createImageBitmap(files[i])); } finally { busy.delete(i); }
  };
  const around = here => {
    for (let d = 0; d <= KEEP; d++) for (const i of d ? [here + d, here - d] : [here]) if (busy.size < 6) decode(i).catch(() => {});
    for (const [i, b] of shown) if (abs(i - here) > KEEP * 1.5 && shown.size > 1) { b.close(); shown.delete(i); }
  };
  const nearest = here => { let best = -1; for (const i of shown.keys()) if (best < 0 || abs(i - here) < abs(best - here)) best = i; return best; };

  let at = scrolled(), then = performance.now(), W = 1, H = 1, dpr = 1, box;
  await load(index(at)); await decode(index(at));
  const canvas = document.createElement('canvas'), g = canvas.getContext('2d', { alpha: false }), { width: w0, height: h0 } = shown.get(index(at));
  const size = () => {
    W = stage.clientWidth; H = stage.clientHeight; dpr = min(devicePixelRatio, max(1, 1920 / W));   // more pixels than the film has would only cost time
    canvas.width = round(W * dpr); canvas.height = round(H * dpr);
    const k = (tall ? W / w0 : max(W / w0, H / h0)) * 1.03;   // fills a wide screen, sits above the text on a tall one; the margin is for the parallax
    box = { y: tall ? 0 : (H - h0 * k) / 2, w: w0 * k, h: h0 * k };
  };
  const tags = NAMES.map(name => { const e = document.createElement('span'); e.className = 'node'; e.textContent = name; e.setAttribute('aria-hidden', 'true'); stage.append(e); return e; });
  // drifting dust keeps the air alive while the page stands still
  const dust = Array.from({ length: tall ? 26 : 60 }, () => ({ x: Math.random(), y: Math.random(), z: .3 + Math.random() ** 2, a: Math.random() * 6.28 }));
  // film grain is a separate layer that the compositor shifts about, so it costs the canvas nothing
  const noise = document.createElement('canvas'); noise.width = noise.height = 200; const n = noise.getContext('2d'), d = n.createImageData(200, 200);
  for (let k = 0; k < d.data.length; k += 4) { d.data[k] = d.data[k + 1] = d.data[k + 2] = 255 * (Math.random() + Math.random()) / 2; d.data[k + 3] = 255; } n.putImageData(d, 0, 0);
  const film = document.createElement('div'); film.className = 'film'; film.style.backgroundImage = `url(${noise.toDataURL()})`; stage.append(film);
  const want = { x: 0, y: 0 }, look = { x: 0, y: 0 };
  addEventListener('pointermove', e => { if (e.pointerType === 'mouse') { want.x = e.clientX / innerWidth - .5; want.y = e.clientY / innerHeight - .5; } }, { passive: true });

  const frame = now => {
    const dt = min((now - then) / 1000, .1), goal = scrolled(); then = now;
    at = abs(goal - at) > 1.2 ? goal : at + (goal - at) * (1 - exp(-dt * 9));   // glide, but jump with a link that skips chapters
    look.x += (want.x - look.x) * min(1, dt * 4); look.y += (want.y - look.y) * min(1, dt * 4);
    const here = index(at); around(here);
    // a screen of another shape crops more from the side away from the subject
    const i = nearest(here), spare = W - box.w, x = clamp(spare / 2 * (1 + sides[i] * .45) - look.x * box.w * .024, spare, 0), y = box.y - (tall ? 0 : look.y * box.h * .024);
    g.setTransform(dpr, 0, 0, dpr, 0, 0); if (tall) { g.fillStyle = '#0a0204'; g.fillRect(0, 0, W, H); }
    g.imageSmoothingQuality = 'high'; g.drawImage(shown.get(i), x, y, box.w, box.h);
    g.globalCompositeOperation = 'lighter';
    for (const p of dust) {
      p.x = (p.x + dt * .006 * p.z) % 1; p.y = (p.y - dt * .008 * p.z + 1) % 1; p.a += dt * .7;
      const px = (((p.x - look.x * .05 * p.z - at * .06 * p.z) % 1) + 1) % 1 * W;
      g.fillStyle = `rgba(255,150,160,${(.1 + .12 * Math.sin(p.a)) * p.z})`; g.beginPath(); g.arc(px, p.y * (tall ? box.h : H), p.z * 1.5, 0, 6.3); g.fill();
    }
    g.globalCompositeOperation = 'source-over';

    const spots = labels[i], seen = step(at, 1.32, 1.42) * (1 - step(at, 2.46, 2.54)), path = step(at, 1.72, 2);
    tags.forEach((e, n) => { e.style.opacity = spots ? seen * (n === 1 || n === 3 ? 1 : 1 - path) : 0; if (spots) e.style.transform = `translate(${(x + spots[n][0] * box.w).toFixed(1)}px,${(y + spots[n][1] * box.h).toFixed(1)}px) translate(-50%,-50%)`; });
    onChapter(min(floor(at + .3), chapters - 1), at);
  };
  size(); new ResizeObserver(size).observe(stage); frame(then); stage.append(canvas); stage.classList.add('live');
  let running = 0; const loop = t => { frame(t); running = requestAnimationFrame(loop); };
  new IntersectionObserver(([e]) => { cancelAnimationFrame(running); if (e.isIntersecting) { then = performance.now(); running = requestAnimationFrame(loop); } }).observe(stage);

  // a coarse film first, then the frames between, always those nearest to the reader; a lost frame is covered by its neighbour
  for (const gap of [16, 4, 1]) {
    const todo = [...files.keys()].filter(i => i % gap === 0 && !files[i]);
    await Promise.all(Array.from({ length: 6 }, async () => {
      while (todo.length) { const here = index(at); let n = 0; todo.forEach((v, k) => { if (abs(v - here) < abs(todo[n] - here)) n = k; }); await load(todo.splice(n, 1)[0]).catch(() => {}); }
    }));
  }
}
