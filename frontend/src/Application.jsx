import { tr } from "./locale";
import React, { useState } from "react";
import { Button, Field } from "./ui";
import { post } from "./studio";
const manual = (q) => ["file", "manual", "combobox"].includes(q.kind);
const check = (q) => ["radio", "checkbox"].includes(q.kind);
function Questions({ questions, id, attemptId, act, busy }) {
  const [answers, setAnswers] = useState(() =>
      Object.fromEntries(
        questions
          .filter((q) => !manual(q))
          .map((q) => [q.id, check(q) ? false : q.suggestion || ""]),
      ),
    ),
    [remember, setRemember] = useState(true);
  const change = (q, v) => setAnswers({ ...answers, [q.id]: v });
  return (
    <>
      <h3>{tr("Ответы для этой анкеты")}</h3>
      {questions.map((q) => (
        <div key={q.id}>
          <Field label={q.context ? q.context + " — " + q.label : q.label}>
            {manual(q) ? (
              <span>{tr("Заполни это поле в браузере.")}</span>
            ) : check(q) ? (
              <input
                type={q.group ? "radio" : "checkbox"}
                name={q.group || undefined}
                checked={answers[q.id]}
                onChange={(e) => {
                  const next = { ...answers };
                  if (q.group) {
                    for (const other of questions)
                      if (other.group === q.group) next[other.id] = false;
                  }
                  setAnswers({ ...next, [q.id]: e.target.checked });
                }}
              />
            ) : q.options?.length ? (
              <select
                value={answers[q.id]}
                onChange={(e) => change(q, e.target.value)}
              >
                <option value="">{tr("Выбери ответ")}</option>
                {q.options.map((o) => (
                  <option key={o}>{o}</option>
                ))}
              </select>
            ) : (
              <textarea
                rows="2"
                value={answers[q.id]}
                onChange={(e) => change(q, e.target.value)}
              />
            )}
          </Field>
          {q.evidence && (
            <small className="muted">{tr("Основание:")} {q.evidence}</small>
          )}
        </div>
      ))}
      <label className="check">
        <input
          type="checkbox"
          checked={remember}
          onChange={(e) => setRemember(e.target.checked)}
        />
        {tr("Запомнить ответы для следующих анкет (кроме согласий)")}
      </label>
      <Button
        disabled={busy}
        onClick={() =>
          act(() => post("apply/answers", { id, attempt_id: attemptId, answers, remember }))
        }
      >
        {tr("Принять ответы и продолжить")}
      </Button>
    </>
  );
}
export default function Application({ app, owner, open, act, busy }) {
  const recover = app.recovery?.items || [];
  if (owner !== 1 || (!app.job_id && !recover.length)) return null;
  const call = (path) => act(() => post("apply/" + path, { id: app.job_id, attempt_id: app.attempt_id }));
  return (
    <div className="panel" id="application-panel">
      <h2>{tr("Отклик")}</h2>
      <p>{tr(app.message)}</p>
      {recover.length > 0 && <section aria-label={tr("Прерванные отклики")}>
        <h3>{tr("Требуют проверки (")}{app.recovery.total})</h3>
        <ul>{recover.map(item => <li key={item.attempt_id}>
          <Button onClick={() => open(item.job_id)}>{item.title || item.job_id}</Button>
          {" "}{tr(item.message)}
        </li>)}</ul>
      </section>}
      {app.waiting && app.questions?.length > 0 && (
        <Questions
          key={app.job_id + JSON.stringify(app.questions)}
          questions={app.questions}
          id={app.job_id} attemptId={app.attempt_id}
          {...{ act, busy }}
        />
      )}
      {app.url && (
        <a href={app.url} target="_blank" rel="noreferrer">
          {tr("Открыть страницу ↗")}
        </a>
      )}
      {(app.running || app.waiting) && <div className="actions">
        <Button
          className="primary"
          disabled={busy || !app.waiting}
          onClick={() => call("resume")}
        >
          {tr("Продолжить после ручного действия")}
        </Button>
        <Button
          icon="check"
          disabled={busy || !app.running || !app.waiting}
          onClick={() => call("finish")}
        >
          {tr("Закончить отклик — отправил сам")}
        </Button>
        <Button disabled={busy || !app.running} onClick={() => call("cancel")}>
          {tr("Остановить отклик")}
        </Button>
      </div>}
    </div>
  );
}
