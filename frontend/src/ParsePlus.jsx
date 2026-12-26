import { tr } from "./locale";
import React, { useState } from "react";
import { Button, Field } from "./ui";
import { post } from "./studio";
export default function ParsePlus({ state, open, act, busy }) {
  const [url, setUrl] = useState(""),
    [title, setTitle] = useState("");
  const link = url.trim();
  const validLink = /^https:\/\//i.test(link) && URL.canParse(link);
  const invalidLink = Boolean(link) && !validLink;
  const p = state.parse_plus;
  const start = (apply) =>
    act(() => post("parse-plus", { url: link, title, apply }));
  return (
    <section className="section settings">
      <div className="panel">
        <h2>{tr("Разобрать одну вакансию")}</h2>
        <Field label={tr("Ссылка на вакансию")}>
          <input
            type="url"
            aria-invalid={invalidLink || undefined}
            aria-describedby={invalidLink ? "parse-url-error" : undefined}
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
        </Field>
        {invalidLink && (
          <p id="parse-url-error" role="status">{tr("Введите полную ссылку, начинающуюся с https://")}</p>
        )}
        <Field label={tr("Название (необязательно)")}>
          <input value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <div className="actions">
          <Button
            icon="file"
            className="primary"
            disabled={busy || p.running || !validLink}
            onClick={() => start(false)}
          >
            {tr("Разобрать и подготовить письмо")}
          </Button>
          <Button
            icon="send"
            disabled={
              busy || p.running || state.application.running || !validLink
            }
            onClick={() => start(true)}
          >
            {tr("Разобрать и начать отклик")}
          </Button>
        </div>
        <p className="muted">
          {tr("Финальную отправку с расходом Connects подтверждаешь на Upwork самостоятельно.")}
        </p>
      </div>
      <div className="panel">
        <h2>{tr("Ход выполнения")}</h2>
        <p>{tr(p.message)}</p>
        <pre>{p.events?.join("\n")}</pre>
        {p.job_id && (
          <Button onClick={() => open(p.job_id)}>
            {tr("Открыть карточку вакансии ↗")}
          </Button>
        )}
      </div>
    </section>
  );
}
