import { tr, dateLocale } from "./locale";
import compass from "../../desktop/icons/icon.png";
import React from "react";
export function Icon({ name }) {
  return (
    <svg className="icon" aria-hidden="true">
      <use href={"#i-" + name} />
    </svg>
  );
}
export function Button({ icon, children, ...props }) {
  return (
    <button type="button" {...props}>
      {icon && <Icon name={icon} />} {children}
    </button>
  );
}
export function Field({ label, children }) {
  return (
    <label>
      {label}
      {children}
    </label>
  );
}
export function workplace(job) {
  const modes = { office: tr("В офисе"), hybrid: tr("Гибрид"), remote: tr("Удалённо"), office_remote: tr("Офис или удалённо") };
  let city = job.location;
  if (city?.startsWith("{") || city?.startsWith("[")) {
    try {
      const places = [JSON.parse(city)].flat();
      city = places.map(p => [p?.address?.addressLocality, p?.address?.addressCountry].filter(x => typeof x === "string").join(", ")).filter(Boolean).join(" / ");
    } catch { city = ""; }
  }
  return [city && city !== "See posting" ? city : tr("Город не указан"), modes[job.work_mode] || tr("Формат не указан")].join(" · ");
}

export const statuses = {
  get new() { return tr("Новое"); },
  get draft() { return tr("Черновик"); },
  get reviewed() { return tr("Проверено"); },
  get applied() { return tr("Отправлено"); },
  get archived() { return tr("Архив"); },
};
export function published(job) {
  if (!job.published_at) return tr("Дата публикации неизвестна");
  const d = new Date(job.published_at),
    age = Date.now() - d;
  return (
    (age >= 0 && age < 86400000 ? tr("Новое ·") + " " : tr("Опубликовано ·") + " ") +
    d.toLocaleDateString(dateLocale())
  );
}

import { currentLanguage, setLanguage } from "./locale";

export function Brand() {
  const english = currentLanguage() === "en";
  const icon = React.useRef(null);
  const spin = React.useRef(null);

  function turnCompass() {
    if (!window.matchMedia("(hover: hover) and (prefers-reduced-motion: no-preference)").matches) return;
    if (spin.current?.playState === "running") return;
    spin.current = icon.current.animate(
      [{ transform: "rotate(0deg)" }, { transform: "rotate(360deg)" }],
      { duration: 1200, easing: "ease-in-out" },
    );
  }

  return (
    <div className="brand-row">
    <b className="brand" onMouseEnter={turnCompass}>
      <img ref={icon} src={compass} width="37" height="37" alt="" />
      Career<span>OS</span>
    </b>
    <button className="locale-toggle" type="button" lang={english ? "en" : "ru"}
      aria-label={english ? "Current language: English. Switch to Russian" : "Текущий язык — русский. Переключить на английский"}
      title={english ? "Switch to Russian" : "Переключить на английский"}
      onClick={() => setLanguage(english ? "ru" : "en")}>
      {english ? "EN" : "RU"}
    </button>
    </div>
  );
}
