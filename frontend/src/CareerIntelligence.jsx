import React, { useEffect, useRef, useState } from "react";
import { currentLanguage } from "./locale";
import { post } from "./studio";
import SalaryIntelligence from "./SalaryIntelligence";
import CareerRoadmap from "./CareerRoadmap";
import MarketTrends from "./MarketTrends";
import { Button } from "./ui";

const names = {python:"Python", sql:"SQL", javascript:"JavaScript", typescript:"TypeScript",
  postgresql:"PostgreSQL", "node.js":"Node.js", "c#":"C#", "c++":"C++", ".net":".NET",
  fastapi:"FastAPI", aws:"AWS", php:"PHP", pytorch:"PyTorch"};

function Gap({gap, choose, t}) {
  const [all, expand] = useState(false);
  const kinds = [t("Упоминание","Mention"), t("Желательно","Preferred"), t("Обязательно","Required")];
  const items = gap.items;
  return <section className="skill-gap">
    <h3>{t("Какие навыки стоит проверить","Skills to review")}</h3>
    <p>{t("Покрытие требований","Requirement coverage")} <strong>{gap.coverage == null ? "—" : gap.coverage+"%"}</strong>
      {gap.eligible > 0 && <> · {t("Все выявленные обязательные навыки","All detected required skills")} <strong>{gap.covered} / {gap.eligible}</strong></>}</p>
    <small>{t("Сравниваем с подтверждённым опытом профиля. Упоминание в PDF — повод проверить навык. Обязательное требование весит 2, желательное — 1. Простые упоминания не влияют на процент.",
      "Compared with your verified profile experience. PDF mentions are hints. Required skills weigh 2, preferred skills 1. Mentions alone do not affect coverage.")}</small>
    {gap.unreadable && <p role="status">{t("PDF не удалось прочитать. Использован только профиль.","Could not read the PDF. Using the profile only.")}</p>}
    {!gap.eligible && <p>{t("Явные обязательные навыки не распознаны.","No explicit required skills detected.")}</p>}
    {!items.length && <p>{t("Нет технологий из словаря в этой выборке.","No recognized technologies in this sample.")}</p>}
    {items.map((item, index) => {
      if (!all && index >= 5) return null;
      const label = names[item.skill] || item.skill[0].toUpperCase()+item.skill.slice(1);
      return <details key={item.skill}>
        <summary><b>{label}</b> · {item.count} {t("вак.","jobs")} · {item.confirmed ? t("В профиле","In profile") :
          item.cv ? t("Проверить в CV","Check CV") : t("Не подтверждено","Unconfirmed")}
          {item.gain > 0 && <strong> · +{item.gain}</strong>}</summary>
        <p>{kinds[2]} · {item.required}　{kinds[1]} · {item.optional}</p>
        {item.gain > 0 && <p>{t("Только этот навык не подтверждён среди распознанных обязательных требований в вакансиях","Only this skill is unconfirmed among detected requirements for this many jobs")} — {item.gain}.</p>}
        {item.examples.map(job => <button type="button" className="job" key={job.id} onClick={() => choose(job.id)}>
          {job.title || t("Без названия","Untitled")} · {kinds[job.kind]}{job.sole && " (+1)"}</button>)}
      </details>;
    })}
    {items.length > 5 && <Button onClick={() => expand(!all)}>{all ? t("Свернуть","Show less") : t("Все навыки","All skills")}</Button>}
    <small>{t("Сначала показаны навыки, которые сами по себе закроют больше всего пробелов (+). Это оценка по тексту, а не прогноз трудоустройства.",
      "Skills that complete the most sets of required skills (+) come first. Text-based estimate only, not a hiring forecast.")}</small>
  </section>;
}

export default function CareerIntelligence({owner, choose}) {
  const [filters, change] = useState({});
  const [applied, apply] = useState({});
  const [plan, setPlan] = useState(null);
  const [pay, setPay] = useState(null);
  const [trends, showTrends] = useState(false);
  const [compare, toggle] = useState(false);
  const [data, set] = useState(null);
  const [loading, lock] = useState(false);
  const [saving, onSaving] = useState(false);
  const busy = loading || saving;
  const [error, fail] = useState("");
  const panel = useRef(null);
  const request = useRef(null);
  useEffect(() => () => request.current?.abort(), []);
  const t = (ru, en) => currentLanguage() === "en" ? en : ru;
  const labels = {skills:t("Технологии","Technologies"), modes:t("Формат работы","Work arrangements"),
    locations:t("Локации","Locations"), levels:t("Уровень в заголовке","Level in title")};
  const terms = {unknown:t("Не указано","Not specified"), office:t("Офис","Office"),
    hybrid:t("Гибрид","Hybrid"), remote:t("Удалённо","Remote"), office_remote:t("Офис или удалённо","Office or remote")};
  async function load(query=applied, gaps=compare, history=trends, salaries=pay, roadmap=plan, pages=null) {
    if (request.current || saving) return;
    const controller = new AbortController();
    request.current = controller;
    lock(true);
    fail("");
    try {
      const current = data?.salaries;
      const keep = query === applied && current && current.split === salaries;
      const pay_pages = pages ?? (keep ? {groups:current.pages.groups.offset, employers:current.pages.employers.offset} : null);
      set(await post("review/market", {owner, filters:query, gaps, trends:history, salaries, roadmap, pay_pages}, controller.signal));
    } catch (e) {
      if (!controller.signal.aborted) { fail(e.message); set(null); }
    } finally { request.current = null; lock(false); }
  }
  return <details ref={panel} className="panel market" onToggle={e => { if (e.currentTarget.open) load(); }}>
    <summary>Career Intelligence</summary>
    <div className="toolbar">
      <strong>{t("Сохранённые вакансии по профилю","Saved profile matches")}</strong>
      <Button disabled={busy} onClick={() => load()}>{busy ? t("Считаем…","Calculating…") : t("Обновить","Refresh")}</Button>
    </div>
    <details className="market-filter">
      <summary>{t("Уточнить выборку","Refine sample")}</summary>
      <form onSubmit={e=>{ e.preventDefault(); if (!busy) { apply(filters); load(filters); } }}>
        {Object.entries({title:t("Должность","Role"),location:t("Регион","Region"),source:t("Источник","Source")}).map(([key,label]) =>
          <label key={key}>{label}<input maxLength={100} value={filters[key] || ""} onChange={e=>change({...filters,[key]:e.target.value})}/></label>)}
        <label>{t("Уровень","Level")}<select value={filters.level || ""} onChange={e=>change({...filters,level:e.target.value})}>
          <option value="">{t("Все","Any")}</option>
          {["intern","junior","mid","senior","lead","principal","staff","unknown"].map(v=><option key={v} value={v}>{terms[v] || v}</option>)}
        </select></label>
        <label>{t("Период в пределах профиля","Within profile period")}<select value={filters.days || 90} onChange={e=>change({...filters,days:Number(e.target.value)})}>
          <option value={90}>{t("Весь период","Full period")}</option>
          {[1,3,7,14,30].map(n=><option key={n} value={n}>{n} {t("дн.","days")}</option>)}
        </select></label>
        <button type="submit" disabled={busy}>{t("Применить","Apply")}</button>
        <Button disabled={busy} onClick={()=>{change({});apply({});load({});}}>{t("Сбросить","Reset")}</Button>
      </form>
    </details>
    {error && <p role="alert">{error}</p>}
    {data && <div aria-live="polite">
      <p>{data.truncated && t("Последние ","Latest ")}{data.count} {t("вакансий","jobs")} · {data.companies} {t("компаний","employers")} · {data.days} {t("дн.","days")}</p>
      <Button disabled={busy} aria-pressed={trends} onClick={() => {showTrends(!trends);load(applied,compare,!trends);}}>
        {trends ? t("Скрыть динамику","Hide trends") : t("Сравнить периоды","Compare periods")}
      </Button>
      <Button disabled={busy} aria-pressed={!!pay} onClick={()=>{
        const next = pay ? null : "all";
        setPay(next);
        load(applied,compare,trends,next);
      }}>{pay ? t("Скрыть зарплаты","Hide salaries") : t("Зарплаты и компании","Pay and employers")}</Button>
      <Button disabled={busy} aria-pressed={!!plan} onClick={()=>{
        const next = plan ? null : {goal:"coverage",hours:5,first:""};
        setPlan(next);
        load(applied,compare,trends,pay,next);
      }}>{plan ? t("Скрыть план","Hide roadmap") : t("План развития","Career Roadmap")}</Button>
      {plan && data.roadmap && <CareerRoadmap onSaving={onSaving} owner={owner} options={plan} t={t} data={data.roadmap} busy={busy}
        name={v => names[v] || v[0].toUpperCase()+v.slice(1)}
        change={next=>{setPlan(next);load(applied,compare,trends,pay,next);}}
        choose={id=>{if(choose(id)) panel.current.open=false;}}/>}
      {data.salaries && <SalaryIntelligence name={v => names[v] || v[0].toUpperCase()+v.slice(1)} data={data.salaries} busy={busy} t={t}
        choose={id=>{if(choose(id)) panel.current.open=false;}}
        page={pages=>load(applied,compare,trends,pay,plan,pages)}
        group={value=>{setPay(value);load(applied,compare,trends,value);}}/>}
      {data.trends && <MarketTrends data={data.trends} t={t} name={v => names[v] || v[0].toUpperCase()+v.slice(1)}/>}
      {data.count ? <>
        <Button disabled={busy} aria-pressed={compare} onClick={() => {toggle(!compare);load(applied,!compare);}}>
          {compare ? t("Скрыть сравнение","Hide comparison") : t("Сравнить с профилем и CV","Compare with profile and CV")}
        </Button>
        {data.gap && <Gap gap={data.gap} choose={id => { if (choose(id)) panel.current.open = false; }} t={t}/>}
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
