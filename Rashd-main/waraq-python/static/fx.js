// حركات الواجهة فقط (Parallax وظهور تدريجي). إن لم تعمل، تبقى الصفحات سليمة.
(() => {
  const root = document.documentElement;
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  root.classList.add('js');
  document.querySelectorAll('.stats>div,.cols>.panel,.panel.table,.panel.fields,.quick').forEach(el => el.classList.add('reveal'));
  const items = [...document.querySelectorAll('.reveal')];
  if (calm || !('IntersectionObserver' in window)) items.forEach(el => el.classList.add('in'));
  else {
    const io = new IntersectionObserver(entries => entries.forEach(e => {
      if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); }
    }), { threshold: .12 });
    items.forEach((el, i) => { el.style.setProperty('--d', (i % 6) * 70 + 'ms'); io.observe(el); });
  }
  // مشاهد الواجهة الافتتاحية: التمرير يقود الحركة (لقطات مثبّتة كما في الفيديو المرجعي)
  const story = document.querySelector('.story');
  if (story && !calm) {
    root.classList.add('pinned');
    const $ = s => story.querySelector(s);
    const [sky, frame, worker, ground, dust, copy, ceil, s1, s2bg, copy2] =
      ['.l-sky', '.l-frame', '.l-worker', '.l-ground', '.l-dust', '.hero-copy', '.ceiling', '.s1', '.s2bg', '.copy2'].map($);
    const clamp = v => Math.min(1, Math.max(0, v));
    const seg = (a, b, p) => clamp((p - a) / (b - a));
    const ease = t => t * t * (3 - 2 * t);
    const move = (el, y, extra = '') => { el.style.transform = `translate3d(0,${y.toFixed(2)}vh,0)${extra}`; };
    const frameDraw = () => {
      const p = clamp(-story.getBoundingClientRect().top / (story.offsetHeight - innerHeight));
      const a = seg(0, .5, p);
      move(sky, -a * 8, ` scale(${(1 + .3 * a).toFixed(3)})`);
      move(frame, -a * 18); move(worker, -a * 34); move(ground, -a * 30); move(dust, -a * 10);
      move(copy, -a * 45); copy.style.opacity = (1 - seg(.08, .3, p)).toFixed(3);
      ceil.style.opacity = seg(.2, .48, p).toFixed(3);
      ceil.style.transform = `translate3d(0,${(-ease(seg(.5, .85, p)) * (innerHeight + 150)).toFixed(1)}px,0)`;
      s1.style.visibility = p > .52 ? 'hidden' : 'visible';
      s2bg.style.transform = `scale(${(1.2 - .2 * ease(seg(.5, 1, p))).toFixed(3)})`;
      move(copy2, (1 - ease(seg(.6, .88, p))) * 60); copy2.style.opacity = seg(.6, .78, p).toFixed(3);
    };
    let waiting = false;
    const request = () => { if (!waiting) { waiting = true; requestAnimationFrame(() => { waiting = false; frameDraw(); }); } };
    addEventListener('scroll', request, { passive: true });
    addEventListener('resize', request);
    frameDraw();
  }
  const layers = [...document.querySelectorAll('[data-depth]')];
  if (calm || !layers.length) return;
  let queued = false;
  const draw = () => {
    queued = false;
    const y = scrollY;
    if (y > innerHeight * 1.6 && layers[0].closest('.hero')) return; // الطبقات خلف المحتوى
    for (const l of layers) l.style.transform = `translate3d(0,${(-y * l.dataset.depth).toFixed(1)}px,0)`;
  };
  addEventListener('scroll', () => { if (!queued) { queued = true; requestAnimationFrame(draw); } }, { passive: true });
  draw();
})();
