// The demo lives entirely in this page. No application API or persistence.
const jobs = [
  ["Backend Engineer", "Northwind", "Kraków", "Hybrid", "Interview", "Python, PostgreSQL, FastAPI", "We'd like to invite you to a technical interview on Thursday at 10:00."],
  ["ML Engineer", "Orbit Labs", "Warsaw", "Remote", "Applied", "Python, scikit-learn, SQL", "Thank you for applying. Our engineering team is reviewing your application."],
  ["Data Engineer", "Copperline", "Gdańsk", "Remote", "Saved", "Python, SQL, ETL", ""],
  ["Python Developer", "Forma", "Kraków", "On-site", "Saved", "Django, Redis, Docker", ""],
  ["API Engineer", "Meridian", "Warsaw", "Hybrid", "Applied", "REST, Python, OpenAPI", ""]
].map(([role, company, city, mode, status, skills, reply]) => ({
  role, company, city, mode, status, skills, reply,
  draft: `Hello ${company} team,\n\nI'm interested in the ${role} position. My recent work with ${skills} fits the role. I'd love to walk you through a project and learn about your team.`
}));

const $ = selector => document.querySelector(selector);
const rows = $("#rows"), panel = $("#panel"), search = $("#search");
let current = jobs[0], filter = "All", view = "Overview";
function renderPanel() {
  const {company, role, city, mode, skills, reply, status, draft} = current;
  panel.innerHTML = `<small>${status}</small><h3>${role}</h3>
    <p>${company} · ${city} · ${mode}</p><div class="tabs"></div><div class="content"></div>`;
  for (const name of ["Overview", "Letter", "Reply"]) {
    const button = document.createElement("button");
    button.textContent = name;
    button.setAttribute("aria-pressed", view === name);
    button.onclick = () => { view = name; renderPanel(); $(".tabs [aria-pressed=true]").focus({preventScroll:true}); };
    $(".tabs").append(button);
  }
  const content = $(".content");
  if (view === "Letter") {
    content.innerHTML = '<label>Demo draft<textarea rows="6"></textarea></label><small>Changes stay here until you reload.</small>';
    const field = content.querySelector("textarea");
    field.value = draft;
    field.oninput = () => { current.draft = field.value; };
  } else if (view === "Reply") {
    content.innerHTML = `<b>${reply ? company + " · Recruiting" : "No reply yet"}</b><p>${reply}</p>`;
  } else {
    content.innerHTML = `<b>Skills</b><p>${skills}</p><b>Application history</b><ol>${["Saved","Applied","Interview"].slice(0, ["Saved","Applied","Interview"].indexOf(status)+1).map(s=>"<li>"+s+"<br><small>"+({Saved:"Vacancy added to your workspace",Applied:"Application sent to "+company,Interview:"Invitation received · See Reply"})[s]+"</small></li>").join("")}</ol>`;
  }
}
function render() {
  const matches = jobs.filter(j => (filter === "All" || j.status === filter) &&
    (j.role+" "+j.company+" "+j.skills).toLowerCase().includes(search.value.trim().toLowerCase()));
  if (!matches.includes(current)) { current = matches[0]; view = "Overview"; }
  rows.replaceChildren();
  panel.hidden = !current;
  if (!current) { rows.textContent = "No matches. Try another role or filter."; return; }
  for (const job of matches) {
    const row = document.createElement("button");
    row.setAttribute("aria-pressed", current === job);
    row.innerHTML = `<span><b>${job.role}</b><br>${job.company}</span><small>${job.status}</small>`;
    row.onclick = () => {
      current = job; view = "Overview"; render();
      $("#rows [aria-pressed=true]").focus({preventScroll:true});
      if (innerWidth < 760) panel.scrollIntoView({block:"nearest"});
    };
    rows.append(row);
  }
  renderPanel();
}
search.oninput = render;
for (const button of document.querySelectorAll(".filters button")) {
  button.onclick = () => {
    filter = button.textContent;
    $(".filters [aria-pressed=true]").setAttribute("aria-pressed", false);
    button.setAttribute("aria-pressed",true);
    render();
  };
}
render();
$("#workspace").hidden = false;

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
