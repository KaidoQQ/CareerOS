import React, { useEffect, useRef, useState } from "react";
import { post } from "./studio";
import { Button } from "./ui";

export default function Recommendations({ owner, choose }) {
  const panel = useRef(null);
  const pending = useRef(null);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  useEffect(() => () => pending.current?.abort(), []);

  async function load() {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setLoading(true);
    setError("");
    setData(null);
    try {
      const result = await post("outreach/career-recommendations", { owner, limit: 5 }, controller.signal);
      if (result.owner === owner) setData(result);
    } catch (e) {
      if (!controller.signal.aborted) setError(e.message);
    } finally {
      pending.current = null;
      setLoading(false);
    }
  }

  return (
    <details className="panel" ref={panel} onToggle={e => {
      if (e.currentTarget.open && !data && !error) load();
    }}>
      <summary>Подборка по успешным откликам</summary>
      <div role="status">
        {loading && "Сопоставляем вакансии с историей профиля…"}
        {error}
        {data && (!data.items.length ? "Нет новых вакансий по профилю." :
          !data.items[0].points ? "Совпадений с успешными откликами пока нет. Показываем вакансии по профилю." :
          `Сравнили ${data.considered} вакансий по профилю. Ответы · ${data.evidence.replied || 0}, интервью · ${data.evidence.interview || 0}, оферы · ${data.evidence.offer || 0}.`)}
      </div>
      {data?.items.map(job => (
        <button key={job.id} className="job" onClick={() => {
          if (choose(job.id)) panel.current.open = false;
        }}>
          <span className="job-title">{job.title}</span>
          <span className="muted">{job.company} · {job.location}</span>
          <span className="muted">{job.points ? "Совпадает в названии · " + job.reasons.join(", ") : "По профилю"}</span>
        </button>
      ))}
      <Button disabled={loading} onClick={load}>Обновить подборку</Button>
    </details>
  );
}
