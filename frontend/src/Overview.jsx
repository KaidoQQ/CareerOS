import React from "react";
import { PAGE_SIZE } from "./studio";
import { Button, Icon, statuses } from "./ui";

export function Overview({ state, open }) {
  const { list, application_events = [] } = state;
  const days = Array.from({ length: 7 }, (_, index) => {
    const date = new Date();
    date.setDate(date.getDate() - 6 + index);
    const count = application_events.filter(
      (event) =>
        new Date(event.created * 1000).toDateString() === date.toDateString(),
    ).length;
    return {
      label: date.toLocaleDateString("ru-RU", { weekday: "short" }),
      count,
    };
  });
  const peak = Math.max(1, ...days.map((day) => day.count));
  return (
    <section className="overview">
      <div className="metrics">
        {[
          ["Все вакансии", list?.stats.total, "Сохранено в базе"],
          ["По профилю", list?.matched_total, "Подходящие вакансии"],
          ["Черновики", list?.stats.draft, "Письма для проверки"],
          ["Проверено", list?.stats.reviewed, "После просмотра"],
        ].map(([label, count, hint], index) => (
          <div className="panel" key={label}>
            <span className="metric-label">
              <Icon name={["briefcase", "user", "file", "check"][index]} />{label}
            </span>
            <strong>{count ?? "…"}</strong>
            <small>{hint}</small>
          </div>
        ))}
      </div>
      <div className="panel">
        <h3>Последние события по откликам</h3>
        <div className="bars">
          {!days.some(day => day.count) && <p>За последние 7 дней событий не было</p>}
          {days.map(({ label, count }) => (
            <div
              key={label}
              title={label + " · " + count}
              style={{ height: (count / peak) * 90 + "%" }}
            >
              <small>{label}</small>
            </div>
          ))}
        </div>
      </div>
      <div className="panel">
        <h3>Вакансии по профилю</h3>
        {list?.jobs.slice(0, 3).map((job) => (
          <Button
            className="opportunity"
            key={job.id}
            onClick={() => open(job.id)}
          >
            <span>
              {job.title}
              <small>{job.company || job.source}</small>
            </span>
            <span className="green">{statuses[job.status] || job.status}</span>
          </Button>
        ))}
        {!list?.jobs.length && (
          <small>{list ? "Совпадений пока нет" : "Загрузка…"}</small>
        )}
      </div>
      {list && (
        <div className="panel insights">
          <h3>
            <a href="#inbox">✦ Подбор по профилю</a>
          </h3>
          {list.stats.total ? (
            <p>
              Под фильтры профиля подходит {list.matched_total} из{" "}
              {list.stats.total} сохранённых вакансий.
            </p>
          ) : (
            <p>
              Укажите целевые должности в настройках профиля и запустите поиск
              вакансий.
            </p>
          )}
        </div>
      )}
    </section>
  );
}

export function Pipeline({ list, open, offset, setOffset, showStatus }) {
  if (!list) return <p>Загрузка…</p>;
  const archived = list.jobs.filter((job) => job.status === "archived");
  return (
    <section>
      {(offset > 0 || list.next_offset != null) && (
        <div className="actions">
          <Button
            disabled={!offset}
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
          >
            Назад
          </Button>
          <span>
            {Math.min(offset + 1, list.total)}–{offset + list.jobs.length} из{" "}
            {list.total}
          </span>
          <Button
            disabled={list.next_offset == null}
            onClick={() =>
              setOffset(list.next_offset, list.next_cursor, list.page_cursor)
            }
          >
            Дальше
          </Button>
        </div>
      )}
      <div className="pipeline">
        {Object.entries(statuses)
          .filter(([id]) => id !== "archived")
          .map(([status, label]) => {
            const jobs = list.jobs.filter((job) => job.status === status);
            return (
              <div key={status} className="panel">
                <h3>
                  <span aria-hidden="true">●</span> {label} · {jobs.length}
                </h3>
                {jobs.map((job) => (
                  <Button key={job.id} onClick={() => open(job.id)}>
                    <span>
                      {job.company || job.source}
                      <small>{job.title}</small>
                    </span>
                  </Button>
                ))}
                <Button
                  className="status-link"
                  onClick={() => showStatus(status)}
                >
                  Все вакансии ↗
                </Button>
              </div>
            );
          })}
      </div>
      {archived.length > 0 && (
        <details className="archive">
          <summary>Архив · {archived.length}</summary>
          {archived.map((job) => (
            <Button className="field" key={job.id} onClick={() => open(job.id)}>
              {job.company || job.source} · {job.title}
            </Button>
          ))}
        </details>
      )}
    </section>
  );
}
