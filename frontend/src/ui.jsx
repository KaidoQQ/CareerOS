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
  return (
    <b className="brand">
      <svg aria-hidden="true" width="37" height="37" viewBox="0 0 40 40">
        <path fill="var(--hot)" d="M1 3 17 10H23L39 3 34 26 20 38 6 26Z"/>
        <path fill="var(--pale)" d="M1 3 9 22 17 10ZM39 3 31 22 23 10Z"/>
        <path fill="var(--end)" d="M17 10 20 33 23 10 31 22 20 38 9 22Z"/>
        <path fill="var(--side)" d="M7 17 17 21 18 26 12 23ZM33 17 23 21 22 26 28 23ZM16 31H24L20 36Z"/>
      </svg>
      Career<span>OS</span>
    </b>
  );
}
