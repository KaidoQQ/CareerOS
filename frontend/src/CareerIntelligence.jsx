import React, { useEffect, useRef, useState } from "react";
import { currentLanguage } from "./locale";
import { post } from "./studio";
import { Button } from "./ui";

const names = {python:"Python", sql:"SQL", javascript:"JavaScript", typescript:"TypeScript",
  postgresql:"PostgreSQL", "node.js":"Node.js", "c#":"C#", "c++":"C++", ".net":".NET",
  fastapi:"FastAPI", aws:"AWS", php:"PHP", pytorch:"PyTorch"};

export default function CareerIntelligence({owner}) {
  const [data, set] = useState(null);
  const [busy, lock] = useState(false);
  const [error, fail] = useState("");
  const request = useRef(null);
  useEffect(() => () => request.current?.abort(), []);
  const t = (ru, en) => currentLanguage() === "en" ? en : ru;
  const labels = {skills:t("Технологии","Technologies"), modes:t("Формат работы","Work arrangements"),
    locations:t("Локации","Locations"), levels:t("Уровень в заголовке","Level in title")};
  const terms = {unknown:t("Не указано","Not specified"), office:t("Офис","Office"),
    hybrid:t("Гибрид","Hybrid"), remote:t("Удалённо","Remote"), office_remote:t("Офис или удалённо","Office or remote")};
  async function load() {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    lock(true);
    fail("");
    try {
      set(await post("review/market", {owner}, controller.signal));
    } catch (e) {
      if (!controller.signal.aborted) { fail(e.message); set(null); }
    } finally { request.current = null; lock(false); }
  }
  return <details className="panel market" onToggle={e => { if (e.currentTarget.open) load(); }}>
    <summary>Career Intelligence</summary>
    <div className="toolbar">
      <strong>{t("Сохранённые вакансии по профилю","Saved profile matches")}</strong>
      <Button disabled={busy} onClick={load}>{busy ? t("Считаем…","Calculating…") : t("Обновить","Refresh")}</Button>
    </div>
    {error && <p role="alert">{error}</p>}
    {data && <div aria-live="polite">
      <p>{data.truncated && t("Последние ","Latest ")}{data.count} {t("вакансий","jobs")} · {data.companies} {t("компаний","employers")} · {data.days} {t("дн.","days")}</p>
      {data.count ? <>
        <div className="market-grid">{Object.entries(labels).map(([key,label]) =>
          <section key={key}><h3>{label}</h3>
            {!data[key].length && <small>{terms.unknown}</small>}
            {data[key].map(([value,n]) => <div key={value}>
              <span>{(key === "locations" ? value : terms[value] || names[value] || value[0].toUpperCase()+value.slice(1))}</span>
              <meter aria-label={value} min={0} max={data.count} value={n}/><b>{n}</b>
            </div>)}
          </section>)}</div>
        <small>{t("Считаем упоминания технологии один раз на вакансию. Это ваша выборка, а не весь рынок.",
          "Each technology counts once per listing. Results describe your sample only.")}</small>
      </> : <p>{t("Соберите вакансии или измените фильтры профиля.","Collect vacancies or adjust your profile filters.")}</p>}
    </div>}
  </details>;
}
