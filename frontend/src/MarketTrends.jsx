import React, { useState } from "react";
import { Button } from "./ui";

function Period({data, label, t}) {
  const sources = Object.entries(data.sources);
  return <section>
    <h4>{label} · {data.count}{data.truncated ? "+" : ""}</h4>
    <small>{data.start.slice(0,16)} — {data.end.slice(0,16)} UTC</small>
    {data.truncated && <p>{t("Учтены последние 500 записей","Latest 500 records used")}</p>}
    {!!data.reconstructed && <p>{t("Восстановлено из сохранённых данных","Reconstructed from saved records")} · {data.reconstructed}</p>}
    {!!sources.length && <details>
      <summary>{t("Источники и дни сбора","Sources and collection days")} · {sources.length}</summary>
      {sources.map(([s,n]) => <div key={s}>{s} · {n}</div>)}
      <hr/>
      {data.daily.map(([day,n]) => <div className="trend-day" key={day}>
        {day}<meter aria-label={day} min={0} max={data.count} value={n}/>{n}
      </div>)}
    </details>}
  </section>;
}

export default function MarketTrends({data,t,name}) {
  const [all, show] = useState(false);
  const {current, previous, changes, pairs} = data;
  const comparable = current.count && previous.count;
  function rows(list, title) {
    if (!list.length) return null;
    return <div className="trend-scroll"><table>
      <caption>{title}</caption>
      <thead><tr>
        <th>{t("Навыки","Skills")}</th><th>{t("Ранее","Prior")}</th>
        <th>{t("Сейчас","Current")}</th><th>{t("Δ п. п.","Δ pp")}</th>
      </tr></thead>
      <tbody>{list.map(({key,current:n,previous:p,delta}) =>
        <tr key={String(key)}>
          <th scope="row">{Array.isArray(key) ? key.map(name).join(" + ") : name(key)}</th>
          <td>{previous.count ? p : "—"}</td><td>{current.count ? n : "—"}</td>
          <td className={delta>0 ? "trend-up" : delta<0 ? "trend-down" : ""}>
            {delta == null ? "—" : (delta>0 ? "+" : "") + delta.toFixed(1)}
          </td>
        </tr>)}</tbody>
    </table></div>;
  }
  return <section className="market-trends">
    <h3>{t("Динамика спроса","Demand trends")}</h3>
    <p>{t("По дате первого сбора, включая закрытые вакансии и отклики. Повторный сбор не увеличивает счётчик.",
      "By first collection date, including expired and applied jobs. Repeat collections count once.")}</p>
    <div className="trend-periods">
      <Period data={previous} label={t("Предыдущий","Previous")} t={t}/>
      <Period data={current} label={t("Текущий","Current")} t={t}/>
    </div>
    {!comparable ? <p>{t("Для сравнения нужны данные за оба периода.","Both periods need observations to compare.")}</p> :
      <small>{t("Δ — изменение доли вакансий в процентных пунктах. Указано число вакансий, а не упоминаний.",
        "Δ is the change in share in percentage points. Counts represent jobs, not mentions.")}</small>}
    {!!comparable && (data.sourcesChanged || Math.min(current.count,previous.count)<20) &&
      <p>{t("Мало наблюдений или изменился набор источников. Разница может зависеть от сбора.",
        "Small sample or different sources. Collection patterns may explain changes.")}</p>}
    {rows(all ? changes : changes.slice(0,8),t("Технологии","Technologies"))}
    {changes.length>8 && <Button onClick={()=>show(!all)}>{all ? t("Свернуть","Show less") : t("Показать все","Show all")}</Button>}
    {rows(pairs,t("Частые сочетания за текущий период","Common pairs this period"))}
    {!pairs.length && <small>{t("Нет совместных упоминаний в текущем периоде.","No pairs in this period.")}</small>}
  </section>;
}
