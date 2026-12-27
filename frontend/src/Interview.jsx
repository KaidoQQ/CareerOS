import React, { useState } from "react";
import { post } from "./studio";
import { Button } from "./ui";
import { tr } from "./locale";

export default function Interview({owner, zone, time, refresh}) {
  const [text, setText] = useState("");
  const [source, setSource] = useState(zone);
  const [fold, setFold] = useState("");
  const [slots, setSlots] = useState([]);
  const [current, choose] = useState(null);
  const [draft, edit] = useState("");
  const [messages, list] = useState([]);
  const [selected, select] = useState(null);
  const [target, setTarget] = useState(null);
  const [busy, lock] = useState(false);
  const [notice, say] = useState("");
  const [error, fail] = useState("");
  const [booking, setBooking] = useState("");
  const call = (action, data={}) => post("interview/"+action, {...data, owner});
  const span = item => time(item.start)+" — "+time(item.end);
  function reset() {
    setSlots([]); choose(null); edit(""); say(""); fail("");
  }
  async function run(action, value) {
    if (busy) return;
    if (action==="send" && !window.confirm(tr("Отправить только письмо?")+"\n"+target.sender+" → "+target.recipient+
      "\n"+target.subject+"\n"+span(current)+"\n\n"+draft)) return;
    if (action==="create" && !window.confirm(tr("Создать только встречу без приглашений?")+"\n"+current.calendar+"\n"+span(current))) return;
    lock(true); say(""); fail("");
    try {
      if (action==="extract") {
        reset();
        const result = await call("extract", {text, zone:source, fold});
        setSlots(result.items);
        if (!result.items.length) fail(tr("Не удалось распознать интервалы. Проверьте дату, часовой пояс и перевод часов."));
        else if (result.skipped) say(tr("Пропущено интервалов")+" · "+result.skipped);
      } else if (action==="prepare") {
        if (draft && !window.confirm(tr("Заменить текущий черновик?"))) return;
        const result = await call("prepare", value);
        choose({...value,...result}); setBooking(""); edit(result.free ? result.draft : "");
      } else if (action==="list") {
        select(null); setTarget(null);
        const result = await call("list");
        list(result.items);
        if (!result.items.length) say(tr("Нет связанных ответов. Проверьте Gmail и доступ к метаданным."));
      } else if (action==="target") {
        select(value); setTarget(null);
        if (value && !value.attempted) setTarget(await call("target", {id:value.id, mid:value.mid}));
      } else if (action==="create") {
        setBooking("unknown");
        const {zone, local, minutes, fold, calendar} = current;
        const result = await post("calendar/create", {zone, local, minutes, fold, owner,
          expected:current.start, expectedAccount:calendar, confirmed:true});
        setBooking(result.id);
        await refresh();
      } else {
        const {id,mid} = selected;
        if (action==="send") {
          list([]);
          select({...selected, attempted:true, start:current.start, end:current.end});
        }
        const result = await call(action, action==="send" ?
          {...current, id, mid, target, body:draft, confirmed:true} : {id,mid});
        if (result.receipt) {
          select(old=>({...old, receipt:result.receipt}));
          say(tr("Отправка подтверждена Gmail"));
        } else fail(tr("Квитанция не найдена. Проверьте отправленные письма вручную."));
      }
    } catch (e) {
      if (action==="create") await refresh().catch(()=>{});
      const errors = {
        "Past interval":tr("Интервал уже прошёл."),
        "Check availability again":tr("Занятость изменилась. Проверьте интервал повторно."),
        "Gmail rejected":tr("Gmail отклонил отправку. Обновите список ответов."),
        "Suppressed":tr("Адрес исключён из рассылки"),
      };
      fail(errors[e.message] || (action==="send" ? tr("Проверьте квитанцию перед дальнейшими действиями.") :
        tr("Не удалось выполнить действие. Проверьте подключение и обновите данные.")));
      if (action==="send") list([]);
    } finally {lock(false);}
  }
  return <details className="interview">
    <summary>{tr("Подтверждение собеседования")}</summary>
    <p>{tr("Вставьте только даты и время. Один день на строку. Укажите пояс организатора, если его нет в строке.")}</p>
    <fieldset className="calendar-fields" disabled={busy || !!draft}>
      <label>{tr("Интервалы приглашения")}<textarea maxLength={8000} value={text}
        placeholder="2028-05-01 10:00–10:30, 14:00–15:00 Europe/Warsaw"
        onChange={e=>{reset();setText(e.target.value);}}/></label>
      <label>{tr("Пояс организатора IANA")}<input value={source} onChange={e=>{reset();setSource(e.target.value);}}/></label>
      <label>{tr("Перевод часов")}<select value={fold} onChange={e=>{reset();setFold(e.target.value);}}>
        <option value="">{tr("Уточнить при повторе")}</option><option value="first">{tr("Первый час")}</option>
        <option value="second">{tr("Второй час")}</option></select></label>
    </fieldset>
    {draft ? <Button disabled={busy} onClick={()=>window.confirm(tr("Сбросить черновик и интервалы?")) && reset()}>{tr("Начать заново")}</Button> :
      <Button disabled={busy || !text.trim()} onClick={()=>run("extract")}>{tr("Найти интервалы")}</Button>}
    {!!slots.length && <p>{tr("Ваше время")} · {zone}</p>}
    {slots.map(s=><div key={s.start+s.end} className="actions">
      <Button disabled={busy} onClick={()=>run("prepare",s)}>{tr("Проверить занятость")}</Button>
      <span>{span(s)}<br/><small>{s.zone} · {s.localStart} — {s.localEnd}</small></span>
    </div>)}
    {current && <p>{current.free ? tr("Интервал свободен") : tr("Интервал уже занят.")} · {span(current)}</p>}
    {current?.free && <label>{tr("Черновик подтверждения")}<textarea rows={7} maxLength={8000}
      disabled={busy} value={draft} onChange={e=>edit(e.target.value)}/></label>}
    <div className="actions">
      <Button disabled={busy} onClick={()=>run("list")}>{tr("Загрузить ответы Gmail")}</Button>
      {!!messages.length && <select aria-label={tr("Ответ работодателя")} disabled={busy} value={selected?.mid || ""}
        onChange={e=>run("target",messages.find(m=>m.mid===e.target.value))}>
        <option value="">{tr("Выберите ответ")}</option>
        {messages.map(m=><option key={m.mid} value={m.mid}>{m.name} · {time(m.checked*1000)} · {m.mid}</option>)}
      </select>}
    </div>
    {selected?.attempted ? <>
      <p>{span(selected)} · {selected.receipt ? tr("Квитанция Gmail")+" · "+selected.receipt : tr("Исход отправки требует проверки")}</p>
      <Button disabled={busy} onClick={()=>run("verify")}>{tr("Сверить квитанцию")}</Button>
    </> : target && <>
      <p>{target.sender} → {target.recipient}<br/>{target.subject}</p>
      <Button disabled={busy || !current?.free || !draft.trim() || !!booking}
        onClick={()=>run("send")}>{tr("Отправить подтверждение")}</Button>
    </>}
    {current?.free && <>
      <p>{tr("Если нужны оба действия, сначала отправьте письмо. Запись встречи занимает выбранное время.")}</p>
      {booking ? <p>{booking==="unknown" ? tr("Проверьте результат в Google Calendar перед повтором.") :
        tr("Встреча подтверждена")+" · "+booking}</p> :
        <Button disabled={busy} onClick={()=>run("create")}>{tr("Создать встречу отдельно")}</Button>}
    </>}
    {busy && <p role="status">{tr("Проверяем…")}</p>}
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert">{error}</p>}
  </details>;
}
