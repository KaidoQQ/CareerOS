import { replyTopics } from "./replyTopics";
import React, { useEffect, useState } from "react";
import { post } from "./studio";
import { dateLocale, tr } from "./locale";

const when = t => t ? new Date(t * 1000).toLocaleString(dateLocale()) : "";

export default function JobHistory({ owner, job, attempt }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setError(false);
    post("job/card", {owner, id:job.id}, controller.signal)
      .then(value => { if (!controller.signal.aborted) setData(value); })
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [owner, job.id, job.revision, attempt?.state, refresh]);

  const labels = {
    submitted: tr("Отклик отправлен"), failed: tr("Ошибка"), cancelled: tr("Отменено"),
    sent: tr("Отправлено"), blocked: tr("Заблокировано"), queued: tr("В очереди"),
    reply: tr("Ответ"), auto: tr("Автоответ"), bounce: tr("Ошибка доставки"),
    uncertain: tr("Нужно уточнить"), review: tr("На проверке"), excluded: tr("Исключено"),
    needs_input: tr("Нужно действие"), sending: tr("Отправляется"),
  };
  const unknown = tr("Исход неизвестен. Проверьте отправку вручную, не повторяйте её.");
  const attempts = data?.attempts || [], mail = data?.mail || [];
  const risk = attempts.some(a => a.state === "uncertain") || mail.some(m => m.state === "unknown");
  const cv = data?.cv;
  return <section className="job-history">
    {risk && <p role="alert">{unknown}</p>}
    <details>
      <summary>{tr("История вакансии")} {data && !error && <span>
        {cv && "CV v" + cv.revision + " · "}{tr("Попытки")} {attempts.length} · {tr("Письма")} {mail.length}
      </span>}</summary>
      <button type="button" onClick={() => setRefresh(n => n+1)}>{tr("Обновить историю")}</button>
      {error ? <p role="alert">{tr("Не удалось загрузить историю")}</p> : !data ?
        <p>{tr("Загрузка…")}</p> : <>
        <p>{cv ? (cv.source === "base" ? tr("Базовое CV") : tr("CV под вакансию")) + " · v" + cv.revision :
          tr("Сохранённой версии CV нет")}</p>
        {owner === 1 && <p>{tr("Версия карточки")} · {data.revision}</p>}
        {!attempts.length && !mail.length && <p>{tr("Нет связанных отправок")}</p>}
        {attempts.map(row => <article key={row.attempt_id || "legacy"}>
          <strong>{row.state === "uncertain" ? unknown : labels[row.state] || row.state}</strong>
          <div>{when(row.updated)} · {row.stage || row.state}</div>
        </article>)}
        {mail.map(row => <article key={row.id}>
          <strong>{row.subject}</strong>
          <div>{row.state === "unknown" ? unknown : labels[row.state] || row.state} · {when(row.created)}</div>
          <div>{tr("Версия письма")} · {row.revision}</div>
          {row.attachment && <div>PDF · {row.attachment.filename} · {row.attachment.digest?.slice(0,12)}</div>}
          {row.message_id && <div>{tr("Квитанция Gmail")} · {row.message_id}</div>}
          {row.thread_id && <div>{tr("Цепочка")} · {row.thread_id}</div>}
          {Object.entries(row.topics || {}).map(([topic, count]) =>
            <div key={topic}>{tr("Категория ответа")} · {replyTopics[topic]} × {count}</div>)}
          {row.replies.map(r => <div key={r.kind}>{labels[r.kind] || r.kind} × {r.count} · {when(r.checked)}</div>)}
        </article>)}
        {(attempts.length === 20 || mail.length === 20) && <small>{tr("До 20 последних записей каждого типа")}</small>}
      </>}
    </details>
  </section>;
}
