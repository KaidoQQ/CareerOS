import { tr } from "./locale";
import React, {useEffect,useState} from "react";
import {Button,Field} from "./ui";
import {post} from "./studio";

function localDay(ago) {
  const d=new Date();
  d.setDate(d.getDate()-ago);
  return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,10);
}

const labels={get sent() { return tr("Отправлено"); },get reply() { return tr("Ответили"); },get interview() { return tr("Собеседования"); },get offer() { return tr("Офферы"); },
  get rejected() { return tr("Отказы"); },get auto() { return tr("Автоответы"); },get bounce() { return tr("Возвраты"); },get unknown() { return tr("Нужно проверить"); }};

const pauseLabels = {captcha:"CAPTCHA",get login() { return tr("Вход в аккаунт"); },get linkedin() { return tr("Переход в LinkedIn"); },
  get upwork() { return tr("Подтверждение в Upwork"); },get unsupported() { return tr("Неподдерживаемый сайт"); },get fields() { return tr("Вопросы и поля формы"); },
  get form() { return tr("Форма не найдена"); },get submit() { return tr("Кнопка отправки"); },get confirmation() { return tr("Проверка отправки"); },
  get opening() { return tr("Открытие формы"); },get other() { return tr("Прочее"); }};

function Pauses({stats}) {
  return <section>
    <h2>{tr("Ручные остановки на сайтах")}</h2>
    <p className="muted">{tr("По дате остановки за выбранный период. Учитываются сохранённые события основного профиля. Повторные остановки одной вакансии считаются отдельно.")}</p>
    <div className="metric-grid">
      <div>{tr("Остановки")}<strong>{stats.total}</strong></div>
      <div>{tr("Вакансии с остановками")}<strong>{stats.jobs}</strong></div>
    </div>
    {stats.total>0 && <>
      <h3>{tr("Причины")}</h3>
      {stats.reasons.map(([key,n])=><p key={key}>{pauseLabels[key]} · {n}</p>)}
      <h3>{tr("Сайты с наибольшим числом остановок")}</h3>
      {stats.sites.map(([key,n])=><p key={key} style={{overflowWrap:"anywhere"}}>{key==="unknown"?tr("Сайт неизвестен"):key} · {n}</p>)}
    </>}
  </section>;
}

export function Analytics({owner,openLetters}) {
  const [start,from]=useState(()=>localDay(29)), [end,to]=useState(()=>localDay(0));
  const [data,set]=useState(null), [error,fail]=useState(""), [epoch,reload]=useState(0);
  const timezone=Intl.DateTimeFormat().resolvedOptions().timeZone || "Europe/Warsaw";
  useEffect(()=>{
    const ctl=new AbortController();
    set(null);fail("");
    post("outreach/metrics",{owner,start,end,timezone,include_pauses:true},ctl.signal)
      .then(r=>{if(!ctl.signal.aborted)set(r)})
      .catch(e=>{if(!ctl.signal.aborted)fail(e.message)});
    return ()=>ctl.abort();
  },[owner,start,end,timezone,epoch]);
  const days=Object.entries(data?.days || {});
  const peak=Math.max(1,...days.map(([,v])=>v.sent));
  return <section className="panel section">
    <div className="actions"><h2>{tr("Результаты писем")}</h2><Button onClick={()=>reload(epoch+1)}>{tr("Обновить")}</Button></div>
    <div className="actions">
      <Field label={tr("Период с")}><input type="date" value={start} onChange={e=>from(e.target.value)}/></Field>
      <Field label={tr("По")}><input type="date" value={end} onChange={e=>to(e.target.value)}/></Field>
      <small>{timezone}</small>
    </div>
    {error ? <p role="alert">{error}</p> : !data ? <p>{tr("Загрузка…")}</p> : <>
      <div className="metric-grid">{Object.entries(labels).map(([k,label])=><div key={k}>
        {label}<strong>{data.totals[k]}</strong>{data.rates[k]!=null && <small>{data.rates[k]}%</small>}
      </div>)}</div>
      <p className="muted">{tr("Доли от отправленных через Studio писем. Учитываем ответы Gmail и ручные отметки «Ответили» после отправки. Каждое письмо с ответом учитываем один раз. Одно письмо может пройти несколько этапов.")}</p>
      {data.totals.sent>0 && <div className="actions">
        <Button onClick={()=>openLetters(start,end,"sent")}>{tr("Письма за период")}</Button>
        <Button onClick={()=>openLetters(start,end,"reply")}>{tr("Письма с ответом")}</Button>
      </div>}
      {days.length ? <><h3>{tr("По дате отправки")}</h3>{days.reverse().map(([day,v])=>
        <div className="metric-day" key={day}><time>{day}</time><progress value={v.sent} max={peak}/>
          <span>{v.sent} {tr("писем · ответили")} {v.reply}</span></div>)}</> : <p>{tr("За эти даты нет подтверждённых отправок.")}</p>}
      {data.pauses && owner===1 && <Pauses stats={data.pauses}/>}
    </>}
  </section>;
}

export function ImportCSV({owner,update}) {
  const [preview,set]=useState(null), [busy,lock]=useState(false), [error,fail]=useState("");
  const [message,notify]=useState(""), [history,list]=useState([]), [epoch,reload]=useState(0);
  const request=(operation,fields={})=>post("outreach/csv",{owner,operation,...fields});
  useEffect(()=>{
    let live=true;
    request("history").then(r=>{if(live)list(r.items)}).catch(e=>{if(live)fail(e.message)});
    return ()=>{live=false};
  },[owner,epoch]);
  async function perform(action){
    lock(true);fail("");notify("");
    try {await action()} catch(e){fail(e.message)} finally {lock(false)}
  }
  async function read(file){
    set(null);
    if(!file)return;
    if(file.size>65536)throw Error(tr("Файл больше 64 КиБ"));
    const csv=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
    set({...await request("preview",{csv}),csv});
  }
  async function change(operation,fields){
    if(!window.confirm(operation==="commit"?tr("Добавить компании в общий каталог?"):tr("Отменить импорт для общего каталога? Карточки с историей сохранятся.")))return;
    const r=await request(operation,{...fields,confirmed:true});
    notify(operation==="commit"?tr("Новых компаний ·") + " "+r.added:tr("Удалено карточек ·") + " "+r.removed);
    set(null);update();reload(epoch+1);
  }
  return <section className="panel section">
    <h2>{tr("Импорт компаний")}</h2>
    <p>{tr("CSV в UTF-8 · до 500 строк и 64 КиБ. Заголовок")} <code>name,website</code>{tr(". Сайт можно оставить пустым.")}</p>
    <input type="file" aria-label={tr("CSV компаний")} accept=".csv" disabled={busy} onChange={e=>{
      const file=e.target.files[0];e.target.value="";perform(()=>read(file));
    }}/>
    {error && <p role="alert">{error}</p>}{message && <p role="status">{message}</p>}
    {preview && <><h3>{tr("Предпросмотр ·")} {preview.items.length}</h3>
      <div className="csv-preview">{preview.items.map(r=><p key={r.name}>{r.name} · {r.website || tr("Без сайта")}</p>)}</div>
      <Button className="primary" disabled={busy} onClick={()=>perform(()=>change("commit",{csv:preview.csv,digest:preview.digest}))}>{tr("Добавить компании")}</Button></>}
    <h3>{tr("Импорты профиля")}</h3>
    {history.map(b=><div className="actions" key={b.id}>
      <span>{new Date(b.created*1000).toLocaleString()} · {b.size} {tr("компаний")}</span>
      <Button disabled={busy} onClick={()=>perform(()=>change("undo",{batch:b.id}))}>{tr("Отменить импорт")}</Button>
    </div>)}
  </section>;
}
