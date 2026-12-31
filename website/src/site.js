const $ = selector => document.querySelector(selector);
function openRequirements() {
  if (location.hash === "#requirements") $("#requirements").open = true;
}
openRequirements();
window.addEventListener("hashchange", openRequirements);
$('a[href="#requirements"]').addEventListener("click", () => { $("#requirements").open = true; });
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const scene = $("#scene"), dial = $("#dial");
const hero = $(".hero"), intro = $(".intro"), tour = $("#tour"), fallback = $(".fallback");
const circle = Math.PI * 2;
const cruise = circle / 80; // one slow counterclockwise revolution every 80 seconds
let draw, frame = 0, last = 0, lastY = scrollY;
let dirty = true, visible = false, progress = 0, angle = 0, boost = 0;

function schedule() {
  if (!frame && !document.hidden) frame = requestAnimationFrame(paint);
}
function layoutChanged() {
  dirty = true;
  schedule();
}
function paint(now) {
  frame = 0;
  if (document.hidden) return;
  if (dirty) {
    // Read layout only when the page moves. Idle frames only update the 3D rotation.
    const bounds = scene.getBoundingClientRect();
    const length = bounds.height - hero.offsetHeight;
    const enter = (innerHeight - tour.getBoundingClientRect().top) / (innerHeight * .42);
    const y = Math.max(0, scrollY);
    progress = reduced.matches || length <= 0 ? 0 : Math.min(1, Math.max(0, -bounds.top / length));
    const onScreen = bounds.bottom > 0 && bounds.top < innerHeight && progress < 1;
    if (visible && onScreen && !reduced.matches) {
      // Feed scroll distance into a decaying angular velocity, without reversing on return.
      boost = Math.min(5.5, boost + Math.abs(y - lastY) * 14 / innerHeight);
    } else {
      boost = 0;
      last = 0;
    }
    lastY = y;
    visible = onScreen;
    scene.style.setProperty("--p", progress);
    hero.inert = progress > .93;
    intro.inert = progress > .42;
    tour.style.setProperty("--enter", reduced.matches ? 1 : Math.max(0, Math.min(1, enter)));
    dirty = false;
  }
  if (!visible) return;
  if (reduced.matches) {
    angle = 0;
  } else {
    schedule();
    // Bound the idle GPU load, then use full frame rate during the scroll transition.
    const elapsed = last ? Math.min((now - last) / 1000, .12) : 0;
    if (last && elapsed < 1 / 32 && boost < .03) return;
    const decay = Math.exp(-elapsed / .32);
    angle = (angle + cruise * elapsed + boost * .32 * (1 - decay)) % circle;
    boost *= decay;
    last = now;
  }
  if (draw) draw(progress, angle);
  else fallback.style.transform = "rotate(" + (-angle) + "rad)";
}
addEventListener("scroll", layoutChanged, {passive:true});
addEventListener("resize", layoutChanged);
addEventListener("pageshow", layoutChanged);
reduced.addEventListener("change", layoutChanged);
document.addEventListener("visibilitychange", () => {
  cancelAnimationFrame(frame);
  frame = last = boost = 0;
  lastY = scrollY;
  layoutChanged();
});
function initialize() {
  try {
    draw = createCompass(dial, $("#brand"));
    if (draw) {
      draw(progress, angle);
      dial.classList.add("ready");
    }
  } catch (error) { draw = null; console.warn("Using static compass", error); }
  layoutChanged();
}
if ($("#brand").complete) initialize();
else $("#brand").addEventListener("load", initialize, {once:true});
dial.addEventListener("webglcontextlost", event => {
  event.preventDefault();
  draw = null;
  dial.classList.remove("ready");
  layoutChanged();
});
dial.addEventListener("webglcontextrestored", initialize);

const stages = document.querySelectorAll(".stages button");
const scenes = document.querySelectorAll("#role-preview article");
stages.forEach((stage, index) => stage.addEventListener("click", () => {
  stages.forEach((item, i) => item.setAttribute("aria-pressed", String(i === index)));
  scenes.forEach((item, i) => item.hidden = i !== index);
}));
if ("IntersectionObserver" in window && !reduced.matches) {
  const reveal = new IntersectionObserver(entries => {
    for (const {target, isIntersecting} of entries) {
      if (!isIntersecting) continue;
      target.classList.add("arrived");
      reveal.unobserve(target);
    }
  });
  document.querySelectorAll("#workflow, #download, #privacy > div, #faq, #feedback").forEach(el => reveal.observe(el));
}

{
  const gallery = document.querySelector('.insights');
  gallery?.querySelectorAll('[data-view]').forEach(button => {
    button.addEventListener('click', () => {
      gallery.querySelector('[aria-pressed=true]').setAttribute('aria-pressed', 'false');
      button.setAttribute('aria-pressed', 'true');
      gallery.querySelector('p').textContent = button.dataset.copy;
      const image = gallery.querySelector('img');
      image.src = gallery.querySelector('a').href = button.dataset.view + '.png';
      image.alt = button.textContent + ' in CareerOS. Open full screenshot';
      if (!matchMedia('(prefers-reduced-motion: reduce)').matches)
        image.animate([{opacity: .45}, {opacity: 1}], {duration: 260});
    });
  });
}
