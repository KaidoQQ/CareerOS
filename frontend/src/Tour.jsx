import React, { useEffect, useRef, useState } from "react";
import { currentLanguage } from "./locale";

const steps = [
  ["settings/ai", "#connections .connection-tabs",
    ["Подключите сервисы", "Connect services"],
    ["Посмотрите вкладки AI, Gmail и MCP. Для знакомства с приложением ключи и доступ к почте не нужны.",
     "Explore AI, Gmail and MCP. You can try the workspace without keys or email access."]],
  ["inbox", ".search-profile",
    ["Настройте поиск", "Personalize your search"],
    ["Здесь выбирают профиль поиска и открывают резюме. Проверьте критерии до первого сбора вакансий.",
     "Select your search profile and open your CV here. Check your preferences before collecting jobs."]],
  ["discovery", ".discovery input[type=search]",
    ["Найдите подходящую роль", "Find a role"],
    ["Введите должность или компанию. Поиск работает по уже собранным вакансиям. Если список пуст, переходите дальше.",
     "Type a title or company to filter saved jobs. Continue if your list is empty."]],
  ["parseplus", ".parse-guide input",
    ["Добавьте ссылку", "Bring your own listing"],
    ["Сюда можно вставить ссылку на вакансию. Для знакомства достаточно найти поле. Отклик запускайте только после проверки.",
     "Paste a job URL here. Finding the field is enough for the tour. Review the listing before applying."]],
  ["pipeline", '[data-page="pipeline"]',
    ["Следите за откликами", "Track your applications"],
    ["Здесь видны этапы откликов. Вернуться к обучению можно из настроек в любое время.",
     "Track your applications by stage here. Replay this tour from Settings at any time."]],
];

export function initialTour(view) {
  if (!view) return -1;
  if (!Object.keys(view).length) return 0;
  return Number.isInteger(view.tour) && view.tour >= 0 && view.tour <= steps.length ? view.tour : -1;
}

export default function Tour({ step, change, page, navigate, tryDemo }) {
  const panel = useRef(null);
  const [explored, mark] = useState(false);
  const t = (ru, en) => currentLanguage() === "en" ? en : ru;
  const [route, selector, title, body] = steps[step - 1] || [];
  const here = route?.split("/")[0] === page;
  function go(index) {
    change(index);
    if (index > 0) navigate(steps[index - 1][0]);
  }
  useEffect(() => {
    mark(false);
    if (step < 0) return;
    if (step) panel.current?.scrollIntoView({block:"nearest"});
    if (!here) return;
    const target = document.querySelector(selector);
    if (!target) return;
    target.classList.add("tour-highlight");
    const used = () => mark(true);
    target.addEventListener("input", used);
    target.addEventListener("click", used);
    return () => {
      target.classList.remove("tour-highlight");
      target.removeEventListener("input", used);
      target.removeEventListener("click", used);
    };
  }, [step, here, selector]);

  if (step < 0) return null;
  return <section className="panel first-tour" ref={panel} aria-labelledby="tour-heading">
    <div aria-live="polite">
      <small>{step ? (explored ? "✓ " : "") + step + " / " + steps.length : "CareerOS"}</small>
      <h2 id="tour-heading">{step ? t(...title) : t("С чего начать?", "Where do I start?")}</h2>
      <p>{step ? t(...body) : t("Пройдите пять шагов в приложении. Обучение ничего не отправит и не запустит генерацию.",
        "Explore five steps in the app. The tour never submits applications or runs AI.")}</p>
    </div>
    <div className="actions">
      {!step && <button onClick={tryDemo}>{t("Попробовать CareerOS","Try CareerOS")}</button>}
      {step>0 && <button onClick={()=>go(step-1)}>{t("Назад","Back")}</button>}
      {step>0 && <button onClick={()=>{
        if (!here) return go(step);
        const el = document.querySelector(selector);
        el?.scrollIntoView({block:"center"});
        (el?.querySelector("button") || el)?.focus({preventScroll:true});
      }}>{t("Показать","Show me")}</button>}
      <button className="primary" onClick={()=>go(step===steps.length ? -1 : step+1)}>
        {!step ? t("Начать обучение","Start tour") : step===steps.length ? t("Завершить","Finish") : t("Дальше","Next")}
      </button>
      {step!==steps.length && <button onClick={()=>go(-1)}>{t("Пропустить","Skip tour")}</button>}
    </div>
  </section>;
}
