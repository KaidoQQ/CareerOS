import React, { useEffect, useState } from "react";
import { post } from "./studio";
import { Button } from "./ui";

export const signalLabels = {
  title: "Должность", requirements: "Обязательные навыки",
  domain: "Профессиональная область", comp: "Зарплата",
};
const notes = {
  cv_unreadable: "Не удалось извлечь текст из PDF.",
  missing_experience: "Добавьте подтверждённый опыт или текстовое CV в настройках.",
  missing_target_roles: "Укажите целевые должности в настройках.",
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
    <section aria-label="Предварительная оценка Career-Ops">
      <Button icon="briefcase" disabled={pending} onClick={() => setRefresh(n => n + 1)}>
        {pending ? "Считаю…" : "Обновить оценку Career-Ops"}
      </Button>
      <div aria-live="polite">
        {error && <p>{error}</p>}
        {result && <>
          <h3>Предварительная оценка · {result.score} / 5</h3>
          <ul>
            {Object.entries(result.signals).map(([key, signal]) => (
              <li key={key}>
                <strong>{signalLabels[key]}</strong> · {signal.unknown ? "мало данных" : signal.score + " / 5"}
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
