import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import Inbox from "./Inbox";
import FilterReview from "./FilterReview";
import Settings from "./Settings";
import ReviewSettings from "./ReviewSettings";
import ResumeEditor from "./ResumeEditor";
import ParsePlus from "./ParsePlus";
import Application from "./Application";
import { Icon, Button } from "./ui";
import { post, useStudio } from "./studio";

const pages = [
  ["inbox", "briefcase", "Вакансии"],
  ["parseplus", "plus", "Parse plus"],
  ["settings", "settings", "Настройки"],
  ["activity", "activity", "Активность"],
];
const defaults = { query: "", status: "", days: "", scope: "matches" };
function App() {
  const [owner, setOwner] = useState(() => {
    const saved = Number(localStorage.getItem("reviewOwner"));
    return Number.isSafeInteger(saved) && saved > 0 ? saved : 1;
  });
  const [archive, setArchive] = useState(window.location.hash === "#review");
  const [cvJob, setCvJob] = useState(null);
  const [page, setPage] = useState(window.location.hash === "#review" ? "settings" : "inbox");
  // A local draft belongs to this owner. Switching owners must never copy it to another profile.
  const [workspaces, setWorkspaces] = useState({});
  const { selected = null, edit = null, filters = defaults, offset = 0, cursors = {} } = workspaces[owner] || {};
  function updateWorkspace(changes) {
    setWorkspaces(previous => ({ ...previous, [owner]: { ...previous[owner], ...changes } }));
  }
  const setOffset = (value, token, current) => updateWorkspace({
    offset: value, cursors: token ? { ...cursors, [offset]: current, [value]: token } : cursors,
  });
  const setFilters = value => updateWorkspace({ filters: value, offset: 0, cursors: {} });
  const setEdit = value => updateWorkspace({ edit: value });
  const { state, error, staleCursor, missingProfile, lastLoaded, notice, act, busy, retry } = useStudio({
    owner, page, selected, filters, offset, cursor: cursors[offset],
  });
  useEffect(() => {
    if (staleCursor) updateWorkspace({ offset: 0, cursors: {} });
  }, [staleCursor, owner]);
  useEffect(() => {
    if (missingProfile && owner !== 1) {
      localStorage.removeItem("reviewOwner");
      setCvJob(null);
      setArchive(false);
      setOwner(1);
    }
  }, [missingProfile, owner]);
  function choose(id) {
    if (selected === id) return true;
    if (edit && !window.confirm("Не сохранять изменения письма?")) return false;
    updateWorkspace({ selected: id, edit: null });
    return true;
  }
  function open(id) {
    if (choose(id)) {
      setFilters({ ...defaults, scope: "all" });
      setPage("inbox");
    }
  }
  const collect = (drafts) =>
    act(async () => {
      await post("run", { drafts, owner });
      setFilters(defaults);
      setPage("inbox");
    });
  async function profileAction(path, payload) {
    return act(async () => {
      const id = path === "state" ? payload.owner : (await post("review/profile", { owner, ...payload })).owner;
      localStorage.setItem("reviewOwner", String(id));
      setCvJob(null);
      setOwner(id);
    });
  }
  const events = state
    ? [
        ...(state.run.events || []),
        ...state.application_events.map(
          (e) =>
            new Date(e.created * 1000).toLocaleTimeString() +
            " [" +
            e.state +
            "] " +
            e.message,
        ),
      ]
    : [];
  return (
    <>
      <aside>
        <div className="brand">
          <span className="mark">
            <Icon name="briefcase" />
          </span>
          Job Studio
        </div>
        <nav>
          {pages.map(([id, icon, label]) => (
            <Button
              key={id}
              data-page={id}
              className={"nav " + (page === id ? "active" : "")}
              aria-current={page === id ? "page" : undefined}
              icon={icon}
              onClick={() => setPage(id)}
            >
              {label}
            </Button>
          ))}
        </nav>
      </aside>
      <main>
        <header>
          <h1>{pages.find(([id]) => id === page)[2]}</h1>
          <div className="actions">
            <Button
              icon="stop"
              disabled={busy || !state?.run.running}
              onClick={() => act(() => post("stop"))}
            >
              Остановить
            </Button>
            <Button
              className="primary"
              icon="search"
              disabled={busy || !state || state.run.running}
              onClick={() => collect(false)}
            >
              Найти вакансии
            </Button>
          </div>
        </header>
        <div className="progress">
          <Icon name="activity" />
          <span role="status">
            {error
              ? "Данные не обновлены: " + error
              : state?.application.running
                ? state.application.message
                : state?.run.message || "Загрузка…"}
          </span>
          {lastLoaded > 0 && <small className="muted">Последняя загрузка {new Date(lastLoaded).toLocaleTimeString("ru-RU")}</small>}
          {error && <Button onClick={retry}>Повторить загрузку</Button>}
        </div>
        {state && (
          <>
            <Application app={state.application} owner={owner} open={open} {...{ act, busy }} />
            {page === "inbox" && <div className="panel search-profile">
              <ReviewSettings key={owner} data={state.search} busy={busy} action={profileAction} />
              <Button icon="file" onClick={() => setCvJob("")}>Моё CV</Button>
            </div>}
            {cvJob !== null && <ResumeEditor owner={owner} jobId={cvJob} title={state.job?.id === cvJob ? state.job.title : ""} close={() => setCvJob(null)} />}
            {page === "inbox" && <Inbox openCv={setCvJob}
                {...{
                  state,
                  selected,
                  choose,
                  edit,
                  setEdit,
                  filters,
                  setFilters, offset, setOffset,
                  act,
                  busy,
                }}
              />}
            <div hidden={page !== "parseplus"}>
              <ParsePlus {...{ state, open, act, busy }} />
            </div>
            <div hidden={page !== "settings"}>
              <Settings {...{ state, act, busy, collect }} />
              <Button icon="check" onClick={() => setArchive(!archive)}>Проверка фильтра</Button>
              {archive && page === "settings" && <FilterReview key={owner} owner={owner} />}
            </div>
            {page === "activity" && (
              <section className="section panel">
                <h2>Журнал запуска</h2>
                <pre id="events">{events.join("\n") || "Пока нет событий"}</pre>
              </section>
            )}
          </>
        )}
      </main>
      {notice && (
        <div className="toast" role="status">
          {notice}
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
