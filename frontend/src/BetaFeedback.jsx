import React, { useState } from "react";
import { currentLanguage } from "./locale";
import { isDesktop } from "./Desktop";
import { readOnly } from "./studio";

const steps = {
  install: ["Установка", "Installation"], launch: ["Запуск", "Launch"],
  navigation: ["Навигация", "Navigation"], search: ["Поиск", "Search"],
  draft: ["Черновик", "Draft"], restart: ["Перезапуск", "Restart"],
  recovery: ["Восстановление", "Recovery"], uninstall: ["Удаление", "Uninstall"],
};
const outcomes = {
  passed: ["Работает", "Passed"], failed: ["Ошибка", "Failed"],
  blocked: ["Не удалось проверить", "Blocked"], skipped: ["Пропущено", "Skipped"],
};
const allowed = new Map([["Python", "python"], ["Драйвер Playwright", "driver"], ["Career-Ops", "scoring"]]);

import { version } from "../../desktop/tauri.conf.json";

const betaVersion = version.includes("-beta.") ? version : "0.1.0-beta.1";

export default function BetaFeedback() {
  const en = currentLanguage() === "en";
  const t = (ru, english) => en ? english : ru;
  const [bug, setBug] = useState(false);
  const [answers, answer] = useState({});
  const [step, choose] = useState("launch");
  const [issue, classify] = useState("error");
  const [diag, setDiag] = useState(null);
  const [status, say] = useState("");
  const [confirmed, confirm] = useState(false);
  const count = Object.keys(answers).length;
  const report = bug
    ? { format: 1, type: "bug", step, issue, ...(diag && { diagnostics: diag }) }
    : { format: 1, version: betaVersion, checks: answers };
  const ready = bug || (confirmed && count === Object.keys(steps).length);
  const text = JSON.stringify(report, null, 2);
  async function inspect() {
    say("loading");
    try {
      const { checks } = await readOnly("desktop/diagnostics");
      const safe = checks.filter(([name, ok]) => allowed.has(name) && typeof ok === "boolean")
        .map(([name, ok]) => [allowed.get(name), ok]);
      if (!safe.length) throw Error();
      setDiag(Object.fromEntries(safe));
      say("");
    } catch { say("error"); }
  }
  async function copy() {
    try { await navigator.clipboard.writeText(text); say("copied"); }
    catch { say("manual"); }
  }
  const options = obj => Object.entries(obj).map(([id, label]) =>
    <option value={id} key={id}>{t(...label)}</option>);
  return <details className="panel beta-feedback" onChange={() => say("")}>
    <summary>{t("Обратная связь и ошибки", "Feedback and bug reports")}</summary>
    <p>{t("Отчёт виден только вам. Проверьте его и передайте организатору лично.",
      "Only you can see this report. Review it and share it privately with the organizer.")}</p>
    <button type="button" disabled={status === "loading"} onClick={() => {setBug(!bug); setDiag(null); say("");}}>
      {bug ? t("Вернуться к анкете", "Back to checklist") : t("Сообщить об ошибке", "Report a bug")}
    </button>
    {bug ? <>
      <label>{t("Где возникла проблема?", "Where did it happen?")}
        <select value={step} onChange={e => choose(e.target.value)}>{options(steps)}</select>
      </label>
      <label>{t("Что произошло?", "What happened?")}
        <select value={issue} onChange={e => classify(e.target.value)}>
          {options({error:["Ошибка","Error"], crash:["Вылет","Crash"], freeze:["Зависание","Freeze"],
            layout:["Проблема интерфейса","Layout issue"], data:["Пропали данные","Missing data"]})}
        </select>
      </label>
      {isDesktop && <button type="button" disabled={status === "loading"}
        onClick={() => diag ? setDiag(null) : inspect()}>
        {diag ? t("Убрать диагностику","Remove diagnostics") :
          t("Добавить статусы Python, Playwright и Career-Ops","Include Python, Playwright and Career-Ops status")}
      </button>}
    </> : <>
      <h3>{t("Закрытая бета", "Closed beta")} · {count}/8</h3>
      <label><input type="checkbox" checked={confirmed} onChange={e => confirm(e.target.checked)}/>
        {t("Я тестирую установщик","I am testing installer")} {betaVersion}</label>
      <div className="beta-steps">{Object.entries(steps).map(([key,label]) =>
        <label key={key}>{t(...label)}
          <select value={answers[key] || ""} onChange={e => answer({...answers,[key]:e.target.value})}>
            <option disabled value="">{t("Выберите результат","Choose outcome")}</option>{options(outcomes)}
          </select>
        </label>)}</div>
      <p>{t("Для проверки удаления используйте отдельную анкету из комплекта участника.",
        "Use the separate participant form to record uninstall results.")}</p>
    </>}
    {ready && <>
      <textarea aria-label={t("Предпросмотр JSON","JSON preview")} readOnly value={text} rows={8}/>
      <button type="button" disabled={status === "loading"} onClick={copy}>{t("Копировать JSON","Copy JSON")}</button>
    </>}
    <span role="status">{status && t(...{
      loading:["Проверяю…","Checking…"], error:["Диагностика недоступна","Diagnostics unavailable"],
      copied:["Скопировано","Copied"], manual:["Скопируйте текст вручную","Copy the preview manually"],
    }[status])}</span>
  </details>;
}
