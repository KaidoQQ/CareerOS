const $ = selector => document.querySelector(selector);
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
