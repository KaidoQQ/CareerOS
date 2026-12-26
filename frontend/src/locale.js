import english from "./en.json";

const key = "careeros.language";
let language = "ru";
const listeners = new Set();

export function setLanguage(next) {
  if (!["en", "ru"].includes(next)) return;
  document.documentElement.lang = language = next;
  try { localStorage.setItem(key, next); } catch { /* Session-only when storage is disabled. */ }
  listeners.forEach(notify => notify());
}

try {
  setLanguage(localStorage.getItem(key) || "ru");
} catch { /* The HTML default is Russian. */ }

export function subscribeLanguage(notify) {
  listeners.add(notify);
  return () => listeners.delete(notify);
}

export const currentLanguage = () => language;
export const dateLocale = () => language === "en" ? "en-GB" : "ru-RU";
export const tr = text => language === "en" && typeof text === "string" && Object.hasOwn(english, text) ? english[text] : text;
