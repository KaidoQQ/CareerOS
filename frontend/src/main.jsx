import Updates, { useUpdates } from "./Updates";
import Tour, { initialTour } from "./Tour";
import DemoWorkspace from "./DemoWorkspace";
import BetaFeedback from "./BetaFeedback";
import { tr, dateLocale, currentLanguage, subscribeLanguage, setLanguage } from "./locale";
import Diagnostics, { isDesktop } from "./Desktop";
import { CopperWave } from "./CopperWave";
import Account, { Identity } from "./Account";
import { managed } from "./studio";
import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { defaults, useWorkspace } from "./useWorkspace";
import Outreach from "./Outreach";
import Inbox from "./Inbox";
import FilterReview from "./FilterReview";
import Settings from "./Settings";
import ReviewSettings from "./ReviewSettings";
import ResumeEditor from "./ResumeEditor";
import ParsePlus from "./ParsePlus";
import Application from "./Application";
import { Brand, Icon, Button } from "./ui";
import { readOnly, post, useStudio, useDisconnected } from "./studio";

import { Overview, Pipeline } from "./Overview";

import { Recovery, Authorize } from "./Recovery";
import { Schedule, Imports } from "./Automation";
import About from "./About";
import { Discovery, Guide, Setup } from "./CareerTools";

const getPages = () => [
  ["overview", tr("Обзор"), tr("Рабочее пространство")],
  ["inbox", tr("Вакансии")],
  ["pipeline", tr("Доска вакансий")],
  ["discovery", tr("Подбор вакансий"), tr("Поиск")],
  ["schedule", tr("Расписание")],
  ["imports", tr("Импорт компаний")],
  ["parseplus", "Parse plus"],
  ["outreach", "Outreach", tr("Инструменты")],
  ["assistant", tr("Ассистент")],
  ["setup", tr("Новый профиль"), tr("Система")],
  ["settings", tr("Настройки")],
  ["activity", tr("Активность")],
  ["restore", tr("Восстановить вкладку")],
  ...(isDesktop ? [["diagnostics", tr("Диагностика")]] : []),
  ["about", tr("О CareerOS")],
].filter(([id]) => !managed || !["restore", "schedule", "parseplus", "imports"].includes(id));

function Activity({ state }) {
  const events = [
    ...(state.run.events || []),
    ...state.application_events.map(
      e => new Date(e.created * 1000).toLocaleTimeString(dateLocale()) + " [" + e.state + "] " + tr(e.message),
    ),
  ];
  return (
    <section className="section panel">
      <h2>{tr("Журнал запуска")}</h2>
      <pre id="events">{events.join("\n") || tr("Пока нет событий")}</pre>
    </section>
  );
}

const preferences = managed ? sessionStorage : localStorage;

const navIcons = {
  overview: "dashboard", inbox: "briefcase", pipeline: "board", discovery: "search",
  schedule: "clock", imports: "download", parseplus: "globe", outreach: "send",
  assistant: "spark", setup: "user", settings: "settings", activity: "activity",
  restore: "restore", diagnostics: "activity", about: "info",
};

function App({ user, desktop }) {
  const view = desktop?.view;
  const [tour, setTour] = useState(() => initialTour(view));
  const [demo, setDemo] = useState(false);
  const tryDemo = () => setDemo(true);
  const [languageError, setLanguageError] = useState(false);
  useEffect(() => {
    if (!isDesktop) return;
    let saving = Promise.resolve();
    return subscribeLanguage(() => {
      const language = currentLanguage();
      saving = saving.then(() => post("desktop/language", { language }))
        .then(() => setLanguageError(false), () => setLanguageError(true));
    });
  }, []);
  const [saveError, setSaveError] = useState(false);
  const offline = useDisconnected();
  const [transfer,setTransfer] = useState(null);
  const [owner, setOwner] = useState(() => {
    const saved = view?.owner || Number(preferences.getItem("reviewOwner"));
    return Number.isSafeInteger(saved) && saved > 0 ? saved : 1;
  });
  const [archive, setArchive] = useState(window.location.hash === "#review");
  const [cvJob, setCvJob] = useState(null);
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    const sync = () => setHash(location.hash);
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  const [route, sub] = hash.slice(1).split("/");
  const pages = getPages();
  const page = pages.some(([id]) => id === route) ? route : route === "review" ? "settings" : "inbox";
  const updates = useUpdates(isDesktop && !offline, page === "about");
  const content = React.useRef(null);
  const navigation = React.useRef(null);
  React.useLayoutEffect(() => {
    const nav = navigation.current;
    const active = nav?.querySelector('[aria-current="page"]');
    if (!active) return;
    const place = () => {
      nav.style.setProperty("--x", active.offsetLeft + "px");
      nav.style.setProperty("--y", active.offsetTop + "px");
      nav.style.setProperty("--w", active.offsetWidth + "px");
      nav.style.setProperty("--h", active.offsetHeight + "px");
    };
    place();
    const observer = new ResizeObserver(place);
    observer.observe(nav);
    observer.observe(active);
    if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      content.current.animate([{ opacity: .65, translate: "0 5px" }, { opacity: 1, translate: "0 0" }],
        { duration: 230, easing: "ease-out" });
    }
    return () => observer.disconnect();
  }, [page]);
  function setPage(target) { location.hash = target; }
  const { selected, choose, edit, setEdit, filters, setFilters, offset, setOffset, cursor, resetPage, restore } =
    useWorkspace(owner, view && { ...view, edit: view.edit ? { ...view.edit, recovered: true } : null });
  function receive(value) {
    restore(value.owner,value);
    discovery.restore(value.owner,{filters:value.discovery});
    preferences.setItem("reviewOwner", String(value.owner));
    setOwner(value.owner);
    setTransfer(value);
    setCvJob(value.cv?.id ?? null);
    setPage(value.tab);
  }
  const recovered = transfer?.owner===owner ? transfer : null;
  const board = useWorkspace(owner);
  const discovery = useWorkspace(owner, view && { filters: view.discovery });
  useEffect(() => {
    if (!view || offline) return;
    const timer = setTimeout(() => {
      sequence = Math.max(Date.now(), sequence + 1);
      post("desktop/view", { owner, tour, selected, edit, filters, discovery: discovery.filters,
        tab: hash.slice(1), seq: sequence }).then(() => setSaveError(false), () => setSaveError(true));
    }, 180);
    return () => clearTimeout(timer);
  }, [view, offline, owner, tour, selected, edit, filters, discovery.filters, hash]);
  const activeWorkspace = page === "discovery" ? discovery : page === "pipeline" ? board : null;
  const summary = page === "overview" || page === "pipeline";
  function quickSearch() {
    setPage("inbox");
    setFocusSearch(true);
  }
  useEffect(() => {
    const active = document.querySelector("aside [aria-current=page]");
    const menu = active?.parentElement;
    if (menu && menu.scrollWidth > menu.clientWidth) {
      menu.scrollLeft = active.offsetLeft - (menu.clientWidth - active.offsetWidth) / 2;
    }
  }, [page]);
  const [focusSearch, setFocusSearch] = useState(false);
  useEffect(() => {
    function shortcut(event) {
      if (document.querySelector(".demo-workspace[open]")) {
        if ((event.altKey && ["ArrowLeft","ArrowRight"].includes(event.key)) ||
            ((event.ctrlKey || event.metaKey) && event.code === "KeyK")) event.preventDefault();
        return;
      }
      if (isDesktop && event.altKey && ["ArrowLeft", "ArrowRight"].includes(event.key)) {
        event.preventDefault();
        history.go(event.key === "ArrowLeft" ? -1 : 1);
        return;
      }
      if ((event.ctrlKey || event.metaKey) && event.code === "KeyK") {
        event.preventDefault();
        quickSearch();
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);
  const { state, error, expired, staleCursor, missingProfile, lastLoaded, notice, act, busy, retry } = useStudio({
    owner, page, selected,
    filters: page === "pipeline" ? { ...defaults, scope: "all" } :
      page === "discovery" ? discovery.filters : summary ? defaults : filters,
    offset: activeWorkspace ? activeWorkspace.offset : summary ? 0 : offset,
    cursor: activeWorkspace ? activeWorkspace.cursor : summary ? undefined : cursor,
  });
  useEffect(() => {
    if (!staleCursor) return;
    if (activeWorkspace) activeWorkspace.resetPage();
    else resetPage();
  }, [staleCursor, owner, page]);
  useEffect(() => {
    if (missingProfile && owner !== 1) {
      preferences.removeItem("reviewOwner");
      setCvJob(null);
      setArchive(false);
      setOwner(1);
    }
  }, [missingProfile, owner]);
  useEffect(() => {
    if (focusSearch && page === "inbox" && state) {
      document.querySelector("#inbox .toolbar input")?.focus();
      setFocusSearch(false);
    }
  }, [focusSearch, page, state]);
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
      preferences.setItem("reviewOwner", String(id));
      setCvJob(null);
      setOwner(id);
    });
  }
  return (
    <>
      {isDesktop && demo && <DemoWorkspace exit={()=>setDemo(false)}/>}
      <div className={"shell view-" + page}>
      <aside>
        <Brand />
        {updates.data?.offer && (!updates.data.hidden || updates.data.queued) && page !== "about" &&
          <Button className="update-badge" icon="download" onClick={() => setPage("about")}>
            {updates.data.queued ? (currentLanguage()==="en" ? "Install on quit" : "При выходе") :
              (currentLanguage()==="en" ? "Update" : "Обновление")} · {updates.data.offer.version}
          </Button>}
        <Button className="quick" icon="search" onClick={quickSearch}>{tr("Быстрый поиск")}<span className="shortcut">· Ctrl K</span></Button>
        <nav ref={navigation} aria-label={tr("Основная навигация")}>
          {pages.map(([id, label, group]) => (
            <React.Fragment key={id}>
              {group && <small>{group}</small>}
              {id === "outreach" && <Button icon="file" className="nav" onClick={() => setCvJob("")}>Resume Studio</Button>}
              <Button
                icon={navIcons[id]}
                data-page={id}
                className={"nav " + (page === id ? "active" : "")}
                aria-current={page === id ? "page" : undefined}
                onClick={() => setPage(id)}
              >
                {label}
              </Button>
            </React.Fragment>
          ))}
        </nav>
      </aside>
      <main ref={content}>
        {desktop?.hold && <p role="status">{tr("Отправки на паузе после импорта. Проверьте CV и историю, затем запустите runtime.exe --review.")}</p>}
        {(saveError || languageError || desktop?.error) && <p role="alert">{tr("Не удалось сохранить или загрузить состояние окна.")}</p>}
        <header>
          {page === "overview" && <CopperWave />}
          <h1>{pages.find(([id]) => id === page)[1]}</h1>
          {page === "overview" && <p className="subtitle">{tr("Ваши вакансии, отклики и рекомендации.")}</p>}
          {user && <Identity user={user} />}
          <div className="actions">
            <Button
              id="stop"
              icon="stop"
              disabled={busy || !state?.run.running}
              onClick={() => act(() => post("stop"))}
            >
              {tr("Остановить")}
            </Button>
            <Button
              className="primary"
              disabled={user?.role === "viewer" || busy || !state || state.run.running}
              onClick={() => collect(false)}
            >
              {tr("Найти вакансии")}
            </Button>
          </div>
        </header>
        {isDesktop && state && page === "overview" && tour !== 0 && (
          <div className="overview-guides">
            <Button icon="spark" onClick={tryDemo}>
              {currentLanguage()==="en" ? "Try CareerOS" : "Попробовать CareerOS"}
            </Button>
            {tour < 0 && <Button icon="restore" onClick={()=>{
              setTour(0);
              content.current?.scrollTo(0,0);
            }}>{currentLanguage()==="en" ? "Replay tour" : "Повторить обучение"}</Button>}
          </div>
        )}
        {isDesktop && state && <Tour step={tour} change={setTour} page={page} navigate={setPage} tryDemo={tryDemo}/>}
        {managed && page === "settings" && <p className="muted">{tr("У каждого пространства своя база. Ключи, файлы компьютера, почта и автоматическая отправка доступны только в локальном режиме.")}</p>}
        {managed && offline && <div role="alert" className="panel">{tr("Связь прервана. Сохраните изменения отдельно и откройте страницу входа заново.")}</div>}
        {!managed && offline && <Recovery owner={owner} selected={selected} edit={edit} filters={filters}
          tab={page==="outreach" && sub ? "outreach/"+sub : page} discovery={discovery.filters}/>}
        {recovered && page!=="restore" && <div className="panel recovery" role="status">
          {tr("Проверьте перенесённые данные и историю отправок. Черновики не сохранены на сервере.")}
          <Button onClick={()=>setTransfer(null)}>{tr("Проверено")}</Button>
        </div>}
        <div className="progress" hidden={!!state && !error && !state.run.running && !state.application.running && !state.application.waiting}>
          <Icon name="activity" />
          <span role="status">
            {error
              ? tr("Данные не обновлены:") + " " + error
              : state?.application.running
                ? tr(state.application.message)
                : (state?.run.message === "Ready" ? tr("Готово") : tr(state?.run.message)) || tr("Загрузка…")}
          </span>
          {lastLoaded > 0 && <small className="muted">{tr("Последняя загрузка")} {new Date(lastLoaded).toLocaleTimeString(dateLocale())}</small>}
          {error && <Button onClick={retry}>{tr("Повторить загрузку")}</Button>}
        </div>
        {state?.run.filter_request && <section className="panel section" role="alert">
          <h2>{tr("Career-Ops не смог оценить вакансии")}</h2>
          <p>{tr("Продолжить без фильтра? Это может увеличить расход AI. Без ответа через 5 минут генерация остановится.")}</p>
          <div className="actions">{[false,true].map(approved=><Button key={String(approved)} disabled={busy}
            onClick={()=>act(()=>post("filter-decision",{token:state.run.filter_request,approved}))}>
            {approved?tr("Продолжить без фильтра"):tr("Остановить генерацию")}
          </Button>)}</div>
        </section>}
        {state && (
          <>
            {!managed && (page==="inbox" || state.application.running || state.application.waiting || state.application.recovery?.total>0) &&
              <Application app={state.application} owner={owner} open={open} {...{ act, busy }} />}
            {page === "discovery" && <Discovery key={owner} state={state} workspace={discovery} open={open} openCv={setCvJob}/>}
            {page === "assistant" && <Guide open={open} job={state.job} openCv={setCvJob}/>}
            {page === "setup" && <Setup key={owner} action={profileAction} busy={busy}/>}
            {page === "schedule" && <Schedule key={owner} owner={owner}/>}
            {page === "imports" && <Imports key={owner} owner={owner} initial={recovered?.importText}/>}
            {page === "restore" && !expired && <Authorize restore={receive} pages={[
              ...pages.map(([id])=>id).filter(id=>id!=="restore"),
              ...["companies","review","sent","gmail","calendar","stats","csv"].map(id=>"outreach/"+id)
            ]}/>}
            {isDesktop && page === "diagnostics" && <Diagnostics/>}
            {isDesktop && page === "about" && <Updates updates={updates}/>}
            {page === "about" && <About/>}
            {page === "overview" && <Overview state={state} open={open} />}
            {page === "pipeline" && <Pipeline showStatus={status => {
              setFilters({ ...defaults, scope: "all", status });
              setPage("inbox");
            }} list={state.list} open={open} offset={board.offset} setOffset={board.setOffset} />}
            {page === "outreach" && <Outreach directory={recovered?.directory} initial={recovered?.company} view={sub || "companies"} navigate={tab=>setPage("outreach/"+tab)} key={owner} owner={owner} switchProfile={id => profileAction("state", { owner: id })} open={open} />}
            {page === "inbox" && <div className="panel search-profile">
              <ReviewSettings key={owner} data={state.search} busy={busy} action={profileAction} />
              <Button icon="file" onClick={() => setCvJob("")}>{tr("Моё CV")}</Button>
            </div>}
            {cvJob !== null && <ResumeEditor initial={recovered?.cv} owner={owner} jobId={cvJob} title={state.job?.id === cvJob ? state.job.title : ""} close={() => setCvJob(null)} />}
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
            <div className="parse-guide" hidden={page !== "parseplus"}>
              <ParsePlus {...{ state, open, act, busy }} />
            </div>
            <div hidden={page !== "settings"}>
              <BetaFeedback key={owner} />
              <Settings active={page==="settings"} initial={["gmail","ai","mcp"].includes(sub)?sub:null} {...{ state, act, busy, collect, owner }} />
              <Button icon="check" onClick={() => setArchive(!archive)}>{tr("Проверка фильтра")}</Button>
              {archive && page === "settings" && <FilterReview key={owner} owner={owner} />}
            </div>
            {page === "activity" && <Activity state={state} />}
          </>
        )}
      </main>
      </div>
      {notice && (
        <div className="toast" role="status">
          {notice}
        </div>
      )}
    </>
  );
}
let sequence = 0;


function LocalizedStudio({ desktop }) {
  React.useSyncExternalStore(subscribeLanguage, currentLanguage);
  return managed ? <Account>{user => <App user={user} />}</Account> : <App desktop={desktop} />;
}

async function start() {
  let desktop;
  if (isDesktop) {
    desktop = await readOnly("desktop/view", AbortSignal.timeout(8000)).catch(() => ({ error: true }));
    if (desktop.language) setLanguage(desktop.language);
    const tab = desktop.view?.tab;
    if (!location.hash && tab && /^[a-z]+(\/[a-z-]+)?$/.test(tab) && tab !== "restore")
      history.replaceState(null, "", "#" + tab);
    sequence = desktop.view?.seq || 0;
  }
  createRoot(document.getElementById("root")).render(
    <LocalizedStudio desktop={desktop} />
  );
}
start();
