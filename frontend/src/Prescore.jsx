import { tr } from "./locale";
import React, { useEffect, useState } from "react";
import { post } from "./studio";
import { Button } from "./ui";

export const signalLabels = {
  get title() { return tr("Должность"); }, get requirements() { return tr("Обязательные навыки"); },
  get domain() { return tr("Профессиональная область"); }, get comp() { return tr("Зарплата"); },
};
const notes = {
  get cv_unreadable() { return tr("Не удалось извлечь текст из PDF."); },
  get missing_experience() { return tr("Добавьте подтверждённый опыт или текстовое CV в настройках."); },
  get missing_target_roles() { return tr("Укажите целевые должности в настройках."); },
};

export default function Prescore({ jobId, owner, render }) {
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 12000);
    setPending(true);
    setError("");
    post("prescore", { id: jobId, owner, include_skills: !render }, controller.signal)
      .then(data => { if (active) setResult(data); })
      .catch(err => { if (active) { setResult(null); setError(err.message); } })
      .finally(() => { clearTimeout(timer); if (active) setPending(false); });
    return () => { active = false; clearTimeout(timer); controller.abort(); };
  }, [jobId, owner, refresh]);
  if (render) return render({result, pending, error, refresh: () => setRefresh(n => n + 1)});
  return (
    <section aria-label={tr("Предварительная оценка Career-Ops")}>
      <Button icon="briefcase" disabled={pending} onClick={() => setRefresh(n => n + 1)}>
        {pending ? tr("Считаю…") : tr("Обновить оценку Career-Ops")}
      </Button>
      <div aria-live="polite">
        {error && <p>{error}</p>}
        {result && <>
          <h3>{tr("Предварительная оценка ·")} {result.score} / 5</h3>
          {result.skills && <SkillComparison skills={result.skills} />}
          <ul>
            {Object.entries(result.signals).map(([key, signal]) => (
              <li key={key}>
                <strong>{signalLabels[key]}</strong> · {signal.unknown ? tr("мало данных") : signal.score + " / 5"}
                {!(key === "requirements" && result.skills?.length) &&
                  <div className="muted">{signal.evidence}</div>}
              </li>
            ))}
          </ul>
          {result.notes.map(note => <p key={note}>{notes[note]}</p>)}
        </>}
      </div>
    </section>
  );
}

function SkillComparison({ skills }) {
  if (!skills.length) return <p className="muted">{tr("В вакансии не удалось выделить требования к навыкам.")}</p>;
  const labels = {
    matched: tr("Найдено"), missing: tr("Не найдено"), review: tr("Проверить"),
    required: tr("Обязательные"), preferred: tr("Желательные"), alternative: tr("Варианты требований"),
  };
  return <section className="skill-comparison" aria-label={tr("Сравнение с CV")}>
    <strong>{tr("Сравнение с CV")}</strong>
    <div className="skill-counts">
      {["matched", "review", "missing"].map(status => {
        const count = skills.filter(row => row.status === status).length;
        return <span key={status} data-status={status}>{labels[status]} · {count}</span>;
      })}
    </div>
    <p className="muted">{tr("Оценка учитывает упоминания. Откройте навык, чтобы проверить контекст.")}</p>
    {["required", "alternative", "preferred"].map(kind => {
      const rows = skills.filter(row => row.kind === kind);
      if (!rows.length) return null;
      return <div key={kind}>
        <h4>{labels[kind]}</h4>
        {rows.map(row => <details key={row.name}>
          <summary>{row.name}<span data-status={row.status}>{labels[row.status]}</span></summary>
          {row.listing && <p><b>{tr("Вакансия")}</b> · {row.listing}</p>}
          {row.evidence ? <p><b>{row.source === "cv" ? "CV" : tr("Профиль")}</b> · {row.evidence}</p> :
            <p>{tr("В доступных данных нет подтверждения опыта.")}</p>}
        </details>)}
      </div>;
    })}
    {skills.length === 40 && <p>{tr("Показано до 40 навыков.")}</p>}
  </section>;
}
