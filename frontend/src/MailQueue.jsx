import { useTransferField } from "./Recovery";
import MailMonitor from "./MailMonitor";
import React, { useEffect, useState } from "react";
import { post } from "./studio";
import { Button, Field } from "./ui";

const names = { review:"Проверка", queued:"В очереди", sending:"Отправляется", sent:"Отправлено",
  unknown:"Проверить в Gmail → Отправленные", blocked:"Заблокировано", cancelled:"Отменено" };

const outcomes = {reply:"Ответ",auto:"Автоответ",bounce:"Ошибка доставки",uncertain:"Нужно уточнить",ignored:"Исключено"};

const reasons = {reference:"Ссылка на исходное письмо", address:"Совпадает адрес", domain:"Совпадает только домен"};

function ReplyReview({owner, row, refresh, update}) {
  const [page, setPage] = useState(null);
  const [pending, setPending] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState("");
  const [notice, notify] = useState("");
  async function review(operation, fields={}) {
    const selection = fields.mid;
    if (selection && !window.confirm("Письмо Gmail " + selection + " · " + row.name +
        "\nЗаписать результат «" + outcomes[fields.kind] + "»?")) return;
    setBusy(true); fail(""); notify("");
    try {
      const result = await post("mail/reply-review",{owner,id:row.id,operation,confirmed:true,...fields});
      if (operation==="scan") setPage(result);
      else if (operation==="pending") setPending(result.items);
      else {
        setPage(old=>old && {...old, items:old.items.filter(i=>i.mid!==selection)});
        setPending(old=>old.filter(i=>i.mid!==selection));
        notify("Результат сохранён");
        refresh(); update();
      }
    } catch(e) {fail(e.message)} finally {setBusy(false)}
  }
  function choices(mid, operation) {
    return <div className="actions">{["reply","auto","bounce","ignored"].map(kind=>
      <Button key={kind} disabled={busy} onClick={()=>review(operation,{mid,kind})}>
        {kind==="ignored"?"Исключить":outcomes[kind]}
      </Button>)}</div>;
  }
  return <details>
    <summary>Другие цепочки и спорные ответы</summary>
    <p>Проверка читает только заголовки до 15 входящих писем за раз. Сверьте отправителя и дату в Gmail.
      Совпадение домена само по себе не подтверждает ответ.</p>
    <div className="actions">
      <Button disabled={busy} onClick={()=>review("scan")}>Проверить другие цепочки</Button>
      {row.outcomes?.split(",").includes("uncertain") &&
        <Button disabled={busy} onClick={()=>review("pending")}>Уточнить тип ответа</Button>}
    </div>
    {busy && <p role="status">Проверяем…</p>}
    {error && <p role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {pending.map(({mid,address,date})=><div key={mid}>
      <p>Исходная цепочка · {address} {date ? new Date(date).toLocaleString("ru") : ""} · ID {mid}</p>{choices(mid,"resolve")}
    </div>)}
    {page && <>
      {!page.items.length && <p>На этой странице новых совпадений нет.</p>}
      {page.items.map(i=><div key={i.mid}>
        <strong>{i.address}</strong> · {new Date(i.date).toLocaleString("ru")}
        <p>{reasons[i.reason]} · Предварительно — {outcomes[i.kind]} · ID {i.mid}</p>
        {choices(i.mid,"link")}
      </div>)}
      {page.cursor && <Button disabled={busy} onClick={()=>review("scan",{cursor:page.cursor})}>Следующие входящие</Button>}
    </>}
  </details>;
}

async function encodeCV(file) {
  if (!file) return null;
  if (file.size > 2*1024*1024) throw Error("Максимальный размер PDF — 2 МиБ");
  const reader = new FileReader();
  const data = await new Promise((resolve,reject)=>{
    reader.onload = () => resolve(reader.result.split(",")[1]);
    reader.onerror = () => reject(Error("Не удалось прочитать PDF"));
    reader.readAsDataURL(file);
  });
  return {name:file.name,data};
}

export function Stage({owner, data, sender, refresh}) {
  const [file,setFile] = useState(null);
  const [subject,setSubject] = useState("Career opportunities at " + data.name);
  const [email,setEmail] = useState("");
  const [message,setMessage] = useState("");
  const [busy,setBusy] = useState(false);
  if (!sender || !data.draft || data.draft.stale || !data.contacts.length) return null;
  async function stage() {
    setBusy(true);
    try {
      await post("mail/stage", {owner,id:data.id,revision:data.draft.revision,recipient:email,sender,subject,cv:await encodeCV(file)});
      setMessage("Сохранённая версия добавлена на проверку. Открой вкладку «На проверке».");
      refresh();
    } catch (e) {setMessage(e.message);}
    finally {setBusy(false);}
  }
  return <section className="draft-box">
    <h3>На проверку · версия {data.draft.revision}</h3>
    <Field label="Получатель"><select value={email} onChange={e=>setEmail(e.target.value)}>
      <option value="">Выбери опубликованный адрес</option>
      {data.contacts.map(c=><option key={c.email} value={c.email}>{c.email}</option>)}
    </select></Field>
    <Field label="Тема письма"><input value={subject} maxLength={160} onChange={e=>setSubject(e.target.value)} /></Field>
    <Field label="CV · необязательный PDF до 2 МиБ"><input type="file" accept=".pdf" disabled={busy}
      onChange={e=>setFile(e.target.files[0] || null)} /></Field>
    <Button disabled={busy || !subject.trim() || !data.contacts.some(c=>c.email===email)} onClick={stage}>Добавить на проверку</Button>
    <p role="status">{message}</p>
  </section>;
}

export default function MailQueue({tab,navigate,owner,mail,setMail,epoch,refresh,update,historyView}) {
  const [preview,setPreview] = useState(null);
  useEffect(()=>()=>{if(preview) URL.revokeObjectURL(preview.url);},[preview]);
  const [checks,setChecks] = useState({});
  const [checking,setChecking] = useState(null);
  const [offline,setOffline] = useState("");
  const [search,setSearch] = useState(historyView.search || "");
  const [filter,setFilter] = useState(["all","without",...Object.keys(outcomes),...Object.keys(names)].includes(historyView.state) ? historyView.state : "all");
  const [start,from] = useState(historyView.start || ""), [end,to] = useState(historyView.end || "");
  const [pages,setPages] = useState([0]);
  useTransferField("mail",owner,{search,filter,start,end});
  const before = pages[pages.length-1];
  const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || "Europe/Warsaw";
  const requestKey = JSON.stringify([owner,search,filter,start,end,before,timezone]);
  const ready = mail.historyKey===requestKey;
  const visible = ready ? (mail.history?.items ?? mail.items.filter(r=>r.state!=="review")) : [];
  function change(set,value) { setError(""); set(value); setPages([0]); }
  const [selected,setSelected] = useState([]);
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  const active = mail.items.some(r=>["queued","sending"].includes(r.state));
  const pending = mail.items.filter(r=>r.state==="review");
  const checked = pending.filter(r=>selected.includes(r.id) && r.sender===mail.address);
  useEffect(()=>{
    const ctl = new AbortController();
    const timeout = setTimeout(()=>{
      ctl.abort();
      setOffline("Сервер долго не отвечает. Повторяем загрузку почты…");
    },12000);
    const history = tab==="sent" ? {query:search,state:filter,start,end,before,timezone} : undefined;
    const load = setTimeout(()=>post("mail/status",{owner,history},ctl.signal).then(result=>{
      if (!ctl.signal.aborted) {
        setOffline(""); setMail({...result,historyKey:history ? requestKey : null});
        if (active && !result.items.some(r=>["queued","sending"].includes(r.state))) update();
      }
    }).catch(e=>{
      if (ctl.signal.aborted) return;
      if (e.status===400) {setError(e.message); return;}
      setOffline(e.status===403 ? "Сессия истекла. Открой CareerOS через батник." : "Не удалось обновить почту. Проверь подключение к CareerOS."); }).finally(()=>clearTimeout(timeout)),history ? 180 : 0);
    const timer = (active || offline) && setTimeout(refresh,offline ? 10000 : 3000);
    window.addEventListener("online",refresh);
    return ()=>{ctl.abort(); clearTimeout(load); clearTimeout(timeout); clearTimeout(timer); window.removeEventListener("online",refresh);};
  },[owner,epoch,active,tab,offline,requestKey]);
  async function act(action,payload={}) {
    setBusy(true);setError("");
    const check = action==="replies";
    const feedback = text=>setChecks(old=>({...old,[payload.id]:text}));
    if (check) setChecking(payload.id);
    try {
      const result = await post("mail/"+action,{...payload,owner});
      if (check) {
        const time = new Date().toLocaleTimeString("ru",{hour:"2-digit",minute:"2-digit"});
        feedback((result.added ? "Новых сообщений "+result.added : "Новых ответов нет")+" · "+time);
        refresh(); update(); return;
      }
      if (action==="preview") {
        const bytes = Uint8Array.from(atob(result.data),c=>c.charCodeAt(0));
        const url = URL.createObjectURL(new Blob([bytes],{type:"application/pdf"}));
        setPreview({url,id:payload.id});
        return;
      }
      if (action==="connect" || action==="enable-replies") window.open(result.url,"_blank","noopener,noreferrer");
      setPreview(null); setSelected([]); refresh(); update();
    } catch(e) {if(check) feedback("Ошибка проверки · "+e.message); else setError(e.message); refresh();}
    finally {setChecking(null);setBusy(false);}
  }
  function approve() {
    if (window.confirm("Отправить выбранные письма (" + checked.length + ") через " + mail.address + "?\n" + checked.map(r=>r.recipient+" — "+r.subject+" · "+(r.filename || "без CV")).join("\n")))
      act("approve",{ids:checked.map(r=>r.id),attachments:Object.fromEntries(
        checked.filter(r=>r.digest).map(r=>[r.id,r.digest])),confirmed:true,sender:mail.address});
  }
  if(!["review","sent","gmail"].includes(tab)) return offline ? <p role="alert">{offline}</p> : null;
  return <section key={tab} className="panel section mail-queue">
    {offline && <div role="alert">{offline} <Button onClick={refresh}>Повторить</Button></div>}
    {mail.loading && !offline && <p role="status">Загружаем почту…</p>}
    {error && <p role="alert">{error}</p>}
    {!mail.loading && tab==="gmail" && <>
    <h2>Gmail · {mail.address || "Не подключён"}</h2>
    <div className="actions">
      {!mail.address ? <><Button disabled={busy} onClick={()=>act("connect")}>Подключить Gmail</Button>
        <Button disabled={busy} onClick={()=>act("connect",{metadata:true})}>Подключить с проверкой ответов</Button></> :
        <><Button disabled={busy||active} onClick={()=>window.confirm("Удалить подключение в CareerOS?") && act("disconnect")}>Отключить</Button>
        <Button disabled={busy||active} onClick={()=>window.confirm("Отозвать доступ приложения в Google?") && act("revoke")}>Отозвать доступ</Button></>}
      {mail.address && !mail.metadata && <Button disabled={busy||active}
        onClick={()=>window.confirm("Google предоставит доступ к метаданным всего ящика. CareerOS запросит заголовки выбранных цепочек без текста писем и вложений. Продолжить?")
          && act("enable-replies",{confirmed:true})}>Включить проверку ответов</Button>}
      <Button disabled={busy} onClick={()=>{setError(""); refresh();update();}}>Обновить Gmail</Button>
    </div>
    <MailMonitor key={owner} owner={owner} metadata={mail.metadata} epoch={epoch}/>
    {!mail.address && <p className="muted">После входа в Google вернись сюда и нажми «Обновить Gmail».</p>}

    {!mail.metadata && <p className="muted">Для проверки ответов подключи Gmail с доступом к метаданным. После подтверждения в Google нажми «Обновить Gmail». Действующее подключение сохраняется.</p>}
    </>}
    {!mail.loading && tab==="review" && <>
      <h2>На проверке · {pending.length}</h2>
      {!pending.length && <p className="muted">Здесь появятся письма, добавленные из карточек компаний.</p>}
      {pending.length>0 && <p>Проверь текст и CV. Отправятся только выбранные письма.</p>}
      {pending.map(r=><article key={r.id}>
        <strong>{r.sender} → {r.recipient}</strong><p>{r.name} · {r.subject}</p>
        <pre>{r.body}</pre>
        {r.filename ? <div>
          <Button disabled={busy} onClick={()=>act("preview",{id:r.id,digest:r.digest,filename:r.filename})}>Проверить CV · {r.filename}</Button>
          <small> {r.size} байт · SHA-256 {r.digest.slice(0,12)} · письмо #{r.id}</small>
          {preview?.id===r.id && <div>
            <iframe title="Просмотр CV" src={preview.url} width="100%" height="480" />
            <a href={preview.url} download={r.filename}>Скачать PDF</a>
            <Button onClick={()=>setPreview(null)}>Закрыть просмотр</Button>
          </div>}
        </div> : <p>Без вложения</p>}
        <label><input type="checkbox" disabled={busy || mail.address!==r.sender} checked={selected.includes(r.id)}
          onChange={e=>setSelected(e.target.checked?[...selected,r.id]:selected.filter(i=>i!==r.id))} /> Одобряю письмо для {r.recipient}</label>
        <div className="actions"><Button disabled={busy} onClick={()=>act("cancel",{id:r.id})}>Отменить</Button>
        <Button disabled={busy} onClick={()=>window.confirm("Исключить "+r.recipient+" для всех профилей?") && act("suppress",{recipient:r.recipient})}>Исключить адрес</Button></div>
      </article>)}
      <Button hidden={!pending.length} className="primary" icon="send" disabled={busy || !checked.length || !!offline} onClick={approve}>Отправить выбранные · {checked.length}</Button>
    </>}
    {!mail.loading && tab==="sent" && <>
      <div className="actions"><h2>История отправки</h2><Button onClick={refresh} disabled={busy}>Обновить</Button></div>
      {mail.items.some(r=>r.state==="unknown") && <p role="status">
        Есть отправки без подтверждения. Сверьте их с отправленными в Gmail.{" "}
        <Button onClick={()=>{setSearch("");from("");to("");change(setFilter,"unknown");}}>Показать неподтверждённые</Button>
      </p>}
      <div className="mail-filters">
        <input aria-label="Поиск писем" placeholder="Компания, адрес или тема" maxLength={200} value={search} onChange={e=>change(setSearch,e.target.value)}/>
        <select aria-label="Статус отправки" value={filter} onChange={e=>change(setFilter,e.target.value)}>
          <option value="all">Все статусы</option><option value="reply">С ответом человека</option>
          <option value="without">Без ответа человека</option>
          {Object.entries(outcomes).filter(([k])=>k!=="reply").map(([k,label])=><option key={k} value={k}>{label}</option>)}
          {Object.entries(names).filter(([k])=>k!=="review").map(([k,label])=><option key={k} value={k}>{label}</option>)}
        </select>
      </div>
      <div className="actions">
        <Field label="С даты"><input type="date" value={start} onChange={e=>change(from,e.target.value)}/></Field>
        <Field label="До даты включительно"><input type="date" value={end} onChange={e=>change(to,e.target.value)}/></Field>
        <Button onClick={()=>{setSearch("");setFilter("all");from("");change(to,"");}}>Сбросить фильтры</Button>
      </div>
      {(pages.length>1 || mail.history?.next_before) && <div className="actions">
        <Button disabled={pages.length===1 || busy} onClick={()=>setPages(old=>old.slice(0,-1))}>Предыдущие письма</Button>
        <span>Страница {pages.length}</span>
        <Button disabled={!ready || !mail.history?.next_before || busy} onClick={()=>setPages([...pages,mail.history.next_before])}>Следующие письма</Button>
      </div>}
      {!mail.metadata && <Button onClick={()=>navigate("gmail")}>Настроить проверку ответов в Gmail</Button>}
      {!ready && !error && !offline && <p role="status">Загружаем историю…</p>}
      {ready && !visible.length && <p className="muted">{search || start || end || filter!=="all" || before ? "Нет совпадений" : "Пока нет отправленных писем"}</p>}
      {visible.map(r=><article key={r.id} className="mail-entry">
        <div><h3>{r.name}</h3><span className="muted">{r.subject}</span>
          <div className="mail-tags"><span data-state={r.state}>{names[r.state]}</span>
            {r.outcomes && r.outcomes.split(",").map(k=><span key={k}>{outcomes[k]}</span>)}
            {r.has_reply && !r.outcomes?.split(",").includes("reply") ? <span>Ответ отмечен вручную</span> : null}
            {r.filename && <span>PDF</span>}
            {(r.attempted || r.created) && <time>{new Date((r.attempted || r.created)*1000).toLocaleString("ru",{dateStyle:"medium",timeStyle:"short"})}</time>}
          </div>
        </div>
        <div className="reply-control">
          {r.state==="sent" && r.has_thread && mail.metadata && mail.address===r.sender &&
            <Button disabled={busy} onClick={()=>act("replies",{id:r.id})}>{checking===r.id?"Проверяем…":"Проверить ответы"}</Button>}
          {r.state==="queued" && <Button disabled={busy} onClick={()=>act("cancel",{id:r.id})}>Отменить</Button>}
          <span role="status">{checking!==r.id && checks[r.id]}</span>
        </div>
        {r.state==="sent" && r.has_thread && mail.metadata && mail.address===r.sender &&
          <ReplyReview key={owner+"-"+r.id} owner={owner} row={r} refresh={refresh} update={update}/>}
        <details><summary>Подробности</summary>
          <p>{r.sender} → {r.recipient}</p>
          {r.filename && <p>{r.filename}</p>}
          {r.result && <p>{r.state==="sent"?"ID Gmail":"Результат"} · {r.result}</p>}
          {r.state==="sent" && <Button disabled={busy} onClick={()=>window.confirm("Исключить адрес для всех профилей?") && act("suppress",{recipient:r.recipient})}>Исключить адрес</Button>}
        </details>
      </article>)}

    </>}
  </section>;
}
