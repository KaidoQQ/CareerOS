import React from "react";
import { Button } from "./ui";

export default function SalaryIntelligence({data,t,group,busy,choose,name,page}) {
  function pager(key, label) {
    const {offset, total, size} = data.pages[key];
    if (total <= size) return null;
    const go = n => page({groups:data.pages.groups.offset, employers:data.pages.employers.offset, [key]:n});
    return <nav className="toolbar" aria-label={label}>
      <Button disabled={busy || !offset} onClick={()=>go(offset-size)}>{t("Назад","Previous")}</Button>
      <span>{offset+1}–{Math.min(total,offset+size)} / {total}</span>
      <Button disabled={busy || offset+size>=total} onClick={()=>go(offset+size)}>{t("Далее","Next")}</Button>
    </nav>;
  }
  const fmt = new Intl.NumberFormat(t("ru-RU","en-US"), {maximumFractionDigits:2});
  const units = {hour:t("час","hour"),day:t("день","day"),week:t("нед.","week"),month:t("мес.","month"),year:t("год","year")};
  const pct = (n,total) => total ? Math.round(100*n/total)+"%" : "—";
  return <section className="pay-panel">
    <h3>{t("Зарплаты и компании","Pay and employers")}</h3>
    <p>{t("Оплата указана","Pay disclosed")} · <strong>{pct(data.disclosed,data.count)}</strong> ({data.disclosed}/{data.count})
      {" · "}{t("Для расчёта","Usable")} {data.usable}</p>
    {!!data.unclear && <small>{t("Вне расчёта — неполные или неоднозначные суммы","Incomplete or ambiguous amounts excluded")} · {data.unclear}</small>}
    <details><summary>{t("Источники и методика","Sources and method")}</summary>
      <p>{t("Последняя сохранённая сумма на вакансию. Для вилки берём середину. Q1 и Q3 ограничивают средние 50% наблюдений. Валюты не пересчитываются. Небольшие выборки могут быть нерепрезентативны.",
        "Latest saved pay per listing. Ranges use their midpoint. Q1 and Q3 bound the middle 50%. No currency conversion. Small samples may be unrepresentative.")}</p>
      {data.sources.map(([s,n])=><div key={s}>{s} · {n}</div>)}
    </details>
    <label>{t("Группировать зарплаты","Group pay by")}
      <select value={data.split} disabled={busy} onChange={e=>{group(e.target.value);}}>
        <option value="all">{t("Условия оплаты","Pay terms")}</option>
        <option value="level">{t("Уровень позиции","Seniority")}</option>
        <option value="company">{t("Работодатель","Employer")}</option>
      </select>
    </label>
    {data.split==="company" && <small>{t("Только вакансии с известной компанией.","Only listings with a known employer.")}</small>}
    {!data.groups.length && <p>{t("Нет сопоставимых сумм для этой выборки.","No comparable pay for this sample.")}</p>}
    <div className="pay-groups">
      {data.groups.map((g,i)=><article key={i}>
        <b>{g.segment && (g.segment==="unknown" ? t("Уровень неизвестен","Unknown level") : g.segment)+" · "}{g.currency} / {units[g.period]}</b>
        <small>{g.basis==="unknown" ? t("Gross/net не указано","Gross/net unspecified") : g.basis} · {g.contract==="unknown" ? t("Договор не указан","Contract unspecified") : g.contract}</small>
        <strong>{fmt.format(g.median)}</strong> {t("медиана","median")} · n={g.count}
        {g.count>1 && <div>Q1 — Q3 · {fmt.format(g.q1)} – {fmt.format(g.q3)}</div>}
        <div>{t("Диапазон","Range")} · {fmt.format(g.low)} – {fmt.format(g.high)}</div>
      </article>)}
    </div>
    {pager("groups",t("Страницы зарплат","Salary pages"))}
    <h4>{t("Компании по числу вакансий","Employers by listing count")}</h4>
    {!data.employers.length && <small>{t("Компании не указаны","No named employers")}</small>}
    {data.employers.map((c,i)=><details key={c.name+i}>
      <summary>{c.name} · {c.count} {t("вак.","jobs")} · {t("с оплатой","pay disclosed")} {pct(c.disclosed,c.count)}</summary>
      <small>{t("Сопоставимых сумм","Usable pay records")} · {c.usable}</small>
      {!!c.skills.length && <p>{c.skills.map(([key,n])=>name(key)+" · "+n).join(" / ")}</p>}
      <p>{c.levels.map(([key,n])=>(key==="unknown" ? t("Уровень неизвестен","Unknown level") : key)+" · "+n).join(" / ")}</p>
      {c.examples.map(j=><Button key={j.id} onClick={()=>choose(j.id)}>{j.title}</Button>)}
    </details>)}
    {pager("employers",t("Страницы компаний","Employer pages"))}
  </section>;
}
