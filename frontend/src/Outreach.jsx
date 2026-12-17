import React, { useEffect, useState } from "react";
import { post } from "./studio";
import { Button, Field } from "./ui";

const labels = { new: "Новая", saved: "В планах", contacted: "Написал", replied: "Ответили", skip: "Пропустить" };
const options = Object.entries(labels).map(([key, text]) => <option key={key} value={key}>{text}</option>);
const size = 15;

function Company({ data, owner, update, open }) {
  const [site, setSite] = useState(data.website);
  const [status, setStatus] = useState(data.events[0]?.state || "new");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save(action, payload) {
    setBusy(true);
    setError("");
    try {
      await post("outreach/" + action, { owner, id: data.id, ...payload });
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
    <details><summary>Связанные вакансии · последние {data.jobs.length}</summary><div className="actions">{data.jobs.map(j => <Button key={j.id} onClick={() => open(j.id)} icon="arrow">{j.title}</Button>)}</div></details>
    <h3>Общие контакты</h3>
    <a target="_blank" rel="noreferrer" href={"https://www.google.com/search?q=" + encodeURIComponent(data.name + " official careers")}>Найти официальный сайт ↗</a>
    {data.candidates.length > 0 && <><p className="muted">Ссылки из вакансий. Проверь принадлежность компании.</p>
      {data.candidates.map(c => <Button key={c} onClick={() => setSite(c)}>{c}</Button>)}</>}
    <p className="muted">Обновление заменит адреса во всех профилях.</p>
    <Field label="Сайт работодателя"><input placeholder="https://example.com" value={site} onChange={e => setSite(e.target.value)} /></Field>
    <Button disabled={busy || !site.trim()} icon="globe" onClick={() => save("scan", {website:site})}>Обновить контакты</Button>
    {data.checked && <p className="muted">{data.website} · {new Date(data.checked*1000).toLocaleDateString()} · Адресов найдено {data.contacts.length}</p>}
    {data.contacts.map(c => <p key={c.email}>{c.email} · <a href={c.source} target="_blank" rel="noreferrer">Источник ↗</a></p>)}
    <h3>История профиля</h3>
    <Field label="Статус"><select value={status} onChange={e=>setStatus(e.target.value)}>{options}</select></Field>
    <Field label="Заметка"><textarea rows={3} maxLength={2000} value={note} onChange={e=>setNote(e.target.value)} /></Field>
    <Button disabled={busy} icon="save" onClick={() => save("record", { state:status, note, revision:data.events[0]?.id || 0 })}>Записать в историю</Button>
    {error && <p role="alert">{error}</p>}
    {data.events.map(e => <article key={e.id}><strong>{labels[e.state]}</strong> · {new Date(e.created*1000).toLocaleString()}<p>{e.note}</p></article>)}
  </section>;
}

export default function Outreach({ owner, switchProfile, open }) {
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
      post("outreach/list", {owner,query,state,offset,limit:size},ctl.signal)
        .then(data => { setList(data); if (!data.items.length && offset) setOffset(0); })
        .catch(e => { if (!ctl.signal.aborted) setError(e.message); });
    },150);
    return () => {clearTimeout(timer); ctl.abort();};
  }, [owner,query,state,offset,epoch]);
  useEffect(() => {
    if (!id) return;
    const ctl = new AbortController();
    post("outreach/detail",{owner,id},ctl.signal).then(setDetail)
      .catch(e=>{ if (!ctl.signal.aborted) setError(e.message); });
    return () => ctl.abort();
  },[owner,id,epoch]);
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
      <p className="muted">Общий каталог · Статусы и заметки выбранного профиля · Без отправки писем</p>
      <div className="directory-tools">
        <input aria-label="Поиск компании" placeholder="Поиск компании" value={query} onChange={e=>{reset();setQuery(e.target.value);}} />
        <select aria-label="Фильтр статуса" value={state} onChange={e=>{reset();setState(e.target.value);}}><option value="">Все статусы</option>{options}</select>
        <select aria-label="Профиль Outreach" value={owner} onChange={e=>switchProfile(Number(e.target.value))}>{list?.profiles.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select>
      </div>
      <p role="status">{message}</p>
      {error && <p role="alert">{error}</p>}
    </section>
    <div className="directory-grid">
      <section>
        {list?.items.map(c => <Button className="company-row" aria-pressed={id===c.id} key={c.id} onClick={()=>{setId(c.id);update();}}>
          <span><strong>{c.name}</strong><small>Вакансий {c.jobs} · Контактов {c.contacts}{c.applied ? " · Уже откликались" : ""}{c.contacted ? " · Был контакт" : ""}</small></span>
          <span>{labels[c.state]}</span></Button>)}
        {list?.total === 0 && <p>{query || state ? "Нет совпадений" : "Собери компании из сохранённых вакансий."}</p>}
        {list?.total > size && <div className="actions"><Button disabled={!offset} onClick={()=>setOffset(offset-size)}>Назад</Button>
          {offset+1}–{offset+list.items.length} <Button disabled={offset+size>=list.total} onClick={()=>setOffset(offset+size)}>Далее</Button></div>}
      </section>
      {id && id===detail?.id ? <Company key={id} data={detail} {...{owner,open,update}} /> :
        <section className="panel section"><h2>Карточка компании</h2><p className="muted">Выбери компанию, чтобы проверить контакты и историю обращений.</p></section>}
    </div>
  </div>;
}
