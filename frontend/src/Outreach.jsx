import React, { useEffect, useState } from "react";
import MailQueue, { Stage } from "./MailQueue";
import { post } from "./studio";
import { Button, Field } from "./ui";

const labels = { new: "Новая", saved: "В планах", contacted: "Написал", replied: "Ответили", skip: "Пропустить" };
const options = Object.entries(labels).map(([key, text]) => <option key={key} value={key}>{text}</option>);
const size = 15;

function Draft({ data, owner, internships, update }) {
  const draft = data.draft;
  const [text, setText] = useState(draft?.body || "");
  const [busy, setBusy] = useState(false);
  const [error,setError] = useState("");
  async function prepare(mode) {
    if (mode === "ai" && !window.confirm("Передать текст опыта из этого профиля, название компании и должность настроенному AI-провайдеру?")) return;
    setBusy(true); setError("");
    try {
      await post("outreach/draft",{owner, id:data.id, internships, mode, revision:draft?.revision || 0, text:mode === "edit" ? text : ""});
      update();
    } catch (e) {setError(e.message);}
    finally {setBusy(false);}
  }
  const dirty = draft && text !== draft.body;
  return <section className="draft-box">
    <h3>Черновик письма</h3>
    <p className="muted">Проверь факты и добавь подпись. Письма не отправляются.</p>
    {draft && <>
      <small>Версия {draft.revision} · {draft.mode} · {draft.evidence.title}</small>
      {draft.stale && <p role="alert">Изменились исходные данные. Подготовь новую версию.</p>}
      <textarea aria-label="Текст черновика" value={text} readOnly={draft.stale || busy} maxLength={8000} onChange={e=>setText(e.target.value)} />
    </>}
    <div className="actions">
      {dirty && <Button disabled={busy || !text.trim()} icon="save" onClick={()=>prepare("edit")}>Сохранить версию</Button>}
      <Button disabled={busy || dirty} onClick={()=>prepare("local")}>Локальный черновик</Button>
      <Button disabled={busy || dirty} onClick={()=>prepare("ai")}>Написать с AI</Button>
    </div>
    {busy && <p role="status">Готовлю черновик…</p>}
    {error && <p role="alert">{error}</p>}
  </section>;
}

function Company({ data, owner, update, open, internships, sender, refresh }) {
  const [advice, setAdvice] = useState("");
  const [site, setSite] = useState(data.website);
  const [status, setStatus] = useState(data.events[0]?.state || "new");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save(action, payload) {
    setBusy(true);
    setError("");
    try {
      const result = await post("outreach/" + action, { owner, id: data.id, internships, ...payload });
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
  return <section className="panel section company-detail">
    <h2>{data.name}</h2>
    <div className="company-score"><strong>{data.rating.score} / 100</strong>
      {data.rating.title && <Button icon="arrow" onClick={()=>open(data.rating.job_id)}>{data.rating.title}</Button>}
      <div>{data.rating.reasons.join(" · ")}</div>
      <small>{data.rating.missing.join(" · ")}</small>
      <Button disabled={busy || !data.rating.job_id} onClick={()=>{
        if (window.confirm("Передать опыт из профиля и текст вакансии AI-провайдеру для анализа?")) save("analysis", {});
      }}>Разобрать с AI</Button>
      {advice && <p>{advice}</p>}
    </div>
    <details><summary>Связанные вакансии · последние {data.jobs.length}</summary><div className="actions">{data.jobs.map(j => <Button key={j.id} onClick={() => open(j.id)} icon="arrow">{j.title}</Button>)}</div></details>
    <h3>Общие контакты</h3>
    <a target="_blank" rel="noreferrer" href={"https://www.google.com/search?q=" + encodeURIComponent(data.name + " official careers")}>Найти официальный сайт ↗</a>
    {data.candidates.length > 0 && <><p className="muted">Ссылки из вакансий. Проверь принадлежность компании.</p>
      {data.domains.map(d => <div key={d.url} className="domain-option">
        <Button onClick={() => setSite(d.url)}>{d.url}</Button>
        <small>{d.brand ? "Совпадение названия" : "Название не подтверждено"}{d.shared && " · У нескольких компаний"}</small>
        {d.evidence.map(e => <Button key={e.job_id+e.kind} onClick={()=>open(e.job_id)} icon="arrow">
          {{careers:"Карьерный сайт",mailbox:"Почта",link:"Ссылка"}[e.kind]} · {e.job_id.slice(0,8)}{e.expired && " · Истекла"}
        </Button>)}
      </div>)}</>}
    <Button disabled={busy} onClick={()=>window.confirm("Найти сайты через Brave Search по названию «"+data.name+"»? Запрос расходует квоту API.") && save("search-domains",{})}>Искать сайты через Brave</Button>
    {data.external?.length>0 && <p className="muted">Результаты Brave. Проверь источник перед выбором сайта.</p>}
    {data.external?.map(item=><div key={item.website} className="domain-option">
      <Button disabled={item.accepted===0} onClick={()=>setSite(item.website)}>{item.website}</Button>
      <div className="actions">
        <Button disabled={busy || item.accepted===1} onClick={()=>save("review-domain",{website:item.website,accepted:true})}>{item.accepted===1?"Подтверждён":"Подтвердить"}</Button>
        <Button disabled={busy || item.accepted===0} onClick={()=>save("review-domain",{website:item.website,accepted:false})}>{item.accepted===0?"Отклонён":"Чужой сайт"}</Button>
      </div>
      <a target="_blank" rel="noreferrer" href={item.source}>Источник ↗</a>
    </div>)}
    {data.domain_metrics?.searched>0 && <small>Brave по каталогу · Компаний с результатами {data.domain_metrics.found} из {data.domain_metrics.searched} · Подтверждено компаний {data.domain_metrics.verified} · Отклонено сайтов {data.domain_metrics.rejected} из {data.domain_metrics.reviewed} проверенных</small>}
    <p className="muted">Обновление заменит адреса во всех профилях.</p>
    <Field label="Сайт работодателя"><input placeholder="https://example.com" value={site} onChange={e => setSite(e.target.value)} /></Field>
    <Button disabled={busy || !site.trim()} icon="globe" onClick={() => save("scan", {website:site})}>Обновить контакты</Button>
    {data.checked && <p className="muted">{data.website} · {new Date(data.checked*1000).toLocaleDateString()} · Адресов найдено {data.contacts.length}</p>}
    {data.contacts.map(c => <p key={c.email}>{c.email} · <a href={c.source} target="_blank" rel="noreferrer">Источник ↗</a></p>)}
    <Draft key={data.draft?.revision || 0} {...{data,owner,internships,update}} />
    <Stage {...{data,owner,sender,refresh}} />
    <h3>История профиля</h3>
    <Field label="Статус"><select value={status} onChange={e=>setStatus(e.target.value)}>{options}</select></Field>
    <Field label="Заметка"><textarea rows={3} maxLength={2000} value={note} onChange={e=>setNote(e.target.value)} /></Field>
    <Button disabled={busy} icon="save" onClick={() => save("record", { state:status, note, revision:data.events[0]?.id || 0 })}>Записать в историю</Button>
    {error && <p role="alert">{error}</p>}
    {data.events.map(e => <article key={e.id}><strong>{labels[e.state]}</strong> · {new Date(e.created*1000).toLocaleString()}<p>{e.note}</p></article>)}
  </section>;
}

export default function Outreach({ owner, switchProfile, open }) {
  const [mail,setMail] = useState({address:"",items:[]});
  const [mailEpoch,setMailEpoch] = useState(0);
  const refresh = () => setMailEpoch(v=>v+1);
  const [order,setOrder] = useState("name");
  const internships = order === "intern";
  const [list, setList] = useState(null);
  const [query, setQuery] = useState("");
  const [state, setState] = useState("");
  const [offset, setOffset] = useState(0);
  const [id, setId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [epoch, setEpoch] = useState(0);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  function reset() { setOffset(0); setId(null); }
  const update = () => setEpoch(v => v+1);
  useEffect(() => {
    const ctl = new AbortController();
    const timer = setTimeout(() => {
      post("outreach/list", {owner,query,state,offset,limit:size,ranked:order!=="name",internships},ctl.signal)
        .then(data => { setList(data); if (!data.items.length && offset) setOffset(0); })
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
      setMessage("Добавлено компаний " + r.added + " · Связано вакансий " + r.linked);
      reset(); setState(""); setQuery(""); update();
    } catch(e) {setError(e.message);}
    finally {setBusy(false);}
  }
  return <div className="outreach">
    <section className="panel section">
      <div className="actions"><h2>Компании · {list?.total ?? "…"}</h2>
        <Button className="primary" icon="plus" onClick={discover} disabled={busy}>Собрать из вакансий</Button></div>
      <p className="muted">Общий каталог · Статусы и заметки выбранного профиля · Отправка только после проверки</p>
      <div className="directory-tools">
        <input aria-label="Поиск компании" placeholder="Поиск компании" value={query} onChange={e=>{reset();setQuery(e.target.value);}} />
        <select aria-label="Фильтр статуса" value={state} onChange={e=>{reset();setState(e.target.value);}}><option value="">Все статусы</option>{options}</select>
        <select aria-label="Профиль Outreach" value={owner} onChange={e=>switchProfile(Number(e.target.value))}>{list?.profiles.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select>
      </div>
      <Field label="Порядок компаний"><select value={order} onChange={e=>{reset();setDetail(null);setOrder(e.target.value);}}>
        <option value="name">По названию</option><option value="score">По соответствию профилю</option>
        <option value="intern">Приоритет стажировкам</option>
      </select></Field>
      <p role="status">{message}</p>
      {error && <p role="alert">{error}</p>}
    </section>
    <MailQueue {...{owner,mail,setMail,refresh,update}} epoch={mailEpoch} />
    <div className="directory-grid">
      <section>
        {list?.items.map(c => <Button className="company-row" aria-pressed={id===c.id} key={c.id} onClick={()=>{setId(c.id);update();}}>
          <span><strong>{c.name}</strong><small>Вакансий {c.jobs} · Контактов {c.contacts}{c.applied ? " · Уже откликались" : ""}{c.contacted ? " · Был контакт" : ""}</small></span>
          <span>{c.rating && <strong>{c.rating.score}/100 · </strong>}{labels[c.state]}</span></Button>)}
        {list?.total === 0 && <p>{query || state ? "Нет совпадений" : "Собери компании из сохранённых вакансий."}</p>}
        {list?.total > size && <div className="actions"><Button disabled={!offset} onClick={()=>setOffset(offset-size)}>Назад</Button>
          {offset+1}–{offset+list.items.length} <Button disabled={offset+size>=list.total} onClick={()=>setOffset(offset+size)}>Далее</Button></div>}
      </section>
      {id && id===detail?.id ? <Company key={id} data={detail} sender={mail.address} {...{owner,open,update,internships,refresh}} /> :
        <section className="panel section"><h2>Карточка компании</h2><p className="muted">Выбери компанию, чтобы проверить контакты и историю обращений.</p></section>}
    </div>
  </div>;
}
