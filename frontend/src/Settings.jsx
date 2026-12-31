import LetterStyle from "./LetterStyle";
import McpSetup from "./McpSetup";
import { tr } from "./locale";
import Connections from "./Connections";
import { PdfPicker, isDesktop } from "./Desktop";
import { managed } from "./studio";
import React, { useState } from "react";
import { Button, Field } from "./ui";
import LinkedInJobs from "./LinkedInJobs";
import { post } from "./studio";
const labels = {
  get first_name() { return tr("Имя"); },
  get last_name() { return tr("Фамилия"); },
  email: "Email",
  get phone() { return tr("Телефон с кодом страны"); },
  get city() { return tr("Город"); },
  get country() { return tr("Страна"); },
  github: "GitHub",
  get linkedin() { return tr("LinkedIn (если есть)"); },
  get notice() { return tr("Срок выхода"); },
  get cv_path() { return tr("Полный путь к CV (PDF)"); },
  get salary_expectation() { return tr("Ожидания по зарплате"); },
  get hybrid_availability() { return tr("Доступность для гибридной работы"); },
};
export default function Settings({ state, act, busy, collect, active, owner, initial }) {
  const [personEdits, setPerson] = useState({}),
    [configEdits, setCfg] = useState({});
  const person = { ...state.applicant, ...personEdits };
  const cfg = { ...state.settings, ...configEdits };
  const [answers, setAnswers] = useState(null),
    [key, setKey] = useState("");
  const [sourceEdits, setSources] = useState(null);
  const sources = sourceEdits ?? cfg.sources
    .map(s => (s.enabled === false ? "# " : "") + s.name + " | " + s.url)
    .join("\n");
  const field = (k) => ({
    value: cfg[k],
    onChange: (e) => setCfg({ ...configEdits, [k]: e.target.value }),
  });
  const byUrl = new Map();
  for (const raw of sources.split("\n")) {
    const url = raw.split("|")[1]?.trim();
    if (url) byUrl.set(url, (byUrl.get(url) || 0) | (raw.trimStart().startsWith("# ") ? 1 : 2));
  }
  function saveSettings() {
    return act(() => {
      const changes = { ...configEdits };
      if (sourceEdits !== null) changes.sources = sources
        .split("\n")
        .filter((s) => s.trim())
        .map((raw) => {
          const enabled = !raw.trimStart().startsWith("# ");
          const line = enabled ? raw : raw.trimStart().slice(2);
          const i = line.indexOf("|");
          if (i < 1) throw Error(tr("Введите источник в формате «название | URL»"));
          return {
            name: line.slice(0, i).trim(),
            url: line.slice(i + 1).trim(),
            enabled,
          };
        });
      return post("settings", changes).then(() => {
        setCfg({});
        setSources(null);
      });
    }, tr("Настройки сохранены"));
  }
  return (
    <section className="section settings">
      {isDesktop && active && <Connections key={owner} owner={owner} primary={state.settings.provider}
        busy={busy} initial={initial} activate={async provider => {
          if (await act(()=>post("settings", {provider}), tr("Настройки сохранены"))) {
            setCfg(old => { const next = {...old}; delete next.provider; return next; });
          }
        }}/>}
      {!managed && !isDesktop && <McpSetup/>}
      <div className="panel">
        <h2>{tr("Данные для отклика")}</h2>
        <div className="row">
          {Object.entries(labels).filter(([k]) => !managed || k !== "cv_path").map(([k, label]) => (
            <Field key={k} label={label}>
              <input
                value={person[k] || ""}
                onChange={(e) => setPerson({ ...personEdits, [k]: e.target.value })}
              />
            </Field>
          ))}
        </div>
        <PdfPicker onChoose={path => setPerson(prev => ({ ...prev, cv_path: path }))} />
        <Field label={tr("Подтверждённые ответы (JSON: текст поля → ответ)")}>
          <textarea
            rows="4"
            value={answers ?? JSON.stringify(person.answers || {}, null, 2)}
            onChange={(e) => setAnswers(e.target.value)}
          />
        </Field>
        <Button
          disabled={busy}
          onClick={() =>
            act(
              () =>
                post("applicant", {
                  ...personEdits,
                  ...(answers === null ? {} : { answers: JSON.parse(answers || "{}") }),
                }).then(() => {
                  setPerson({});
                  setAnswers(null);
                }),
              tr("Данные сохранены"),
            )
          }
        >
          {tr("Сохранить данные для отклика")}
        </Button>
      </div>
      <div className="panel">
        <h2>{tr("Твой профиль")}</h2>
        <LetterStyle value={cfg} onChange={v => setCfg(prev => ({ ...prev, ...v }))} />
        <Field label={tr("Целевые должности для Career-Ops (через запятую)")}>
          <input placeholder="Python Developer, ML Engineer" {...field("prescore_roles")} />
        </Field>
        <Field label={tr("Минимальная годовая зарплата для Career-Ops (PLN, необязательно)")}>
          <input type="number" min="1" step="1" {...field("prescore_annual_pln")} />
        </Field>
        <Field label={tr("Подтверждённый опыт для генерации писем")}>
          <textarea rows="9" {...field("profile")} />
        </Field>
      </div>
      <div className="panel">
        <h2>{tr("Генерация писем")}</h2>
        <div className="row">
          <Field label={tr("Основной провайдер")}>
            <select {...field("provider")}>
              <option value="infercom">Infercom</option>
              <option value="gemini">Gemini</option>
            </select>
          </Field>
          <Field label={tr("Лимит вакансий на источник / писем за запуск")}>
            <input type="number" min="1" max="200" {...field("limit")} />
          </Field>
        </div>
        <label className="check">
          <input
            type="checkbox"
            checked={cfg.fallback}
            onChange={(e) => setCfg({ ...configEdits, fallback: e.target.checked })}
          />
          {tr("Переключаться на второго провайдера при ошибке")}
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={cfg.prescore_filter}
            onChange={(e) => setCfg({ ...configEdits, prescore_filter: e.target.checked })}
          />
          {tr("Пропускать слабые совпадения Career-Ops при массовой подготовке писем")}
        </label>
        {cfg.prescore_filter && <Field label={tr("Если Career-Ops недоступен или профиль неполный")}>
          <select value={cfg.prescore_failure || "continue"}
            onChange={e=>setCfg({...configEdits,prescore_failure:e.target.value})}>
            <option value="continue">{tr("Продолжить без фильтра — возможны лишние запросы AI")}</option>
            <option value="stop">{tr("Остановить генерацию")}</option>
            <option value="ask">{tr("Спросить меня · ожидать до 5 минут")}</option>
          </select>
        </Field>}
        {!managed && !isDesktop && <><p className="muted">{tr("Для отдельной вакансии письмо всегда можно подготовить через Parse plus.")}</p>
        <Field label={tr("Ключ Infercom")}>
          <input
            type="password"
            autoComplete="new-password"
            value={key}
            onChange={(e) => setKey(e.target.value)}
          />
        </Field>
        <Button
          disabled={busy || !key}
          onClick={() =>
            act(async () => {
              await post("key", { key });
              setKey("");
            }, tr("Ключ сохранён в системном хранилище"))
          }
        >
          {tr("Сохранить ключ")}
        </Button></>}
      </div>
      <div className="panel">
        <h2>{tr("Источники и фильтры")}</h2>
        <Field label={tr("Ключевые слова через запятую")}>
          <input {...field("keywords")} />
        </Field>
        <Field label={tr("Исключить из заголовков")}>
          <input {...field("exclude")} />
        </Field>
      </div>
      {!managed && <details className="panel adaptive">
        <summary>{tr("Дополнительно · источники поиска")}</summary>
        {[...byUrl.values()].includes(3) && <p role="status">{tr("У ссылки есть включённая и отключённая копии. Используется включённая.")}</p>}
        <Field label={tr("Источники: название | HTTPS-ссылка («# » в начале отключает источник)")}>
          <textarea
            rows="8"
            disabled={managed} value={sources}
            onChange={(e) => setSources(e.target.value)}
          />
        </Field>
      </details>}
      {!managed && <LinkedInJobs cfg={cfg} setCfg={setCfg} act={act} busy={busy} />}
      <Button className="primary" disabled={busy} onClick={saveSettings}>
        {tr("Сохранить настройки")}
      </Button>
      <Button
        disabled={busy || state.run.running}
        onClick={() => collect(false)}
      >
        {tr("Только собрать, без AI")}
      </Button>
      {!managed && state.search.owner === 1 && <Button disabled={busy || state.run.running} onClick={() => collect(true)}>
        {tr("Собрать и подготовить письма по профилю")}
      </Button>}
    </section>
  );
}
