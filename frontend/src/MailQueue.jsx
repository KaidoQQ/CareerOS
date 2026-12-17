import React, { useEffect, useState } from "react";
import { post } from "./studio";
import { Button, Field } from "./ui";

const names = { review:"Проверка", queued:"В очереди", sending:"Отправляется", sent:"Отправлено",
  unknown:"Проверить в Gmail → Отправленные", blocked:"Заблокировано", cancelled:"Отменено" };

export function Stage({owner, data, sender, refresh}) {
  const [subject,setSubject] = useState("Career opportunities at " + data.name);
  const [email,setEmail] = useState("");
  const [message,setMessage] = useState("");
  const [busy,setBusy] = useState(false);
  if (!sender || !data.draft || data.draft.stale || !data.contacts.length) return null;
  async function stage() {
    setBusy(true);
    try {
      await post("mail/stage", {owner,id:data.id,revision:data.draft.revision,recipient:email,sender,subject});
      setMessage("Сохранённая версия добавлена на проверку. Открой очередь Gmail выше.");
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
    <Button disabled={busy || !subject.trim() || !data.contacts.some(c=>c.email===email)} onClick={stage}>Добавить на проверку</Button>
    <p role="status">{message}</p>
  </section>;
}

export default function MailQueue({owner,mail,setMail,epoch,refresh,update}) {
  const [selected,setSelected] = useState([]);
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  const active = mail.items.some(r=>["queued","sending"].includes(r.state));
  const pending = mail.items.filter(r=>r.state==="review");
  const checked = pending.filter(r=>selected.includes(r.id) && r.sender===mail.address);
  useEffect(()=>{
    const ctl = new AbortController();
    post("mail/status",{owner},ctl.signal).then(result=>{
      if (!ctl.signal.aborted) {
        setMail(result);
        if (active && !result.items.some(r=>["queued","sending"].includes(r.state))) update();
      }
    }).catch(e=>{ if (!ctl.signal.aborted) setError(e.message); });
    const timer = active && setTimeout(refresh,3000);
    return ()=>{ctl.abort(); clearTimeout(timer);};
  },[owner,epoch,active]);
  async function act(action,payload={}) {
    setBusy(true);setError("");
    try {
      const result = await post("mail/"+action,{...payload,owner});
      if (action==="connect") window.open(result.url,"_blank","noopener,noreferrer");
      setSelected([]); refresh(); update();
    } catch(e) {setError(e.message); refresh();}
    finally {setBusy(false);}
  }
  function approve() {
    if (window.confirm("Отправить через " + mail.address + " без вложений?\n" + checked.map(r=>r.recipient+" — "+r.subject).join("\n")))
      act("approve",{ids:checked.map(r=>r.id),confirmed:true,sender:mail.address});
  }
  return <section className="panel section mail-queue">
    <h2>Gmail · {mail.address || "Не подключён"}</h2>
    <div className="actions">
      {!mail.address ? <Button disabled={busy} onClick={()=>act("connect")}>Подключить Gmail</Button> :
        <><Button disabled={busy||active} onClick={()=>window.confirm("Удалить подключение в Job Studio?") && act("disconnect")}>Отключить</Button>
        <Button disabled={busy||active} onClick={()=>window.confirm("Отозвать доступ приложения в Google?") && act("revoke")}>Отозвать доступ</Button></>}
      <Button disabled={busy} onClick={()=>{setError(""); refresh();update();}}>Обновить Gmail</Button>
    </div>
    {!mail.address && <p className="muted">После входа в Google вернись сюда и нажми «Обновить Gmail».</p>}
    {error && <p role="alert">{error}</p>}
    <details open={pending.length>0}><summary>Проверить письма · {pending.length}</summary>
      <p>Только текст, без CV и вложений. До 5 писем за раз и 10 за 24 часа.</p>
      {pending.map(r=><article key={r.id}>
        <strong>{r.sender} → {r.recipient}</strong><p>{r.name} · {r.subject}</p>
        <pre>{r.body}</pre>
        <label><input type="checkbox" disabled={busy || mail.address!==r.sender} checked={selected.includes(r.id)}
          onChange={e=>setSelected(e.target.checked?[...selected,r.id]:selected.filter(i=>i!==r.id))} /> Одобряю письмо для {r.recipient}</label>
        <div className="actions"><Button disabled={busy} onClick={()=>act("cancel",{id:r.id})}>Отменить</Button>
        <Button disabled={busy} onClick={()=>window.confirm("Исключить "+r.recipient+" для всех профилей?") && act("suppress",{recipient:r.recipient})}>Исключить адрес</Button></div>
      </article>)}
      <Button className="primary" icon="send" disabled={busy || !checked.length || checked.length>5} onClick={approve}>Отправить выбранные · {checked.length}</Button>
    </details>
    <details open={active}><summary>История отправки · {mail.items.length-pending.length}</summary>
      {mail.items.filter(r=>r.state!=="review").map(r=><p key={r.id}>{r.recipient} · {names[r.state]} {r.result}
        {r.state==="queued" && <Button onClick={()=>act("cancel",{id:r.id})}>Отменить</Button>}
        {r.state==="sent" && <Button onClick={()=>window.confirm("Исключить адрес для всех профилей?") && act("suppress",{recipient:r.recipient})}>Исключить адрес</Button>}</p>)}
    </details>
  </section>;
}
