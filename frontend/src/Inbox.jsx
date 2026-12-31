import JobHistory from "./JobHistory";
import { previewLetter } from "./studio";
import LetterStyle from "./LetterStyle";
import { tr, dateLocale } from "./locale";
import React from "react";
import { Button, Icon, published, statuses, workplace } from "./ui";
import { managed, post } from "./studio";
import CareerIntelligence from "./CareerIntelligence";
import AdaptiveScoring from "./AdaptiveScoring";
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
    const url = window.prompt(tr("Ссылка на вакансию"));
    if (url?.trim()) act(() => post("import", { url: url.trim() }));
  }
  return (
    <section id="inbox" className="section">
      <div className="stats">
        {[
          ["briefcase", tr("Все вакансии"), list?.stats.total ?? "…"],
          ["file", tr("Черновики"), list?.stats.draft ?? "…"],
          ["check", tr("Проверено"), list?.stats.reviewed ?? "…"],
        ].map(([icon, label, value]) => (
          <div className="stat" key={label}>
            <Icon name={icon} />
            <span className="muted">{label}</span>
            <strong>{value}</strong>
          </div>
        ))}
      </div>
      {state.search?.owner && <CareerIntelligence choose={choose} key={"market-" + state.search.owner} owner={state.search.owner} />}
      {state.search?.owner && <AdaptiveScoring key={state.search.owner} owner={state.search.owner} choose={choose} />}
      {state.search?.owner && <Recommendations key={state.search.owner} owner={state.search.owner} choose={choose} />}
      <div className="toolbar">
        <select aria-label={tr("Область поиска")} {...selectFilter("scope")}>
          <option value="matches">{tr("По профилю (")}{list?.matched_total ?? "…"})</option>
          <option value="all">{tr("Все сохранённые")}</option>
        </select>
        <input
          aria-label={tr("Поиск")}
          placeholder={tr("Компания, должность, источник…")}
          {...selectFilter("query")}
        />
        <select aria-label={tr("Статус")} {...selectFilter("status")}>
          <option value="">{tr("Все статусы")}</option>
          {Object.entries(statuses).map(([s, label]) => (
            <option key={s} value={s}>
              {label}
            </option>
          ))}
        </select>
        <select aria-label={tr("Свежесть")} {...selectFilter("days")}>
          <option value="">{tr("Сначала свежие")}</option>
          <option value="1">{tr("За 24 часа")}</option>
          <option value="7">{tr("За 7 дней")}</option>
        </select>
        {!managed && <Button icon="plus" onClick={importJob} disabled={busy}>
          {tr("Добавить ссылку")}
        </Button>}
      </div>
      <div className="workspace">
        <div className="list" aria-busy={!list}>
          {job && list && !visible.some(j => j.id === selected) && (
            <div className="panel" role="status">
              <strong>{job.title}</strong> · {statuses[job.status] || job.status}
              <div className="muted">{tr("Выбрана вне текущей страницы")}</div>
            </div>
          )}
          {list && (offset > 0 || list.next_offset !== null) && <nav aria-label={tr("Страницы вакансий")} className="actions">
            <Button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 20))}>{tr("Назад")}</Button>
            <span>{Math.min(offset + 1, list.total)}–{Math.min(offset + visible.length, list.total)} {tr("из")} {list.total}</span>
            <Button disabled={list.next_offset === null} onClick={() => setOffset(list.next_offset, list.next_cursor, list.page_cursor)}>{tr("Дальше")}</Button>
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
              {!list ? tr("Загрузка списка…") : list.stats.total
                ? tr("Нет вакансий по этим фильтрам")
                : tr("Запусти сбор или добавь ссылку на вакансию.")}
            </div>
          )}
        </div>
        <div className="panel detail">
          {job ? (
            <Detail key={state.search.owner + ":" + job.id} job={job} {...{ state, edit, setEdit, act, busy, openCv }} />
          ) : (
            <div className="empty">
              <div className="empty-visual">
                <Icon name="briefcase" />
              </div>
              {tr("Выбери вакансию, чтобы открыть письмо.")}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
function SentGmail({job, act, busy}) {
  const [message, setMessage] = React.useState("");
  const [recipient, setRecipient] = React.useState("");
  return <details>
    <summary>{tr("Уже отправили через Gmail?")}</summary>
    <p>{tr("Укажите ID отдельного отправленного сообщения из Gmail API или MCP. ID цепочки и заголовок Message-ID не подходят.")}</p>
    <label>{tr("ID сообщения Gmail")}<input value={message} onChange={e => setMessage(e.target.value)} /></label>
    <label>{tr("Email получателя")}<input type="email" value={recipient} onChange={e => setRecipient(e.target.value)} /></label>
    <Button disabled={busy || !message.trim() || !recipient.trim()} onClick={() => {
      if (!window.confirm([job.company, job.title, recipient, tr("Привязать отправленное письмо? Новое письмо не отправится.")].join("\n"))) return;
      act(() => post("apply/gmail", {owner: 1, job_id: job.id, message_id: message.trim(),
        recipient: recipient.trim(), confirmed: true}), tr("Отправка через Gmail проверена"));
    }}>{tr("Проверить и привязать")}</Button>
  </details>;
}

function Detail({ job, state, edit, setEdit, act, busy, openCv }) {
  const draft = edit?.draft ?? job.draft ?? "",
    status = edit?.status ?? job.status;
  const [style, setStyle] = React.useState({});
  const [generating, setGenerating] = React.useState(false);
  const [failure, setFailure] = React.useState("");
  const attempt = state.attempt;
  const controller = React.useRef(null);
  const [preview, setPreview] = React.useState(null);
  React.useEffect(() => () => controller.current?.abort(), []);
  function discard() {
    controller.current?.abort();
    controller.current = null;
    setPreview(null);
    setGenerating(false);
  }
  async function generateLetter() {
    const run = new AbortController();
    controller.current = run;
    const original = {draft, status, revision:job.revision};
    const display = text => {
      if (!run.signal.aborted) setPreview({...original, text});
    };
    setGenerating(true);
    setFailure("");
    display("");
    try {
      const text = await previewLetter({id:job.id, revision:job.revision, owner:state.search.owner, ...style},
        run.signal, display);
      display(text);
    } catch (e) {
      if (!run.signal.aborted) {
        setPreview(null);
        setFailure(e.status ? e.message : tr("Поток прерван. Исходный текст сохранён."));
      }
    } finally {
      if (!run.signal.aborted) {
        controller.current = null;
        setGenerating(false);
      }
    }
  }
  const changed = preview && (preview.draft !== draft || preview.revision !== job.revision || preview.status !== status);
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
        {published(job)} {tr("· Найдено")}{" "}
        {new Date(job.created).toLocaleDateString(dateLocale())}
      </p>
      <a href={job.url} target="_blank" rel="noreferrer">
        {tr("Открыть вакансию ↗")}
      </a>
      <p className="muted">
        {[job.company, workplace(job)].filter(Boolean).join(" · ")}
      </p>
      <Button icon="file" onClick={() => openCv(job.id)}>{tr("CV под вакансию")}</Button>
      {!managed && <JobHistory owner={state.search.owner} job={job} attempt={attempt} />}
      {!edit?.recovered && <Prescore key={state.search.owner + job.id} jobId={job.id} owner={state.search.owner} />}
      {state.search.owner === 1 && <>
      {job.error && <p>{job.error}</p>}
      {edit?.recovered && <p role="status">{tr("Черновик перенесён. Сверьте историю и сохраните письмо вручную перед откликом.")}</p>}
      {edit && edit.revision !== job.revision && <div role="alert">
        {tr("Версия на сервере изменилась. Скопируй черновик, если хочешь сохранить свой текст.")}
        <Button onClick={() => setEdit(null)}>{tr("Загрузить сохранённое письмо")}</Button>
      </div>}
      <div className="actions" style={{margin:"18px 0 10px"}}>
        <strong>{tr("Сопроводительное письмо")}</strong>
        {!managed && !preview && !attempt && ["new","draft"].includes(job.status) && status===job.status && (!edit || edit.revision===job.revision) &&
          <><LetterStyle value={style} onChange={setStyle} profile={state.settings?.letter_style || "concise"} disabled={busy} />
          <Button icon="file" className="primary" disabled={busy || (style.letter_style === "custom" && !style.letter_custom?.trim())}
            onClick={generateLetter}>
            {generating ? tr("Генерирую…") : tr("Сгенерировать письмо")}
          </Button></>}
      </div>
      {preview && <section className="draft-preview" aria-busy={generating}>
        <strong>{generating ? tr("Генерирую…") : tr("Предпросмотр письма")}</strong>
        <p>{preview.text}</p>
        {changed && <p role="status">{tr("Текст изменился. Скопируйте нужные фрагменты вручную.")}</p>}
        <div className="actions">
          {!generating && <Button disabled={busy || changed} onClick={() => {
            change({draft:preview.text, status:"draft"});
            discard();
          }}>{tr("Использовать текст")}</Button>}
          <Button onClick={discard}>{generating ? tr("Остановить генерацию") : tr("Оставить исходный текст")}</Button>
        </div>
      </section>}
      {failure && <p role="alert">{failure}</p>}
      <textarea
        placeholder={managed ? tr("Введите письмо") : tr("Введите письмо вручную или создайте его с AI")}
        aria-label={tr("Черновик письма")}
        value={draft}
        disabled={busy}
        onChange={(e) => { setFailure(""); change({ draft: e.target.value }); }}
      />
      <div className="actions">
        {!managed && <Button
          icon="send"
          className="primary"
          disabled={
            busy || !!preview || edit?.recovered || !draft.trim() ||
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
            }, tr("Открываю форму отклика"))
          }
        >
          {tr("Откликнуться")}
        </Button>}
        <Button
          icon="save"
          disabled={busy}
          onClick={() => act(save, tr("Сохранено"))}
        >
          {tr("Сохранить")}
        </Button>
        <Button
          icon="copy"
          onClick={() =>
            act(() => navigator.clipboard.writeText(draft), tr("Скопировано"))
          }
        >
          {tr("Копировать")}
        </Button>
        <select
          aria-label={tr("Статус вакансии")}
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
      {!managed && state.search.owner === 1 && !edit && job.status !== "applied" &&
        (!attempt || ["failed", "cancelled"].includes(attempt.state)) &&
        <SentGmail job={job} act={act} busy={busy} />}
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
                {i ? tr("Проверил — не отправлено") : tr("Проверил — отправлено")}
              </Button>
            ))}
        </>
      )}
      </>}
      {job.salary_history?.length > 0 && (
        <details>
          <summary>{job.salary_archived ? tr("Ранее указанная зарплата ·") : tr("Зарплата ·")} {job.salary_history[0].amount}</summary>
          {job.salary_history.map(({ amount, observed_at }, i) => (
            <p key={i}>{observed_at} UTC · {amount}</p>
          ))}
        </details>
      )}
      <details>
        <summary>{tr("Описание вакансии")}</summary>
        <pre>{job.description}</pre>
      </details>
    </>
  );
}
