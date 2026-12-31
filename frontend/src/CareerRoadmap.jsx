import React, { useState } from "react";
import { managed, post } from "./studio";

function exercise(skill, t) {
  switch (skill) {
    case "sql": case "postgresql":
      return t("Связи и агрегации. Создайте таблицы вакансий и компаний. Посчитайте вакансии по компаниям, включая компании без вакансий. Проверьте результат на пяти строках.",
        "Joins and aggregation. Create jobs and companies tables. Count jobs per company, including companies with none. Verify the result on five rows.");
    case "docker":
      return t("Образы и тома. Упакуйте локальный сервис в контейнер. Проверьте, что тестовые записи сохраняются после пересоздания контейнера.",
        "Images and volumes. Containerize a local service. Verify that sample records survive container recreation.");
    case "kubernetes":
      return t("Deployment и Service. Разверните две реплики в локальном кластере и проверьте восстановление после удаления одного тестового пода.",
        "Deployments and Services. Run two replicas locally and verify recovery after deleting a test pod.");
    case "redis":
      return t("Кэш и TTL. Закэшируйте результат поиска и проверьте обновление после истечения срока хранения.",
        "Caching and TTL. Cache a search result and test refresh after expiry.");
    case "kafka":
      return t("События и повторы. Передайте три тестовых события локальному потребителю. Повторите одно и проверьте отсутствие дубликатов.",
        "Events and retries. Send three sample events to a local consumer. Replay one and verify deduplication.");
    case "git":
      return t("Ветки и слияние. В учебном репозитории создайте конфликт, разрешите его и проверьте историю обеих веток.",
        "Branches and merges. Create and resolve a conflict in a practice repository. Inspect both branches in the history.");
    case "aws": case "azure":
      return t("Хранилище и доступ. На локальном эмуляторе сохраните файл и проверьте, что его можно прочитать только с нужными правами.",
        "Storage and access. Save a file using a local emulator. Verify that reading it requires the intended permissions.");
    case "pytorch":
      return t("Тензоры и проверка модели. Обучите линейную модель на синтетических числах и сравните ошибку с базовым прогнозом на отложенных данных.",
        "Tensors and validation. Train a linear model on synthetic numbers and compare held-out error against a baseline.");
    case "react": case "javascript": case "typescript":
      return t("Состояние и асинхронность. Сделайте список вакансий с поиском. Проверьте пустую выдачу и запоздалый ответ предыдущего запроса.",
        "State and async work. Build a searchable job list. Test empty results and a late response from an earlier query.");
    case "django": case "fastapi": case "node.js":
      return t("Маршруты и валидация. Создайте локальный API вакансий с фильтром по городу. Напишите проверки для корректных и ошибочных параметров.",
        "Routing and validation. Build a local jobs API with a city filter. Test valid and invalid parameters.");
    default:
      return t("Коллекции и обработка ошибок. На этом языке прочитайте JSON с вакансиями и сгруппируйте их по компании. Добавьте тесты на дубликаты и неполные записи.",
        "Collections and error handling. Use this language to group a JSON list of jobs by employer. Test duplicates and incomplete records.");
  }
}

export default function CareerRoadmap({data,options,owner,change,busy,t,name,choose,onSaving}) {
  const [completion,set] = useState(null);
  const [saving,lock] = useState(false);
  const [pending,uncertain] = useState(null);
  const unknown = pending?.source === data ? pending.skill : null;
  const [error,fail] = useState("");
  const done = completion?.source === data ? completion.values : data.completed;
  async function mark(skill, checked) {
    lock(true);
    onSaving(true);
    set({source:data, values:checked ? [...done,skill] : done.filter(s=>s!==skill)});
    fail("");
    try {
      const result = await post("review/practice", {owner, skill, done:checked});
      set({source:data, values:result.completed});
    } catch (e) {
      set({source:data, values:done});
      if (!e.status || e.status >= 500) uncertain({source:data,skill});
      else fail(e.message);
    } finally { lock(false); onSaving(false); }
  }
  const count = data.steps.filter(step=>done.includes(step.skill)).length;
  return <section className="career-plan">
    <h3>Career Roadmap</h3>
    <p>{t("Целевую должность и регион задайте в «Уточнить выборку». План основан на требованиях этих вакансий и подтверждённом опыте профиля.",
      "Set your target role and region in Refine sample. This plan uses the selected jobs and verified profile experience.")}</p>
    <fieldset disabled={busy || saving}>
      <label>{t("Цель обучения","Learning goal")}
        <select value={options.goal} onChange={e=>change({...options,goal:e.target.value})}>
          <option value="coverage">{t("Закрыть больше требований","Cover more requirements")}</option>
          <option value="demand">{t("Самые востребованные","Highest demand")}</option>
          <option value="short">{t("Сначала короткие задания","Short projects first")}</option>
        </select>
      </label>
      <label>{t("Часов в неделю","Hours per week")}
        <select value={options.hours} onChange={e=>change({...options,hours:Number(e.target.value)})}>
          {[2,5,8,10,15,20,30,40].map(n=><option key={n}>{n}</option>)}
        </select>
      </label>
      <label>{t("Начать с навыка","Start with")}
        <select value={data.choices.includes(options.first)?options.first:""} onChange={e=>change({...options,first:e.target.value})}>
          <option value="">{t("Автоматически","Automatic")}</option>
          {data.choices.map(s=><option key={s} value={s}>{name(s)}</option>)}
        </select>
      </label>
    </fieldset>
    {unknown && <p role="alert">{t("Сохранение не подтверждено. После восстановления связи обновите план, чтобы сверить прогресс.",
      "Save not confirmed. Refresh the plan after reconnecting to verify progress.")}</p>}
    {error && <p role="alert">{error}</p>}
    {data.unreadable && <p>{t("Не удалось прочитать PDF.","PDF could not be read.")}</p>}
    {!data.steps.length ? <p>{t("Нет неподтверждённых требований для плана. Попробуйте другую выборку.",
      "No unconfirmed requirements to plan for. Try another sample.")}</p> : <>
      <strong>{unknown ? "?" : count} / {data.steps.length} · {data.hours} {t("ч","h")} · {data.weeks} {t("нед.","weeks")}</strong>
      <progress value={unknown ? undefined : count} max={data.steps.length} aria-label={t("Прогресс практики","Practice progress")}/>
      {!!data.eligible && <p>{t("Вакансии со всеми распознанными обязательными навыками до и после освоения плана",
        "Jobs with all detected required skills before and after learning the plan")} · {data.before} → {data.after} / {data.eligible}</p>}
      <small>{t("Сроки рассчитаны для учебных заданий. Отметки сохраняются в профиле, не подтверждают опыт и не меняют CV. Прогноз не гарантирует трудоустройство.",
        "Estimates cover practice only. Checkmarks save progress without confirming experience or editing your CV. Projections do not guarantee employment.")}</small>
      {data.steps.map(step=><article key={step.skill}>
        <h4>{name(step.skill)} · {step.hours} {t("ч","h")} · {t("нед.","wk")} {step.start}{step.end!==step.start && "–"+step.end}</h4>
        <small>{t("Обязательно","Required")} {step.required} · {t("Желательно","Preferred")} {step.optional} · +{step.gain} {t("вак.","jobs")}</small>
        {step.cv && <p>{t("Уже упоминается в CV — проверьте свой опыт.","Already in your CV. Check your experience first.")}</p>}
        <p>{exercise(step.skill,t)}</p>
        {!managed && <label><input type="checkbox" ref={el=>{if(el) el.indeterminate=unknown===step.skill;}}
          checked={done.includes(step.skill)} disabled={busy || saving || !!unknown}
          onChange={e=>mark(step.skill,e.target.checked)}/> {t("Практика выполнена","Practice complete")} · {name(step.skill)}</label>}
        <details><summary>{t("Примеры вакансий","Example jobs")}</summary>
          {step.examples.map(j=><button type="button" className="job" key={j.id} onClick={()=>choose(j.id)}>{j.title || t("Без названия","Untitled")}</button>)}
        </details>
      </article>)}
    </>}
  </section>;
}
