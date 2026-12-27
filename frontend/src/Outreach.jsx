import { tr } from "./locale";
import { useTransferField } from "./Recovery";
import React, { useEffect, useState } from "react";
import {Analytics, ImportCSV} from "./OutreachTools";
import CompanyIdentity from "./CompanyIdentity";
import { managed } from "./studio";
import Calendar from "./Calendar";
import MailQueue, { Stage } from "./MailQueue";
import { post } from "./studio";
import { Button, Field } from "./ui";

const labels = { get new() { return tr("Без статуса"); }, get saved() { return tr("В планах"); }, get contacted() { return tr("Написал"); }, get replied() { return tr("Ответили"); }, get interview() { return tr("Собеседование"); }, get offer() { return tr("Оффер"); }, get rejected() { return tr("Отказ"); }, get skip() { return tr("Пропустить"); } };
const options = () => Object.entries(labels).map(([key, text]) => <option key={key} value={key}>{text}</option>);
const size = 15;

function Draft({ data, owner, internships, update, initial }) {
  const draft = data.draft;
  const [text, setText] = useState(initial?.revision===draft?.revision && initial ? initial.text : draft?.body || "");
  useTransferField("company",owner,draft && text!==draft.body ? {id:data.id,revision:draft.revision,text,internships} : null);
  const [busy, setBusy] = useState(false);
  const [error,setError] = useState("");
  async function prepare(mode) {
    if (mode === "ai" && !window.confirm(tr("Передать текст опыта из этого профиля, название компании и должность настроенному AI-провайдеру?"))) return;
    setBusy(true); setError("");
    try {
      await post("outreach/draft",{owner, id:data.id, internships, mode, revision:draft?.revision || 0, text:mode === "edit" ? text : ""});
      update();
    } catch (e) {setError(e.message);}
    finally {setBusy(false);}
  }
  const dirty = draft && text !== draft.body;
  return <section className="draft-box">
    <h3>{tr("Черновик письма")}</h3>
    <p className="muted">{tr("Проверь факты и добавь подпись. Письма не отправляются.")}</p>
    {draft && <>
      <small>{tr("Версия")} {draft.revision} · {draft.mode} · {draft.evidence.title}</small>
      {draft.stale && <p role="alert">{tr("Изменились исходные данные. Подготовь новую версию.")}</p>}
      <textarea aria-label={tr("Текст черновика")} value={text} readOnly={draft.stale || busy} maxLength={8000} onChange={e=>setText(e.target.value)} />
    </>}
    <div className="actions">
      {dirty && <Button disabled={busy || !text.trim()} icon="save" onClick={()=>prepare("edit")}>{tr("Сохранить версию")}</Button>}
      <Button disabled={busy || dirty} onClick={()=>prepare("local")}>{tr("Локальный черновик")}</Button>
      <Button disabled={busy || dirty} onClick={()=>prepare("ai")}>{tr("Написать с AI")}</Button>
    </div>
    {busy && <p role="status">{tr("Готовлю черновик…")}</p>}
    {error && <p role="alert">{error}</p>}
  </section>;
}

function Company({ initial, data, owner, update, open, internships, sender, refresh }) {
  const [results,setResults] = useState(null);
  const [advice, setAdvice] = useState("");
  const [site, setSite] = useState(data.website);
  const [status, setStatus] = useState(data.events[0]?.state || "new");
  useEffect(()=>setStatus(data.events[0]?.state || "new"),[data.events[0]?.id]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save(action, payload) {
    setBusy(true);
    setError("");
    try {
      if (action === "search-domains") setResults(null);
      const result = await post("outreach/" + action, { owner, id: data.id, internships, ...payload });
      if (action === "search-domains") {setResults(result.external); return;}
      if (action === "analysis") {setAdvice(result.advice); return;}
      if (action === "record") setNote("");
      update();
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  useEffect(() => {
    if (window.matchMedia("(max-width:950px)").matches)
      document.querySelector(".company-detail")?.scrollIntoView({block:"start"});
  }, [data.id]);
  const [panel,setPanel] = useState(initial ? "draft" : "overview");
  return <section className="panel section company-detail">
    <h2>{data.name}</h2>
    <div className="studio-tabs">
      {Object.entries({overview:tr("Обзор"),contacts:tr("Контакты"),draft:tr("Письмо"),history:tr("История")}).map(([key,title])=>
        <Button key={key} aria-pressed={panel===key} onClick={()=>setPanel(key)}>{title}</Button>)}
    </div>
    {error && <p role="alert">{error}</p>}
    <div className="company-pane" hidden={panel!=="overview"}>
    <div className="company-score"><strong>{data.rating.score} / 100</strong>
      {data.rating.title && <Button icon="arrow" onClick={()=>open(data.rating.job_id)}>{data.rating.title}</Button>}
      <div>{data.rating.reasons.map(tr).join(" · ")}</div>
      <small>{data.rating.missing.join(" · ")}</small>
      <Button disabled={busy || !data.rating.job_id} onClick={()=>{
        if (window.confirm(tr("Передать опыт из профиля и текст вакансии AI-провайдеру для анализа?"))) save("analysis", {});
      }}>{tr("Разобрать с AI")}</Button>
      {advice && <p>{advice}</p>}
    </div>
    <details><summary>{tr("Связанные вакансии · последние")} {data.jobs.length}</summary><div className="actions">{data.jobs.map(j => <Button key={j.id} onClick={() => open(j.id)} icon="arrow">{j.title}</Button>)}</div></details>
    <CompanyIdentity {...{owner,data,update}} />
    </div>
    <div className="company-pane" hidden={panel!=="contacts"}>
    {data.imported?.map(url=><Button key={url} onClick={()=>setSite(url)}>{tr("Из CSV ·")} {url}</Button>)}
    <a target="_blank" rel="noreferrer" href={"https://www.google.com/search?q=" + encodeURIComponent(data.name + " official careers")}>{tr("Найти официальный сайт ↗")}</a>
    {data.candidates.length > 0 && <><p className="muted">{tr("Ссылки из вакансий. Проверь принадлежность компании.")}</p>
      {data.domains.map(d => <div key={d.url} className="domain-option">
        <Button onClick={() => setSite(d.url)}>{d.url}</Button>
        <small>{d.brand ? tr("Совпадение названия") : tr("Название не подтверждено")}{d.shared && " " + tr("· У нескольких компаний")}</small>
        {d.evidence.map(e => <Button key={e.job_id+e.kind} onClick={()=>open(e.job_id)} icon="arrow">
          {{careers:tr("Карьерный сайт"),mailbox:tr("Почта"),link:tr("Ссылка")}[e.kind]} · {e.job_id.slice(0,8)}{e.expired && " " + tr("· Истекла")}
        </Button>)}
      </div>)}</>}
    <Button disabled={busy} onClick={()=>save("search-domains",{provider:"bing"})}>{tr("Искать по названию через Bing · без ключа")}</Button>
    <Button disabled={busy} onClick={()=>window.confirm(tr("Найти сайты через Brave Search по названию «")+data.name+tr("»? Запрос расходует квоту API.")) && save("search-domains",{})}>{tr("Искать сайты через Brave")}</Button>
    {results !== null && <div>
      <p className="muted">{tr("Найдено")} {results.length}{tr(". Ссылки видны только в этой карточке. Проверь сайт самостоятельно перед вводом адреса.")}</p>
      {results.map(item=><p key={item.website}><a target="_blank" rel="noreferrer" href={item.source}>{item.website} ↗</a> · {item.match ? tr("Есть совпадение с названием или источниками") : tr("Проверь принадлежность сайта")}</p>)}
      <Button onClick={()=>setResults(null)}>{tr("Закрыть результаты")}</Button>
    </div>}
    <p className="muted">{tr("Обновление заменит адреса во всех профилях.")}</p>
    <Field label={tr("Сайт работодателя")}><input placeholder="https://example.com" value={site} onChange={e => setSite(e.target.value)} /></Field>
    <p className="muted">{tr("Можно вставить прямую HTTPS-ссылку на вакансию на сайте компании. Проверим её первой.")}</p>
    <Button disabled={busy || !site.trim()} icon="globe" onClick={() => save("scan", {website:site})}>{tr("Обновить контакты")}</Button>
    {data.checked && <p className="muted">{data.website} · {new Date(data.checked*1000).toLocaleDateString()} {tr("· Адресов найдено")} {data.contacts.length}</p>}
    {data.contacts.map(c => <p key={c.email}>{c.email} · <a href={c.source} target="_blank" rel="noreferrer">{tr("Источник ↗")}</a></p>)}
    </div>
    <div className="company-pane" hidden={panel!=="draft"}>
    {initial && initial.revision!==data.draft?.revision && <p role="alert">{tr("Версия письма изменилась. Проверьте прежнюю вкладку.")}</p>}
    <Draft initial={initial} key={data.draft?.revision || 0} {...{data,owner,internships,update}} />
    <Stage {...{data,owner,sender,refresh}} />
    </div>
    <div className="company-pane" hidden={panel!=="history"}>
    <Field label={tr("Статус")}><select value={status} onChange={e=>setStatus(e.target.value)}>{options()}</select></Field>
    <Field label={tr("Заметка")}><textarea rows={3} maxLength={2000} value={note} onChange={e=>setNote(e.target.value)} /></Field>
    <Button disabled={busy} icon="save" onClick={() => save("record", { state:status, note, revision:data.events[0]?.id || 0 })}>{tr("Записать в историю")}</Button>
    {data.events.map(e => <article key={e.id}><strong>{labels[e.state]}</strong> · {new Date(e.created*1000).toLocaleString()}<p>{e.note}</p></article>)}
    </div>
  </section>;
}

export default function Outreach({ directory, initial, owner, switchProfile, open, view, navigate }) {
  const [mail,setMail] = useState({address:"",items:[],loading:true});
  const tab = (managed ? ["stats","csv"] : ["review","sent","gmail","calendar","stats","csv"]).includes(view) ? view : "companies";
  const [historyView,setHistoryView] = useState({version:0,search:directory?.search,start:directory?.start,end:directory?.end,state:directory?.filter});
  function openLetters(start,end,state) {
    setHistoryView(old=>({version:old.version+1,start,end,state}));
    navigate("sent");
  }
  const [mailEpoch,setMailEpoch] = useState(0);
  const refresh = () => setMailEpoch(v=>v+1);
  const [order,setOrder] = useState(initial?.internships ? "intern" : directory?.order || "name");
  const internships = order === "intern";
  const [list, setList] = useState(null);
  const [query, setQuery] = useState(directory?.query || "");
  const [state, setState] = useState(Object.hasOwn(labels,directory?.state)?directory.state:"");
  useTransferField("directory",owner,{query,state,order});
  const [offset, setOffset] = useState(0);
  const [id, setId] = useState(initial?.id || null);
  const [detail, setDetail] = useState(null);
  const [epoch, setEpoch] = useState(0);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  function reset() { setOffset(0); setId(null); }
  const update = () => setEpoch(v => v+1);
  useEffect(() => {
    window.addEventListener("online", update);
    return () => window.removeEventListener("online", update);
  }, []);
  useEffect(() => {
    const ctl = new AbortController();
    const timer = setTimeout(() => {
      post("outreach/list", {owner,query,state,offset,limit:size,ranked:order!=="name",internships},ctl.signal)
        .then(data => { setError(""); setList(data); if (!data.items.length && offset) setOffset(0); })
        .catch(e => { if (!ctl.signal.aborted) setError(e.message); });
    },150);
    return () => {clearTimeout(timer); ctl.abort();};
  }, [owner,query,state,offset,epoch,order]);
  useEffect(() => {
    if (!id) return;
    const ctl = new AbortController();
    post("outreach/detail",{owner,id,internships},ctl.signal).then(setDetail)
      .catch(e=>{ if (!ctl.signal.aborted) setError(e.message); });
    return () => ctl.abort();
  },[owner,id,epoch,internships]);
  async function discover() {
    setBusy(true); setError("");
    try {
      const r = await post("outreach/discover",{owner});
      setMessage(tr("Добавлено компаний") + " " + r.added + " " + tr("· Связано вакансий") + " " + r.linked);
      reset(); setState(""); setQuery(""); update();
    } catch(e) {setError(e.message);}
    finally {setBusy(false);}
  }
  return <div className="outreach">
    <div className="outreach-bar">
      <div className="studio-tabs">
        {Object.entries({companies:tr("Компании"),review:tr("На проверке"),sent:tr("Отправленные"),stats:tr("Аналитика"),csv:tr("Импорт CSV"),gmail:"Gmail",calendar:tr("Календарь")}).filter(([id])=>!managed || ["companies","stats","csv"].includes(id)).map(([key,title])=>
          <Button key={key} onClick={()=>navigate(key)} aria-pressed={tab===key}>{title}
            {key==="review" && mail.items.some(r=>r.state==="review") && <b>{mail.items.filter(r=>r.state==="review").length}</b>}
          </Button>)}
      </div>
        <select aria-label={tr("Профиль Outreach")} value={owner} onChange={e=>switchProfile(Number(e.target.value))}>{list?.profiles.map(p=><option key={p.id} value={p.id}>{p.id === 1 && p.name === "Основной" ? tr("Основной") : p.name}</option>)}</select>
    </div>
    <section hidden={tab!=="companies"} className="panel section">
      <div className="actions"><h2>{tr("Компании ·")} {list?.total ?? "…"}</h2>
        <Button className="primary" icon="plus" onClick={discover} disabled={busy}>{tr("Собрать из вакансий")}</Button></div>

      <div className="directory-tools">
        <input aria-label={tr("Поиск компании")} placeholder={tr("Поиск компании")} value={query} onChange={e=>{reset();setQuery(e.target.value);}} />
        <select aria-label={tr("Фильтр статуса")} value={state} onChange={e=>{reset();setState(e.target.value);}}><option value="">{tr("Все статусы")}</option>{options()}</select>

      <select aria-label={tr("Порядок компаний")} value={order} onChange={e=>{reset();setDetail(null);setOrder(e.target.value);}}>
        <option value="name">{tr("По названию")}</option><option value="score">{tr("По соответствию профилю")}</option>
        <option value="intern">{tr("Приоритет стажировкам")}</option>
      </select></div>
      {message && <p role="status">{message}</p>}
      {error && <p role="alert">{error} <Button onClick={update}>{tr("Повторить загрузку")}</Button></p>}
    </section>
    {!managed && tab==="calendar" && <Calendar key={owner} owner={owner}/>}
    {tab==="stats" && <Analytics owner={owner} openLetters={openLetters}/>}
    {tab==="csv" && <ImportCSV owner={owner} update={update}/>}
    {!managed && <MailQueue key={historyView.version} {...{tab,navigate,owner,mail,setMail,refresh,update,historyView}} epoch={mailEpoch} />}
    <div hidden={tab!=="companies"} className="directory-grid">
      <section>
        {list?.items.map(c => <Button className="company-row" aria-pressed={id===c.id} key={c.id} onClick={()=>{setId(c.id);update();}}>
          <span><strong>{c.name}</strong><small>{tr("Вакансий")} {c.jobs} {tr("· Контактов")} {c.contacts}{c.applied ? " " + tr("· Уже откликались") : ""}{c.contacted ? " " + tr("· Был контакт") : ""}</small></span>
          <span>{c.rating && <strong>{c.rating.score}/100 · </strong>}{labels[c.state]}</span></Button>)}
        {list?.total === 0 && <p>{query || state ? tr("Нет совпадений") : tr("Собери компании из сохранённых вакансий.")}</p>}
        {list?.total > size && <div className="actions"><Button disabled={!offset} onClick={()=>setOffset(offset-size)}>{tr("Назад")}</Button>
          {offset+1}–{offset+list.items.length} <Button disabled={offset+size>=list.total} onClick={()=>setOffset(offset+size)}>{tr("Далее")}</Button></div>}
      </section>
      {id && id===detail?.id ? <Company initial={initial?.id===id ? initial : null} key={id} data={detail} sender={mail.address} {...{owner,open,update,internships,refresh}} /> :
        <section className="panel section"><h2>{tr("Карточка компании")}</h2><p className="muted">{tr("Выбери компанию, чтобы проверить контакты и историю обращений.")}</p></section>}
    </div>
  </div>;
}
