import React from "react";
import { Button, Icon, published, statuses, workplace } from "./ui";
import { managed, post } from "./studio";
import Recommendations from "./Recommendations";
import Prescore from "./Prescore";
export default function Inbox({
  state,
  openCv,
  selected,
  choose,
  edit,
  setEdit,
  filters,
  setFilters, offset, setOffset,
  act,
  busy,
}) {
  const list = state.list;
  const visible = list?.jobs || [];
  const selectFilter = (name) => ({
    value: filters[name],
    onChange: (e) => setFilters({ ...filters, [name]: e.target.value }),
  });
  const job = state.job;
  function importJob() {
    const url = window.prompt("Ссылка на вакансию");
    if (url?.trim()) act(() => post("import", { url: url.trim() }));
  }
  return (
    <section id="inbox" className="section">
      <div className="stats">
        {[
          ["briefcase", "Все вакансии", list?.stats.total ?? "…"],
          ["file", "Черновики", list?.stats.draft ?? "…"],
          ["check", "Проверено", list?.stats.reviewed ?? "…"],
        ].map(([icon, label, value]) => (
          <div className="stat" key={label}>
            <Icon name={icon} />
            <span className="muted">{label}</span>
            <strong>{value}</strong>
          </div>
        ))}
      </div>
      {state.search?.owner && <Recommendations key={state.search.owner} owner={state.search.owner} choose={choose} />}
      <div className="toolbar">
        <select aria-label="Область поиска" {...selectFilter("scope")}>
          <option value="matches">По профилю ({list?.matched_total ?? "…"})</option>
          <option value="all">Все сохранённые</option>
        </select>
        <input
          aria-label="Поиск"
          placeholder="Компания, должность, источник…"
          {...selectFilter("query")}
        />
        <select aria-label="Статус" {...selectFilter("status")}>
          <option value="">Все статусы</option>
          {Object.entries(statuses).map(([s, label]) => (
            <option key={s} value={s}>
              {label}
            </option>
          ))}
        </select>
        <select aria-label="Свежесть" {...selectFilter("days")}>
          <option value="">Сначала свежие</option>
          <option value="1">За 24 часа</option>
          <option value="7">За 7 дней</option>
        </select>
        {!managed && <Button icon="plus" onClick={importJob} disabled={busy}>
          Добавить ссылку
        </Button>}
      </div>
      <div className="workspace">
        <div className="list" aria-busy={!list}>
          {job && list && !visible.some(j => j.id === selected) && (
            <div className="panel" role="status">
              <strong>{job.title}</strong> · {statuses[job.status] || job.status}
              <div className="muted">Выбрана вне текущей страницы</div>
            </div>
          )}
          {list && (offset > 0 || list.next_offset !== null) && <nav aria-label="Страницы вакансий" className="actions">
            <Button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 20))}>Назад</Button>
            <span>{Math.min(offset + 1, list.total)}–{Math.min(offset + visible.length, list.total)} из {list.total}</span>
            <Button disabled={list.next_offset === null} onClick={() => setOffset(list.next_offset, list.next_cursor, list.page_cursor)}>Дальше</Button>
          </nav>}
          {visible.map((j) => (
            <button
              key={j.id}
              className={"job " + (j.id === selected ? "selected" : "")}
              aria-pressed={j.id === selected}
              onClick={() => choose(j.id)}
            >
              <span className="job-head">
                <span className="badge">{statuses[j.status] || j.status}</span>
                <Icon name="arrow" />
              </span>
              <span className="job-title">{j.title}</span>
              <span className="muted">{j.company || j.source}</span>
              <small className="muted">{published(j)}</small>
            </button>
          ))}
          {!visible.length && (
            <div className="panel empty">
              {!list ? "Загрузка списка…" : list.stats.total
                ? "Нет вакансий по этим фильтрам"
                : "Запусти сбор или добавь ссылку на вакансию."}
            </div>
          )}
        </div>
        <div className="panel detail">
          {job ? (
            <Detail key={job.id} job={job} {...{ state, edit, setEdit, act, busy, openCv }} />
          ) : (
            <div className="empty">
              <div className="empty-visual">
                <Icon name="briefcase" />
              </div>
              Выбери вакансию, чтобы открыть письмо.
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
function Detail({ job, state, edit, setEdit, act, busy, openCv }) {
  const draft = edit?.draft ?? job.draft ?? "",
    status = edit?.status ?? job.status;
  const [generating, setGenerating] = React.useState(false);
  const [failure, setFailure] = React.useState("");
  const attempt = state.attempt;
  async function generateLetter() {
    setGenerating(true);
    setFailure("");
    try {
      await post("job/generate", {id:job.id, revision:job.revision, owner:state.search.owner});
      setEdit(null);
    } catch (e) {
      setFailure(e.status===404 ? "Обнови сервер CareerOS через батник." : e.message);
      throw e;
    } finally { setGenerating(false); }
  }
  const change = (values) => setEdit({ draft, status, recovered:edit?.recovered, revision: edit?.revision ?? job.revision, ...values });
  const save = async (keepDraft = false) => {
    const saved = await post("job", { id: job.id, draft, status, revision: edit?.revision ?? job.revision });
    setEdit(keepDraft ? {draft,status,revision:saved.revision} : null);
  };
  return (
    <>
      <span className="job-source">{job.source}</span>
      <h2>{job.title}</h2>
      <p className="muted">
        {published(job)} · Найдено{" "}
        {new Date(job.created).toLocaleDateString("ru-RU")}
      </p>
      <a href={job.url} target="_blank" rel="noreferrer">
        Открыть вакансию ↗
      </a>
      <p className="muted">
        {[job.company, workplace(job)].filter(Boolean).join(" · ")}
      </p>
      <Button icon="file" onClick={() => openCv(job.id)}>CV под вакансию</Button>
      {!edit?.recovered && <Prescore key={state.search.owner + job.id} jobId={job.id} owner={state.search.owner} />}
      {state.search.owner === 1 && <>
      {job.error && <p>{job.error}</p>}
      {edit?.recovered && <p role="status">Черновик перенесён. Сверьте историю и сохраните письмо вручную перед откликом.</p>}
      {edit && edit.revision !== job.revision && <div role="alert">
        Версия на сервере изменилась. Скопируй черновик, если хочешь сохранить свой текст.
        <Button onClick={() => setEdit(null)}>Загрузить сохранённое письмо</Button>
      </div>}
      <div className="actions" style={{margin:"18px 0 10px"}}>
        <strong>Сопроводительное письмо</strong>
        {!managed && !job.draft && job.status==="new" && !draft.trim() && status===job.status && (!edit || edit.revision===job.revision) &&
          <Button icon="file" className="primary" disabled={busy}
            onClick={()=>act(generateLetter,"Черновик сохранён. Проверь письмо перед откликом.")}>
            {generating ? "Генерирую…" : "Сгенерировать письмо"}
          </Button>}
      </div>
      {failure && <p role="alert">{failure}</p>}
      <textarea
        placeholder={managed ? "Введите письмо" : "Введите письмо вручную или создайте его с AI"}
        aria-label="Черновик письма"
        value={draft}
        disabled={busy}
        onChange={(e) => { setFailure(""); change({ draft: e.target.value }); }}
      />
      <div className="actions">
        {!managed && <Button
          icon="send"
          className="primary"
          disabled={
            busy || edit?.recovered || !draft.trim() ||
            (attempt && !["failed","cancelled"].includes(attempt.state)) ||
            state.application.running ||
            job.status === "applied" ||
            status === "applied"
          }
          onClick={() =>
            act(async () => {
              await save(true);
              await post("apply", { id: job.id });
              setEdit(null);
            }, "Открываю форму отклика")
          }
        >
          Откликнуться
        </Button>}
        <Button
          icon="save"
          disabled={busy}
          onClick={() => act(save, "Сохранено")}
        >
          Сохранить
        </Button>
        <Button
          icon="copy"
          onClick={() =>
            act(() => navigator.clipboard.writeText(draft), "Скопировано")
          }
        >
          Копировать
        </Button>
        <select
          aria-label="Статус вакансии"
          disabled={busy}
          value={status}
          onChange={(e) => change({ status: e.target.value })}
        >
          {Object.entries(statuses).map(([s, label]) => (
            <option key={s} value={s}>
              {label}
            </option>
          ))}
        </select>
      </div>
      {attempt && (
        <>
          <p className="muted">
            {attempt.state} · {attempt.message}
          </p>
          {!state.application.running && attempt.next_action === "verify_submission" &&
            ["submitted", "not_sent"].map((result, i) => (
              <Button
                key={result}
                disabled={busy}
                onClick={() =>
                  act(() => post("apply/resolve", { id: job.id, attempt_id: attempt.attempt_id, result }))
                }
              >
                {i ? "Проверил — не отправлено" : "Проверил — отправлено"}
              </Button>
            ))}
        </>
      )}
      </>}
      {job.salary_history?.length > 0 && (
        <details>
          <summary>Зарплата · {job.salary_history[0].amount}</summary>
          {job.salary_history.map(({ amount, observed_at }, i) => (
            <p key={i}>{observed_at} UTC · {amount}</p>
          ))}
        </details>
      )}
      <details>
        <summary>Описание вакансии</summary>
        <pre>{job.description}</pre>
      </details>
    </>
  );
}
