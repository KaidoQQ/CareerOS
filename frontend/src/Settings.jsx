import { PdfPicker } from "./Desktop";
import { managed } from "./studio";
import React, { useState } from "react";
import { Button, Field } from "./ui";
import LinkedInJobs from "./LinkedInJobs";
import { post } from "./studio";
const labels = {
  first_name: "Имя",
  last_name: "Фамилия",
  email: "Email",
  phone: "Телефон с кодом страны",
  city: "Город",
  country: "Страна",
  github: "GitHub",
  linkedin: "LinkedIn (если есть)",
  notice: "Срок выхода",
  cv_path: "Полный путь к CV (PDF)",
  salary_expectation: "Ожидания по зарплате",
  hybrid_availability: "Доступность для гибридной работы",
};
export default function Settings({ state, act, busy, collect }) {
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
          if (i < 1) throw Error("Введите источник в формате «название | URL»");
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
    }, "Настройки сохранены");
  }
  return (
    <section className="section settings">
      <div className="panel">
        <h2>Данные для отклика</h2>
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
        <Field label="Подтверждённые ответы (JSON: текст поля → ответ)">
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
              "Данные сохранены",
            )
          }
        >
          Сохранить данные для отклика
        </Button>
      </div>
      <div className="panel">
        <h2>Твой профиль</h2>
        <Field label="Целевые должности для Career-Ops (через запятую)">
          <input placeholder="Python Developer, ML Engineer" {...field("prescore_roles")} />
        </Field>
        <Field label="Минимальная годовая зарплата для Career-Ops (PLN, необязательно)">
          <input type="number" min="1" step="1" {...field("prescore_annual_pln")} />
        </Field>
        <Field label="Подтверждённый опыт для генерации писем">
          <textarea rows="9" {...field("profile")} />
        </Field>
      </div>
      <div className="panel">
        <h2>Генерация писем</h2>
        <div className="row">
          <Field label="Основной провайдер">
            <select {...field("provider")}>
              <option value="infercom">Infercom</option>
              <option value="gemini">Gemini</option>
            </select>
          </Field>
          <Field label="Лимит вакансий на источник / писем за запуск">
            <input type="number" min="1" max="200" {...field("limit")} />
          </Field>
        </div>
        <label className="check">
          <input
            type="checkbox"
            checked={cfg.fallback}
            onChange={(e) => setCfg({ ...configEdits, fallback: e.target.checked })}
          />
          Переключаться на второго провайдера при ошибке
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={cfg.prescore_filter}
            onChange={(e) => setCfg({ ...configEdits, prescore_filter: e.target.checked })}
          />
          Пропускать слабые совпадения Career-Ops при массовой подготовке писем
        </label>
        {cfg.prescore_filter && <Field label="Если Career-Ops недоступен или профиль неполный">
          <select value={cfg.prescore_failure || "continue"}
            onChange={e=>setCfg({...configEdits,prescore_failure:e.target.value})}>
            <option value="continue">Продолжить без фильтра — возможны лишние запросы AI</option>
            <option value="stop">Остановить генерацию</option>
            <option value="ask">Спросить меня · ожидать до 5 минут</option>
          </select>
        </Field>}
        {!managed && <><p className="muted">Для отдельной вакансии письмо всегда можно подготовить через Parse plus.</p>
        <Field label="Ключ Infercom">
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
            }, "Ключ сохранён в системном хранилище")
          }
        >
          Сохранить ключ
        </Button></>}
      </div>
      <div className="panel">
        <h2>Источники и фильтры</h2>
        <Field label="Ключевые слова через запятую">
          <input {...field("keywords")} />
        </Field>
        <Field label="Исключить из заголовков">
          <input {...field("exclude")} />
        </Field>
        <Field label="Источники: название | HTTPS-ссылка («# » в начале отключает источник)">
          <textarea
            rows="8"
            disabled={managed} value={sources}
            onChange={(e) => setSources(e.target.value)}
          />
        </Field>
      </div>
      {!managed && <LinkedInJobs cfg={cfg} setCfg={setCfg} act={act} busy={busy} />}
      <Button className="primary" disabled={busy} onClick={saveSettings}>
        Сохранить настройки
      </Button>
      <Button
        disabled={busy || state.run.running}
        onClick={() => collect(false)}
      >
        Только собрать, без AI
      </Button>
      {!managed && state.search.owner === 1 && <Button disabled={busy || state.run.running} onClick={() => collect(true)}>
        Собрать и подготовить письма по профилю
      </Button>}
    </section>
  );
}
