import { tr, dateLocale } from "./locale";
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
      label: date.toLocaleDateString(dateLocale(), { weekday: "short" }),
      count,
    };
  });
  const peak = Math.max(1, ...days.map((day) => day.count));
  return (
    <section className="overview">
      <div className="metrics">
        {[
          [tr("Все вакансии"), list?.stats.total, tr("Сохранено в базе")],
          [tr("По профилю"), list?.matched_total, tr("Подходящие вакансии")],
          [tr("Черновики"), list?.stats.draft, tr("Письма для проверки")],
          [tr("Проверено"), list?.stats.reviewed, tr("После просмотра")],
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
        <h3>{tr("Последние события по откликам")}</h3>
        <div className="bars">
          {!days.some(day => day.count) && <p>{tr("За последние 7 дней событий не было")}</p>}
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
        <h3>{tr("Вакансии по профилю")}</h3>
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
          <small>{list ? tr("Совпадений пока нет") : tr("Загрузка…")}</small>
        )}
      </div>
      {list && (
        <div className="panel insights">
          <h3>
            <a href="#inbox">{tr("✦ Подбор по профилю")}</a>
          </h3>
          {list.stats.total ? (
            <p>
              {tr("Под фильтры профиля подходит")} {list.matched_total} {tr("из")}{" "}
              {list.stats.total} {tr("сохранённых вакансий.")}
            </p>
          ) : (
            <p>
              {tr("Укажите целевые должности в настройках профиля и запустите поиск вакансий.")}
            </p>
          )}
        </div>
      )}
    </section>
  );
}

export function Pipeline({ list, open, offset, setOffset, showStatus }) {
  if (!list) return <p>{tr("Загрузка…")}</p>;
  const archived = list.jobs.filter((job) => job.status === "archived");
  return (
    <section>
      {(offset > 0 || list.next_offset != null) && (
        <div className="actions">
          <Button
            disabled={!offset}
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
          >
            {tr("Назад")}
          </Button>
          <span>
            {Math.min(offset + 1, list.total)}–{offset + list.jobs.length} {tr("из")}{" "}
            {list.total}
          </span>
          <Button
            disabled={list.next_offset == null}
            onClick={() =>
              setOffset(list.next_offset, list.next_cursor, list.page_cursor)
            }
          >
            {tr("Дальше")}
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
                  {tr("Все вакансии ↗")}
                </Button>
              </div>
            );
          })}
      </div>
      {archived.length > 0 && (
        <details className="archive">
          <summary>{tr("Архив ·")} {archived.length}</summary>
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
