import { tr } from "./locale";
import { PdfPicker } from "./Desktop";
import React, { useState } from "react";
import { Button, Field, workplace, statuses } from "./ui";
import Prescore, { signalLabels } from "./Prescore";
import { PAGE_SIZE } from "./studio";

export function Discovery({ state, workspace, open, openCv }) {
  const { filters, setFilters, offset, setOffset } = workspace;
  const { list } = state;
  const [index, setIndex] = useState(0);
  const position = Math.min(index, Math.max(0, (list?.jobs.length || 0) - 1));
  const job = list?.jobs[position];
  function filter(changes) {
    setIndex(0);
    setFilters({ ...filters, ...changes });
  }
  function move(delta) {
    const next = position + delta;
    if (next >= list.jobs.length) {
      setOffset(list.next_offset, list.next_cursor, list.page_cursor);
      setIndex(0);
    } else if (next < 0) {
      setOffset(Math.max(0, offset - PAGE_SIZE));
      setIndex(PAGE_SIZE - 1);
    } else setIndex(next);
  }
  return (
    <section className="discovery">
      <input
        type="search"
        aria-label={tr("Поиск по вакансиям")}
        placeholder={tr("⌕  Компания, должность, источник…")}
        value={filters.query}
        onChange={(e) => filter({ query: e.target.value })}
      />
      <div className="split filter-strip">
        <div className="tags">
          <Button
            aria-pressed={filters.scope === "matches"}
            onClick={() =>
              filter({ scope: filters.scope === "matches" ? "all" : "matches" })
            }
          >
            {tr("По профилю")} {filters.scope === "matches" && "×"}
          </Button>
          {[
            ["days", "7", tr("За неделю")],
            ["status", "new", tr("Новые")],
          ].map(([key, value, label]) => (
            <Button
              key={key}
              aria-pressed={filters[key] === value}
              onClick={() => filter({ [key]: filters[key] ? "" : value })}
            >
              {label} {filters[key] && "×"}
            </Button>
          ))}
        </div>
        {job && (
          <div className="split discovery-nav">
            <Button disabled={!position && !offset} onClick={() => move(-1)}>
              {tr("← Назад")}
            </Button>
            <small>
              {offset + position + 1} {tr("из")} {list.total}
            </small>
            <Button onClick={() => open(job.id)}>{tr("Открыть вакансию ↗")}</Button>
          </div>
        )}
      </div>
      {!job ? (
        <p>{list ? tr("Вакансий по этим фильтрам нет.") : tr("Загрузка…")}</p>
      ) : (
        <article className="panel">
          <Prescore
            key={job.id}
            jobId={job.id}
            owner={state.search.owner}
            render={({ result, pending, error, refresh }) => (
              <>
                <div className="split">
                  <div>
                    <h2>{job.title}</h2>
                    <p>
                      {job.company || job.source}
                      <br />
                      {workplace(job)}
                    </p>
                  </div>
                  <div className={"num " + (!result ? "muted" : result.score >= 3 ? "green" : "warning")}>
                    {result ? result.score + "/5" : "…"}
                    <small>Career-Ops</small>
                  </div>
                </div>
                <div className="tags">
                  <span>{statuses[job.status] || job.status}</span>
                  <span>{job.source}</span>
                </div>
                <hr />
                <h3>{tr("Как вакансия соответствует профилю")}</h3>
                {pending && <p>{tr("Оцениваю совпадение…")}</p>}
                {error && <p role="alert">{error}</p>}
                {result && Object.entries(result.signals).map(([key, signal]) => {
                  const caution = signal.unknown || signal.score < 3;
                  return (
                    <details key={key} className={caution ? "warning" : "green"}>
                      <summary>
                        {caution ? "! " : "✓ "}{signalLabels[key] || key}
                        {" · "}{signal.unknown ? tr("мало данных") : signal.score + " " + tr("из 5")}
                      </summary>
                      <p>{signal.evidence}</p>
                    </details>
                  );
                })}
                <hr />
                <div className="actions">
                  <Button
                    disabled={
                      position + 1 === list.jobs.length &&
                      list.next_offset == null
                    }
                    onClick={() => move(1)}
                  >
                    {tr("Пропустить")}
                  </Button>
                  <Button disabled={pending} onClick={refresh}>
                    {tr("Переоценить")}
                  </Button>
                  <Button className="primary" onClick={() => openCv(job.id)}>
                    {tr("Подготовить CV")}
                  </Button>
                </div>
              </>
            )}
          />
        </article>
      )}
    </section>
  );
}

export function Guide({ job, openCv, open }) {
  const [query, setQuery] = useState("");
  const actions = [
    [tr("Редактировать резюме"), () => openCv(job?.id || "")],
    [
      tr("Проверить совпадение с вакансией"),
      () => (job ? open(job.id) : (location.hash = "discovery")),
    ],
    [tr("Посмотреть отклики"), () => (location.hash = "pipeline")],
    [tr("Изучить компании"), () => (location.hash = "outreach/companies")],
  ].filter(([label]) =>
    label.toLowerCase().includes(query.trim().toLowerCase()),
  );
  return (
    <section className="panel narrow">
      <h3 className="orange">✦ CareerOS Assistant</h3>
      <small>{tr("Навигатор по рабочему пространству")}</small>
      <div className="field">{job ? job.title : tr("С чего начать поиск?")}</div>
      <p>
        {job
          ? [job.company, workplace(job)].filter(Boolean).join(" · ")
          : tr("Выберите вакансию в подборке, чтобы проверить требования и подготовить резюме.")}
      </p>
      <hr />
      <small>{tr("Доступные действия")}</small>
      {actions.map(([label, run]) => (
        <Button className="field" key={label} onClick={run}>
          {label} ↗
        </Button>
      ))}
      {!actions.length && <p>{tr("Нет подходящих действий.")}</p>}
      <input
        className="field"
        aria-label={tr("Найти действие")}
        placeholder={tr("Найти действие…")}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
    </section>
  );
}

export function Setup({ action, busy }) {
  const [step, setStep] = useState(0);
  const [form, set] = useState({
    name: "",
    keywords: "",
    prescore_roles: "",
    profile: "",
    cv_path: "",
    office_cities: "",
    hybrid_cities: "",
    prescore_annual_pln: "",
    remote: true,
    hybrid: false,
    office: false,
    unknown: true,
    days: 14,
    size: 30,
  });
  const titles = [
    tr("Новый профиль"),
    tr("Какую работу вы ищете?"),
    tr("Ваш опыт"),
    tr("Настройки подборки"),
    tr("Проверьте профиль"),
  ];
  function field(key, label, props = {}) {
    return (
      <Field label={label}>
        <input
          className="field"
          {...props}
          value={form[key]}
          onChange={(e) => set({ ...form, [key]: e.target.value })}
        />
      </Field>
    );
  }
  const modes = { remote: tr("Удалённо"), hybrid: tr("Гибрид"), office: tr("В офисе") };
  async function submit(e) {
    e.preventDefault();
    if (step < 4) return setStep(step + 1);
    const config = {
      ...form,
      size: Number(form.size),
      days: Number(form.days),
      name: form.name.trim(),
    };
    if (await action("profile", { config, create: true }))
      location.hash = "overview";
  }
  return (
    <form className="panel narrow" onSubmit={submit}>
      <div className="split">
        <small>{tr("ПЕРВЫЕ ШАГИ")}</small>
        <small>{tr("Шаг")} {step + 1} {tr("из 5")}</small>
      </div>
      <div className="meter">
        <i style={{ width: (step + 1) * 20 + "%" }} />
      </div>
      <h2>{titles[step]}</h2>
      <div key={step}>
        {step === 0 &&
          field("name", tr("Название профиля"), {
            required: true,
            pattern: ".*\\S.*",
          })}
        {step === 1 && (
          <>
            <p>{tr("Настроим подборку с учётом ваших целей.")}</p>
            {field("prescore_roles", tr("Желаемая должность"), { required: true })}
            <small>{tr("Предпочитаемый формат")}</small>
            <div className="actions">
              {Object.entries(modes).map(([key, label]) => (
                <Button
                  key={key}
                  className={form[key] ? "primary" : ""}
                  aria-pressed={form[key]}
                  onClick={() => set({ ...form, [key]: !form[key] })}
                >
                  {label}
                </Button>
              ))}
            </div>
            {form.office && field("office_cities", tr("Города для офиса"))}
            {form.hybrid &&
              field("hybrid_cities", tr("Города для гибридной работы"))}
          </>
        )}
        {step === 2 && (
          <>
            <Field label={tr("Подтверждённый опыт")}>
              <textarea
                className="field"
                rows={5}
                value={form.profile}
                onChange={(e) => set({ ...form, profile: e.target.value })}
              />
            </Field>
            {field("cv_path", tr("Путь к PDF-резюме на компьютере"))}
            <PdfPicker onChoose={path => set(prev => ({ ...prev, cv_path: path }))} />
          </>
        )}
        {step === 3 && (
          <>
            {field("keywords", tr("Ключевые слова в заголовке через запятую"))}
            {field("size", tr("Вакансий в подборке"), {
              type: "number",
              min: 1,
              max: 100,
              required: true,
            })}
            {field("days", tr("Свежесть в днях"), {
              type: "number",
              min: 1,
              max: 90,
              required: true,
            })}
            {field("prescore_annual_pln", tr("Минимум PLN в год"), {
              type: "number",
              min: 0,
            })}
            <label className="check">
              <input
                type="checkbox"
                checked={form.unknown}
                onChange={(e) => set({ ...form, unknown: e.target.checked })}
              />
              {tr("Включать вакансии без данных о формате или городе")}
            </label>
          </>
        )}
        {step === 4 && (
          <p>
            {form.name} · {form.prescore_roles}
            <br />
            {Object.keys(modes)
              .filter((key) => form[key])
              .map((key) => modes[key])
              .join(" · ")}
            <br />
            {tr("Вакансий в подборке —")} {form.size}{tr(", за последние")} {form.days} {tr("дн.")}
          </p>
        )}
      </div>
      <div className="actions">
        {step > 0 && (
          <Button disabled={busy} onClick={() => setStep(step - 1)}>
            {tr("Назад")}
          </Button>
        )}
        <button
          className="primary"
          disabled={busy || !Object.keys(modes).some((key) => form[key])}
        >
          {step === 4 ? tr("Создать профиль") : tr("Продолжить →")}
        </button>
      </div>
    </form>
  );
}
