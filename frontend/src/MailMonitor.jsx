import React, { useEffect, useState } from "react";
import { post } from "./studio";
import { Button } from "./ui";

const date = value => new Date(value * 1000).toLocaleString();

export default function MailMonitor({owner, metadata, epoch}) {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (busy) return;
    let active = true;
    async function read() {
      try {
        const result = await post("mail/monitor", {owner});
        if (active) { setData(result); }
      } catch (e) { if (active) setError(e.message); }
    }
    read();
    const timer = setInterval(read, 60000);
    return () => {active = false; clearInterval(timer);};
  }, [owner, epoch, busy]);

  async function change(operation, fields) {
    setBusy(true);
    try {
      setData(await post("mail/monitor", {owner, operation, ...fields}));
      setError("");
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  function configure(minutes, days) {
    if (minutes && !window.confirm("Проверять метаданные отправленных цепочек Gmail в фоне, пока запущен CareerOS? Письма отправляться не будут.")) return;
    change("configure", {minutes, days, confirmed: !!minutes});
  }
  return <section className="draft-box">
    <h3>Ответы и повторные контакты</h3>
    {error && <p role="alert">{error}</p>}
    {data && <>
      <div className="actions">
        <label>Проверять Gmail
          <select disabled={busy || !metadata} value={data.minutes}
            onChange={e => configure(Number(e.target.value), data.days)}>
            <option value="0">Вручную</option>
            <option value="15">Каждые 15 минут</option>
            <option value="60">Каждый час</option>
            <option value="360">Каждые 6 часов</option>
            <option value="1440">Каждые сутки</option>
          </select>
        </label>
        <label>Напомнить через
          <select disabled={busy} value={data.days} onChange={e => configure(data.minutes, Number(e.target.value))}>
            {[...new Set([3,5,7,10,14,30,data.days])].map(n => <option key={n} value={n}>{n} дн.</option>)}
          </select>
        </label>
      </div>
      {data.minutes > 0 && <p className="muted">До 10 цепочек за цикл. {data.last_run && "Последний цикл " + date(data.last_run)}
        {data.failed > 0 && " · Ошибок проверки " + data.failed}
        {" · Следующий цикл " + date(data.next_run)}</p>}
      <p className="muted">Показано до 50 писем без зарегистрированного ответа. Перед повторным контактом проверьте переписку в Gmail.</p>
      {!data.items.length && <p>Напоминаний пока нет.</p>}
      {data.items.map(item => <article key={item.id}>
        <strong>{item.subject}</strong>
        <p>{item.recipient} · отправлено {date(item.attempted)}</p>
        <div className="actions">
          <Button disabled={busy} onClick={() => change("snooze", {id:item.id})}>Отложить на 3 дня</Button>
          <Button disabled={busy} onClick={() => change("dismiss", {id:item.id})}>Закрыть напоминание</Button>
        </div>
      </article>)}
    </>}
  </section>;
}
