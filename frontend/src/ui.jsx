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
  const modes = { office: "В офисе", hybrid: "Гибрид", remote: "Удалённо", office_remote: "Офис или удалённо" };
  let city = job.location;
  if (city?.startsWith("{") || city?.startsWith("[")) {
    try {
      const places = [JSON.parse(city)].flat();
      city = places.map(p => [p?.address?.addressLocality, p?.address?.addressCountry].filter(x => typeof x === "string").join(", ")).filter(Boolean).join(" / ");
    } catch { city = ""; }
  }
  return [city && city !== "See posting" ? city : "Город не указан", modes[job.work_mode] || "Формат не указан"].join(" · ");
}

export const statuses = {
  new: "Новое",
  draft: "Черновик",
  reviewed: "Проверено",
  applied: "Отправлено",
  archived: "Архив",
};
export function published(job) {
  if (!job.published_at) return "Дата публикации неизвестна";
  const d = new Date(job.published_at),
    age = Date.now() - d;
  return (
    (age >= 0 && age < 86400000 ? "Новое · " : "Опубликовано · ") +
    d.toLocaleDateString("ru-RU")
  );
}

export function Brand() {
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
    <b className="brand" onMouseEnter={turnCompass}>
      <img ref={icon} src={compass} width="37" height="37" alt="" />
      Career<span>OS</span>
    </b>
  );
}
