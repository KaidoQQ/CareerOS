import React, { useEffect, useState } from "react";
import { post } from "./studio";
import { Button } from "./ui";
import { dateLocale, tr } from "./locale";
import Interview from "./Interview";

const browserZone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
const time = iso => new Date(iso).toLocaleString(dateLocale(), {timeZone:browserZone, timeZoneName:"short"});

export default function Calendar({owner}) {
  const [data, setData] = useState({});
  const [form, setForm] = useState({zone:browserZone, local:"", minutes:30, fold:""});
  const [slot, setSlot] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState("");
  const [notice, notify] = useState("");
  const [link, setLink] = useState("");
  const change = values => {setForm({...form, ...values}); setSlot(null); fail(""); notify("");};
  async function refresh() {
    const status = await post("calendar/status", {owner});
    setData(status);
    if (status.address) setLink("");
  }
  async function run(action, fields={}, prompt="") {
    if (busy || (prompt && !window.confirm(prompt))) return;
    setBusy(true); fail(""); notify(""); setSlot(null);
    try {
      if (action === "status") return await refresh();
      const result = await post("calendar/"+action,{owner, ...fields, confirmed:true});
      if (action === "connect") {
        setLink(result.url);
        window.open(result.url, "_blank", "noopener,noreferrer");
        notify(tr("Завершите вход в Google и обновите календарь."));
      } else if (action === "check") setSlot(result);
      else {
        setLink("");
        await refresh();
        notify(result.state === "cancelled" ? tr("Встреча отменена") :
          result.state === "confirmed" ? tr("Встреча подтверждена") : tr("Календарь отключён"));
      }
    } catch (e) {
      const known = {
        "Nonexistent local time":tr("Это время пропущено при переводе часов."),
        "Ambiguous local time":tr("Выберите первый или второй повтор часа."),
        "Invalid calendar interval":tr("Проверьте время, часовой пояс и длительность."),
        "Calendar conflict":tr("Интервал уже занят."),
        "Revocation not confirmed":tr("Отзыв доступа не подтверждён."),
        "Reconnect Calendar":tr("Подключите календарь заново."),
      };
      fail(known[e.message] || (["create","cancel","verify"].includes(action) ?
        tr("Проверьте результат в Google Calendar перед повтором.") :
        tr("Проверьте подключение, настройки Google OAuth и доступ к Calendar API.")));
      if (["create","cancel","verify"].includes(action)) await refresh().catch(()=>{});
    } finally {setBusy(false);}
  }
  useEffect(()=>{run("status");}, []);
  return <section className="panel section calendar">
    <h2>Google Calendar</h2>
    <p>{data.address || tr("Отдельное подключение. Проверяем занятость основного календаря и управляем встречами в календаре CareerOS.")}</p>
    <div className="actions">
      {!data.address && <Button disabled={busy} onClick={()=>run("connect")}>{tr("Подключить календарь")}</Button>}
      <Button disabled={busy} onClick={()=>run("status")}>{tr("Обновить календарь")}</Button>
      {link && <a href={link} target="_blank" rel="noreferrer">{tr("Войти в Google")}</a>}
    </div>
    {busy && <p role="status">{tr("Проверяем…")}</p>}
    {error && <p role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {data.setupUnknown && <p role="alert">{tr("Создание календаря не подтверждено. Проверьте Google Calendar.")}</p>}
    {data.address && <>
      <Interview key={data.address} owner={owner} zone={browserZone} time={time} refresh={refresh}/>
      <h3>{tr("Время собеседования")}</h3>
      <fieldset disabled={busy || data.setupUnknown} className="calendar-fields">
        <label>{tr("Дата и время")}<input type="datetime-local" value={form.local} onChange={e=>change({local:e.target.value})}/></label>
        <label>{tr("Часовой пояс IANA")}<input value={form.zone} placeholder="Europe/Warsaw" onChange={e=>change({zone:e.target.value})}/></label>
        <label>{tr("Длительность, мин")}<input type="number" min="5" max="480" value={form.minutes} onChange={e=>change({minutes:Number(e.target.value)})}/></label>
        <label>{tr("Перевод часов")}<select value={form.fold} onChange={e=>change({fold:e.target.value})}>
          <option value="">{tr("Уточнить при повторе")}</option>
          <option value="first">{tr("Первый час")}</option><option value="second">{tr("Второй час")}</option>
        </select></label>
      </fieldset>
      <Button disabled={busy || !form.local || data.setupUnknown} onClick={()=>run("check",form)}>{tr("Проверить занятость")}</Button>
      {slot && <div role="status">
        <p>{slot.free ? tr("Интервал свободен") : tr("Интервал уже занят.")} · {form.zone} · {slot.localStart} — {slot.localEnd}</p>
        <p>{browserZone} · {time(slot.start)} — {time(slot.end)}</p>
        {slot.free && <Button disabled={busy} onClick={()=>run("create",{...form, expected:slot.start},
          tr("Создать личную встречу без приглашений?")+" "+time(slot.start)+" — "+time(slot.end))}>{tr("Добавить в CareerOS Calendar")}</Button>}
      </div>}
      <h3>{tr("Встречи CareerOS")}</h3>
      {!data.holds.length && <p>{tr("Встреч пока нет")}</p>}
      {data.holds.map(item=><div key={item.id} className="actions">
        <span>{time(item.start)} — {time(item.end)}</span>
        {item.state === "unknown" && <span>{tr("Нужно уточнить")}</span>}
        <Button disabled={busy} onClick={()=>run("verify",{id:item.id})}>{tr("Сверить с Google")}</Button>
        {item.state === "confirmed" && <Button disabled={busy} onClick={()=>run("cancel",{id:item.id},
          tr("Отменить встречу?")+" "+time(item.start))}>{tr("Отменить встречу")}</Button>}
      </div>)}
      <details><summary>{tr("Управление доступом")}</summary><div className="actions">
        <Button disabled={busy} onClick={()=>run("disconnect",{},tr("Отключить календарь на этом устройстве?"))}>{tr("Отключить")}</Button>
        <Button disabled={busy} onClick={()=>run("revoke",{},tr("Google может отозвать также доступ Gmail в этом проекте. Продолжить?"))}>{tr("Отозвать доступ")}</Button>
      </div></details>
    </>}
  </section>;
}
