import React, { useEffect, useRef, useState } from "react";
import { currentLanguage } from "./locale";
import { post } from "./studio";
import { Button, workplace } from "./ui";

export default function AdaptiveScoring({owner, choose}) {
  const panel = useRef(null);
  const pending = useRef(null);
  const [data, set] = useState(null);
  const [visible, show] = useState(10);
  const [busy, lock] = useState(false);
  const [weight, adjust] = useState(35);
  const [error, fail] = useState("");
  const t = (ru, en) => currentLanguage() === "en" ? en : ru;
  const meta = data?.adaptive;
  const active = meta?.enabled;
  const choices = {want:t("Интересно","Interested"), skip:t("Пропустить","Skip"), unsure:t("Не уверен","Unsure")};
  useEffect(() => () => pending.current?.abort(), []);

  async function load(action, values = {}) {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    lock(true);
    fail("");
    try {
      if (action) await post("review/adaptive", {owner, action, ...values}, controller.signal);
      const page = await post("outreach/career-recommendations", {owner, adaptive:true, limit:50}, controller.signal);
      if (!controller.signal.aborted && page.owner === owner) {
        set(page);
        adjust(Math.round(page.adaptive.weight * 100));
      }
    } catch (e) {
      if (!controller.signal.aborted) {
        set(null);
        fail(e.message);
      }
    } finally {
      pending.current = null;
      lock(false);
    }
  }

  return <details className="panel adaptive" ref={panel} onToggle={e => {
    if (e.currentTarget.open && !data && !error) load();
  }}>
    <summary>{t("Персональный рейтинг", "Personal ranking")}</summary>
    {error && <p role="alert">{error}</p>}
    {busy && <p role="status">{t("Сравниваем вакансии…","Comparing vacancies…")}</p>}
    {meta && <>
      <p className="muted">{t("Оценки влияют только на порядок в этой подборке. Ничего не отправляется. Обучение локальное.",
        "Ratings only reorder this shortlist. Learning stays local. Nothing is sent.")}</p>
      <div className="actions">
        <Button disabled={busy} onClick={() => load("settings", {enabled:!active, weight:meta.weight})}>
          {active ? t("Отключить обучение","Disable learning") : t("Включить обучение","Enable learning")}
        </Button>
        {active && <span>{t("Модель","Model")} {meta.version ? "v"+meta.version : "—"} · {meta.samples || 0} {t("примеров","examples")}</span>}
      </div>
      {active && <details>
        <summary>{t("Настройки и статистика","Settings and statistics")}</summary>
        <p>{Object.entries(choices).map(([k,v]) => v+" · "+(meta.stats[k] || 0)).join(" / ")}</p>
        <label>{t("Вес предпочтений","Preference weight")} · {weight}%
          <input type="range" min="0" max="100" step="1" value={weight} disabled={busy}
            onChange={e => adjust(Number(e.target.value))}/>
        </label>
        <div className="actions">
          <Button disabled={busy || weight === Math.round(meta.weight*100)} onClick={() => load("settings",{enabled:true,weight:weight/100})}>{t("Сохранить вес","Save weight")}</Button>
          <Button disabled={busy} onClick={() => load("import")}>{t("Импорт из проверки фильтра","Import filter reviews")}</Button>
          <Button disabled={busy} onClick={() => load("train")}>{t("Переобучить","Retrain")}</Button>
          <Button disabled={busy || !meta.rollback} onClick={() => load("rollback")}>{t("Откатить модель","Roll back model")}</Button>
          <Button disabled={busy} onClick={() => {
            if (window.confirm(t("Удалить оценки и модели этого профиля? Архив проверки фильтра останется.",
              "Erase this profile’s ratings and models? Filter reviews will stay in the archive."))) load("reset");
          }}>{t("Сбросить обучение","Reset learning")}</Button>
        </div>
      </details>}
      {active && !meta.version && <p>{t("Для старта оцени минимум 4 интересные и 4 неподходящие вакансии с разными признаками. «Не уверен» не влияет на обучение.",
        "Rate at least 4 interesting and 4 unsuitable jobs with different features. Unsure does not train the model.")}</p>}
      {!!meta.notes?.length && <p>{t("Проверь целевые роли, опыт и доступность CV для точной базовой оценки.","Check target roles, experience and CV access for a reliable base score.")}</p>}
      <p className="muted">{t("Сравнили","Compared")} {data.considered} · {t("Оценка из 100, не вероятность найма","Score out of 100, not hiring odds")}</p>
      {data.items.slice(0,visible).map(job => <article key={job.id}>
        <button className="job" onClick={() => { if (choose(job.id)) panel.current.open = false; }}>
          <span className="job-title">{job.title}</span>
          <span className="muted">{[job.company,workplace(job)].filter(Boolean).join(" · ")}</span>
        </button>
        <p><strong>{t("Итог","Final")} {job.final}</strong> · Career-Ops {job.base} · {t("Личная","Personal")} {job.personal ?? "—"}</p>
        {!!job.factors.length && <p className="muted">{job.factors.map(v => (v.positive ? "+ " : "− ") + v.term.split(":").slice(1).join(":")).join(" · ")}</p>}
        {active && <div className="actions">{Object.entries(choices).map(([choice,label]) =>
          <Button key={choice} disabled={busy} aria-pressed={job.choice===choice}
            className={job.choice===choice ? "primary" : ""} onClick={() => load("label",{id:job.id,choice})}>{label}</Button>)}</div>}
      </article>)}
      {data.items.length > visible && <Button onClick={() => show(visible+10)}>{t("Ещё вакансии","Show more jobs")}</Button>}
    </>}
    <Button disabled={busy} onClick={() => load()}>{t("Обновить рейтинг","Refresh ranking")}</Button>
  </details>;
}
