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
    post("prescore", { id: jobId, owner }, controller.signal)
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
          <ul>
            {Object.entries(result.signals).map(([key, signal]) => (
              <li key={key}>
                <strong>{signalLabels[key]}</strong> · {signal.unknown ? tr("мало данных") : signal.score + " / 5"}
                <div className="muted">{signal.evidence}</div>
              </li>
            ))}
          </ul>
          {result.notes.map(note => <p key={note}>{notes[note]}</p>)}
        </>}
      </div>
    </section>
  );
}
