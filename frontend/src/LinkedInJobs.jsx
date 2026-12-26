import { tr } from "./locale";
import React, { useState } from "react";
import { post } from "./studio";
import { Button, Field } from "./ui";

export default function LinkedInJobs({ cfg, setCfg, act, busy }) {
  const [result, setResult] = useState("");
  const url = cfg.linkedin_search_url || "";

  function collect() {
    act(async () => {
      setResult("");
      const { found, added, existing } = await post("linkedin/search", {
        url: url.trim(), limit: Math.min(100, Math.max(1, Number(cfg.limit) || 25)),
      });
      setResult(`${tr("Найдено на странице:") + " "}${found}${tr(". Добавлено:") + " "}${added}${tr(". Уже в списке:") + " "}${existing}.`);
    });
  }

  return <div className="panel">
    <h2>LinkedIn Jobs</h2>
    <Field label={tr("Ссылка на поиск вакансий LinkedIn")}>
      <input type="url" value={url} placeholder="https://www.linkedin.com/jobs/search/?keywords=Backend&location=Poland"
        onChange={e => setCfg(previous => ({ ...previous, linkedin_search_url: e.target.value }))} />
    </Field>
    <p>{tr("Скопируй ссылку после выбора фильтров на LinkedIn. Сохрани настройки, чтобы включить этот поиск в общий сбор. Без ссылки кнопка ниже ищет backend-стажировки и начальные позиции в Польше за неделю.")}</p>
    <Button disabled={busy} onClick={collect}>{tr("Собрать с сайта LinkedIn")}</Button>
    {result && <p role="status">{result}</p>}
  </div>;
}
