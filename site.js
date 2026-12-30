const $ = selector => document.querySelector(selector);
function openRequirements() {
  if (location.hash === "#requirements") $("#requirements").open = true;
}
openRequirements();
window.addEventListener("hashchange", openRequirements);
$('a[href="#requirements"]').addEventListener("click", () => { $("#requirements").open = true; });
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const scene = $("#scene"), dial = $("#dial");
let frame, draw;
function paint() {
  frame = 0;
  const length = scene.offsetHeight - $(".hero").offsetHeight;
  const p = reduced.matches || length <= 0 ? 0 : Math.min(1, Math.max(0, -scene.getBoundingClientRect().top / length));
  scene.style.setProperty("--p", p);
  $(".hero").inert = p > .93;
  $(".intro").inert = p > .42;
  $("#tour").style.setProperty("--enter", reduced.matches ? 1 : Math.max(0, Math.min(1, (innerHeight - $("#tour").getBoundingClientRect().top) / (innerHeight * .42))));
  if (scene.getBoundingClientRect().bottom > 0) draw?.(p);
}
function schedule() { if (!frame) frame = requestAnimationFrame(paint); }
addEventListener("scroll", schedule, {passive:true});
addEventListener("resize",schedule);
reduced.addEventListener("change",schedule);
schedule();
function initialize() {
try {
  draw = createCompass(dial, $("#brand"));
  if (draw) { draw(0); dial.classList.add("ready"); }
} catch (error) { console.warn("Using static compass", error); }
}
if ($("#brand").complete) initialize();
else $("#brand").addEventListener("load", initialize, {once:true});
dial.addEventListener("webglcontextlost", () => { draw = null; dial.classList.remove("ready"); });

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
