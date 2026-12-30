const reduced = matchMedia("(prefers-reduced-motion: reduce)");
// Only go back to a known CareerOS page. A direct link still has a safe home.
document.querySelector(".back").addEventListener("click", event => {
  if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey || event.button) return;
  event.preventDefault();
  const nav = window.navigation;
  const previous = nav?.entries()[nav.currentEntry?.index - 1]?.url;
  const localPages = ["./", "index.html", "beta.html"].map(path => new URL(path, location.href).href);
  if (previous && localPages.includes(previous.split(/[?#]/)[0])) history.back();
  else location.replace(event.currentTarget.href);
});

function reveal(element) {
  if (reduced.matches || !element || !element.getClientRects().length) return;
  element.getAnimations().forEach(animation => animation.cancel());
  element.animate([
    {transform:"translateY(24px)", opacity:0},
    {transform:"translateY(0)", opacity:1}
  ], {duration:520, easing:"cubic-bezier(.2,.72,.2,1)"});
}

// The demo lives entirely in this page. No application API or persistence.
const jobs = [
  ["Backend Engineer", "Northwind", "Toronto", "Hybrid", "Interview", "Python, PostgreSQL, FastAPI", "We'd like to invite you to a technical interview on Thursday at 10:00."],
  ["ML Engineer", "Orbit Labs", "Singapore", "Remote", "Applied", "Python, scikit-learn, SQL", "Thank you for applying. Our engineering team is reviewing your application."],
  ["Data Engineer", "Copperline", "Sydney", "Remote", "Saved", "Python, SQL, ETL", ""],
  ["Python Developer", "Forma", "Toronto", "On-site", "Saved", "Django, Redis, Docker", ""],
  ["API Engineer", "Meridian", "Singapore", "Hybrid", "Applied", "REST, Python, OpenAPI", ""]
].map(([role, company, city, mode, status, skills, reply]) => ({
  role, company, city, mode, status, skills, reply,
  draft: `Hello ${company} team,\n\nI'm interested in the ${role} position. My recent work with ${skills} fits the role. I'd love to walk you through a project and learn about your team.`
}));

const $ = selector => document.querySelector(selector);
const rows = $("#rows"), panel = $("#panel"), search = $("#search");
let current = jobs[0], filter = "All", view = "Overview";
function renderPanel() {
  const previous = panel.dataset.item;
  panel.dataset.item = current.company;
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
  reveal(previous === current.company ? content : panel);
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

// Guided examples use fixed fixtures. Cancel pending steps on navigation.
const paths = [...document.querySelectorAll("#paths button")];
const guide = $("#guide"), sample = $("#sample");
const scenarios = [
  null,
  ["Find a match", "Choose a role", "Scan listings", "Compare skills", "Save vacancy"],
  ["Draft a letter", "Pick a tone", "Generate draft", "Review changes", "Save draft"],
  ["Check replies", "Sync inbox", "Sort messages", "Review invitation", "Confirm a time"]
];
const exampleRoles = [
  { title:"Backend Engineer", company:"Pineworks", skills:"Python, FastAPI, PostgreSQL", gap:"Kafka",
    project:"I built a Python API that tracks inventory changes in PostgreSQL.", city:"Toronto · Remote" },
  { title:"Data Engineer", company:"Copperline", skills:"Python, SQL, ETL", gap:"Airflow",
    project:"I built a Python pipeline that validates daily imports and loads them into SQL tables.", city:"Sydney · Remote" }
];
let path = 0, pending, role = exampleRoles[0], tone = 0, letter = "", slot = "";
function switchPath(index) {
  clearTimeout(pending);
  cancelAnimationFrame(loadFrame);
  path = index;
  paths.forEach((el,i) => el.setAttribute("aria-pressed", i === index));
  $("#workspace").hidden = !!index;
  $("#walkthrough").hidden = !index;
  if (!index) {
    reveal($("#workspace"));
    return;
  }
  reveal(guide);
  [null, chooseRole, chooseTone, inbox][index]();
}

function step(number, title, body, action, next) {
  const [name, ...labels] = scenarios[path];
  guide.innerHTML = `<small>Scenario 0${path} / 03</small><h3>${name}</h3>
    <ol>${labels.map((label,i)=>`<li class="${i<number?"done":i===number?"now":""}">${label}</li>`).join("")}</ol>
    <button class="restart">Restart scenario</button>`;
  $(".restart").onclick = () => { switchPath(path); paths[path].focus({preventScroll:true}); };
  sample.innerHTML = `<small>${number===4 ? "Complete" : "Step "+(number+1)+" of 4"}</small>
    <h3 tabindex="-1">${title}</h3>${body}
    <button class="button next">${action}</button>`;
  reveal(sample);
  $(".next").onclick = next;
  if (!paths.includes(document.activeElement)) $("#sample h3").focus({preventScroll:true});
  if (innerWidth < 760 && !paths.includes(document.activeElement) && sample.getBoundingClientRect().top > innerHeight*.55)
    sample.scrollIntoView({block:"start"});
}

// Use a single clock for the visible fill, accessible progress and stage text.
let loadFrame;
function loading(messages, next) {
  sample.innerHTML = `<div class="loading">
    <div class="pulse" aria-hidden="true"></div>
    <h3 role="status"></h3>
    <div class="track" role="progressbar" aria-label="Demo progress" aria-valuenow="0">
      <div class="fill"></div>
    </div>
  </div>`;
  const bar = $(".track"), fill = $(".fill"), label = $(".loading h3");
  const travel = 670, hold = 220, period = travel + hold;
  let start, stage = -1;
  reveal(sample);
  function frame(now) {
    start ??= now;
    const elapsed = now - start;
    const index = Math.min(messages.length - 1, Math.floor(elapsed / period));
    if (stage !== index) {
      stage = index;
      label.textContent = messages[index];
      reveal(label);
    }
    const t = Math.min(1, (elapsed - index * period) / travel);
    const eased = t * t * (3 - 2 * t);
    const progress = reduced.matches ? 1 : (index + eased) / messages.length;
    fill.style.transform = "scaleX(" + progress + ")";
    bar.setAttribute("aria-valuenow", Math.round(progress * 100));
    if (reduced.matches || elapsed >= messages.length * period) {
      pending = setTimeout(next, reduced.matches ? 120 : 70);
    } else {
      loadFrame = requestAnimationFrame(frame);
    }
  }
  loadFrame = requestAnimationFrame(frame);
}
function chooseRole() {
  step(0, "What are you looking for?", '<p>Search a sample of 24 listings across Canada, Singapore and Australia using a demo profile.</p>'+
    exampleRoles.map((j,i)=>`<label class="choice"><input type="radio" name="role" value="${i}" ${j===role?"checked":""}>
      <span><b>${j.title}</b><br>${j.skills}</span></label>`).join(""), "Scan vacancies", () => {
    role = exampleRoles[$("#sample :checked").value];
    loading(["Reading listings…","Removing 4 duplicates…","Ranking 20 vacancies…"], matches);
  });
}
function matches() {
  step(1,"3 matches across markets",`<p>24 listings · 4 duplicates · 17 outside your filters</p>
    <div class="record"><small>Best match</small><h4>${role.title} · ${role.company}</h4>${role.city}</div>
    <p>Also found · ${role.title} at Forma and Orbit Labs</p>`, "Check best match", () =>
    loading(["Reading demo CV…","Comparing required skills…"], compare));
}
function compare() {
  step(2, "3 of 4 skills matched",`<p>${role.company} · ${role.title}</p>
    <div class="record"><small>Found in the sample CV</small><h4>${role.skills}</h4>${role.project}</div>
    <p>Missing from CV · ${role.gap}. We’ll leave it out of the draft.</p>`, "Preview vacancy", preview);
}
function preview(){
  step(3,role.title,`<p>${role.company} · ${role.city}</p><div class="record">Required skills<br><b>${role.skills}, ${role.gap}</b></div>
    <p>Save this match to use its requirements in your letter.</p>`,"Save to workspace",()=>{
    selectExample(exampleJob());
    step(4,"Vacancy saved",`<p>${role.title} at ${role.company} is ready for a tailored letter.</p>`,"Draft a letter",()=>switchPath(2));
  });
}
function exampleJob(){
  let job = jobs.find(j=>j.company===role.company && j.role===role.title);
  if (!job) {
    const [city,mode] = role.city.split(" · ");
    job = {role:role.title,company:role.company,city,mode,skills:role.skills,status:"Saved",draft:"",reply:""};
    jobs.unshift(job);
  }
  return job;
}
function selectExample(job) {
  search.value = "";
  $(".filters button").click();
  current = job;
  view = "Overview";
  render();
}
function chooseTone() {
  step(0,"Choose a writing style",`<p>${role.company} · ${role.title}</p>
    <div class="record"><small>Evidence from the sample CV</small><p>${role.project}</p></div>
    <div class="tones"><label class="choice"><input type="radio" name="tone" value="0" checked>Concise</label>
    <label class="choice"><input type="radio" name="tone" value="1">Conversational</label></div>`,
    "Generate letter",()=>{
      tone=Number($("#sample :checked").value);
      loading(["Extracting requirements…","Selecting a project…","Drafting your letter…"],generate);
    });
}
function generate(){
  letter = tone ? `Hi ${role.company} team,\n\nWhat caught my eye about your ${role.title} role was the focus on ${role.skills}. ${role.project} I’d love to hear what your team is building next.\n\nThanks,\nAlex` :
    `Dear ${role.company} team,\n\nI’m applying for the ${role.title} role. ${role.project} I’d welcome the opportunity to discuss how I can contribute.\n\nBest,\nAlex`;
  if (reduced.matches) return editLetter();
  sample.innerHTML = '<small>Generating preview</small><div class="record copy"></div><button class="edit">Show full letter</button>';
  reveal(sample);
  const preview = $(".copy");
  let offset = 0;
  $(".edit").onclick = () => { clearTimeout(pending); editLetter(); };
  function type(){
    offset += 9;
    preview.textContent = letter.slice(0,offset);
    pending = setTimeout(offset >= letter.length ? editLetter : type, 32);
  }
  type();
}
function editLetter(){
  step(1,"Your first draft",'<p>Simulated generation · Edit the text before reviewing.</p><textarea aria-label="Generated letter" rows="7"></textarea>',"Review draft",review);
  const input = $("#sample textarea");
  input.value = letter;
  input.oninput = () => {letter=input.value; $(".next").disabled=!letter.trim();};
}
function review(){
  step(2,"Review the letter",`<p>Check that your edits reflect the demo CV before saving.</p><div class="record copy"></div><button class="edit">Edit again</button>`,"Keep this version",()=>{
    step(3,"Save to the workspace?",`<p>${role.company} · ${role.title}</p><p>This replaces the demo draft for this role. No email will be sent.</p>`,"Save draft",()=>{
      const job = exampleJob();
      job.draft=letter;
      selectExample(job);
      view="Letter"; renderPanel();
      step(4,"Draft saved","<p>Open Workspace to see your edits, or check a sample inbox.</p>","Check replies",()=>switchPath(3));
    });
  });
  $(".copy").textContent=letter;
  $(".edit").onclick=editLetter;
}
function inbox(){
  step(0,"Catch up on replies",'<p>See how CareerOS groups fictional email threads. No Gmail account required.</p><div class="record"><small>Sample inbox</small><h4>Alex · 3 new messages</h4>Last checked yesterday</div>',"Sync sample inbox",()=>
    loading(["Checking 3 threads…","Matching applications…","Separating automatic replies…"],sorted));
}
function sorted(){
  step(1,"One reply needs you",'<div class="record"><small>Interview · Northwind</small><h4>Can we book a technical interview?</h4></div><p>Orbit Labs · Receipt · Automatic</p><p>Meridian · Out of office · Automatic</p>',"Open invitation",invitation);
}
function invitation(){
  step(2,"Technical interview",'<p>From Northwind · Recruiting</p><div class="record">We’d like to meet for a 45-minute technical interview. Which Thursday slot works for you?</div><div class="tones"><label class="choice"><input type="radio" name="slot" checked value="10:00">10:00 ET</label><label class="choice"><input type="radio" name="slot" value="14:00">14:00 ET</label></div>',"Prepare reply",()=>{
    slot=$("#sample :checked").value;
    loading(["Reading invitation…","Preparing confirmation…"],confirmTime);
  });
}
function confirmTime(){
  step(3,"Review confirmation",`<p>To Northwind · Recruiting</p><div class="record">Hi, thanks for the invitation! Thursday at ${slot} ET works for me. Looking forward to meeting the team.<br><br>Alex</div>`,"Simulate confirmation",()=>{
    const job=jobs.find(j=>j.company==="Northwind");
    job.reply=`Technical interview confirmed for Thursday at ${slot} ET · 45 minutes.`;
    selectExample(job); view="Reply"; renderPanel();
    step(4,"Interview confirmed",`<p>Thursday · ${slot} ET · 45 minutes</p><p>The sample reply is in Workspace. No email or calendar invitation was sent.</p>`,"View in workspace",()=>switchPath(0));
  });
}
paths.forEach((button,index)=>button.onclick=()=>switchPath(index));
$("#paths").hidden=false;
if (location.hash === "#match") switchPath(1);
