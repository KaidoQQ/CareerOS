import { tr, dateLocale } from "./locale";
import React, { useEffect, useState } from "react";
import { post } from "./studio";
import { Button } from "./ui";
import { workplace } from "./ui";

const choices = { get want() { return tr("Хочу откликнуться"); }, get skip() { return tr("Пропустить"); }, get unsure() { return tr("Не уверен"); } };

export default function FilterReview({ owner = 1 }) {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let mounted = true;
    post("review/state", { owner }).then(result => { if (mounted) setData(result); })
      .catch(err => { if (mounted) setError(err.message); })
      .finally(() => { if (mounted) setBusy(false); });
    return () => { mounted = false; };
  }, [owner]);
  async function action(path, payload) {
    setBusy(true);
    setError("");
    try {
      const result = await post("review/" + path, { ...payload, owner });
      setData(result);
      return true;
    }
    catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  const job = data?.current;
  const answered = data?.answered ?? [];
  const missed = answered.filter(item => item.choice === "want" && item.deferred);
  const last = answered.at(-1);
  return (
    <section className="section panel filter-review" aria-label={tr("Проверка фильтра")}>
      <h2>{tr("Проверка фильтра")}</h2>
      {data?.batches.length > 0 && <label>{tr("Подборка")}
        <select aria-label={tr("Подборка")} value={data.batch} disabled={busy} onChange={e => action("state", { batch: Number(e.target.value) })}>
          {data.batches.map(n => <option key={n} value={n}>{n}</option>)}
        </select>
      </label>}
      {error && <p role="alert">{error} <Button disabled={busy} onClick={() => action("state")}>{tr("Обновить")}</Button></p>}
      {busy && <p role="status">{tr("Загрузка подборки…")}</p>}
      {data && !data.total && <>
        <p>{tr("Оцени до")} {data.config.size} {tr("свежих вакансий из своей выдачи. После каждого выбора увидишь решение Career-Ops. Ответы сохраняются на этом компьютере.")}</p>
        <Button className="primary" disabled={busy} onClick={() => action("start")}>{tr("Начать проверку")}</Button>
      </>}
      {!!data?.total && <>
        <p className="muted">{tr("Оценено")} {answered.length} {tr("из")} {data.total} {tr("· Фильтр отложил бы писем:")} {data.potential_savings} {tr("· Из них ты хотел отправить:")} {data.missed}</p>
        {last && <p role="status">«{last.title}» · {last.score} / 5 · {last.deferred ? tr("фильтр отложил бы письмо") : tr("фильтр подготовил бы письмо")}</p>}
        {job ? <article key={job.id}>
          <h3>{job.title}</h3>
          <p>{[job.company, workplace(job)].filter(Boolean).join(" · ")}</p>
          <p className="muted">{job.published_at ? tr("Опубликовано") : tr("Найдено")} {new Date(job.published_at || job.created).toLocaleDateString(dateLocale())}</p>
          <a href={job.url} target="_blank" rel="noreferrer">{tr("Открыть объявление ↗")}</a>
          <pre className="review-description">{job.description || tr("Описание доступно в объявлении.")}</pre>
          <div className="actions">{Object.entries(choices).map(([choice, label]) =>
            <Button key={choice} disabled={busy} className={choice === "want" ? "primary" : ""}
              onClick={() => action("label", { id: job.id, choice })}>{label}</Button>)}</div>
        </article> : <><h3>{tr("Проверка завершена")}</h3>{data.batch === data.batches[0] && <Button disabled={busy} onClick={() => action("start", { next_after: data.batch })}>{tr("Начать следующую подборку")}</Button>}</>}
        {missed.length > 0 && <div>
          <h3>{tr("Подходящие вакансии, которые фильтр пропустил бы")}</h3>
          <ul>{missed.map(item => <li key={item.id}><a href={item.url} target="_blank" rel="noreferrer">{item.title} · {item.company}</a> — {item.reason}</li>)}</ul>
        </div>}
        {answered.length > 0 && <details>
          <summary>{tr("Все решения (")}{answered.length})</summary>
          <ul>{answered.map(item => <li key={item.id}>{item.title} · {workplace(item)} · {choices[item.choice]} · {item.score} / 5 · {item.deferred ? tr("отложить") : tr("подготовить")}</li>)}</ul>
        </details>}
      </>}
    </section>
  );
}
