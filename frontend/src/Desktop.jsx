import React, { useEffect, useState } from "react";
import { managed, post, readOnly } from "./studio";

export const isDesktop = !managed && document.documentElement.dataset.desktop === "true";

export function PdfPicker({ onChoose }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (!isDesktop) return null;
  async function browse() {
    setBusy(true);
    setError("");
    try {
      const { path } = await post("desktop/pdf");
      if (path) onChoose(path);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return <>
    <button type="button" disabled={busy} onClick={browse}>{busy ? "Выберите файл…" : "Выбрать PDF…"}</button>
    {error && <span role="alert">{error}</span>}
  </>;
}

export default function Diagnostics() {
  const [result, setResult] = useState(null);
  const [revision, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    readOnly("desktop/diagnostics", controller.signal)
      .then(setResult, e => { if (!controller.signal.aborted) setResult({ error: e.message }); });
    return () => controller.abort();
  }, [revision]);
  return <section className="section panel desktop-checks">
    <h2>Компоненты приложения</h2>
    {!result && <p role="status">Проверяю компоненты…</p>}
    {result?.error && <p role="alert">{result.error}</p>}
    {result?.checks && <dl aria-live="polite">
      {result.checks.map(([name, ok, message]) => <div key={name}>
        <dt>{name}</dt><dd className={ok ? "ready" : "warning"}>{message}</dd>
      </div>)}
    </dl>}
    <button disabled={!result} onClick={() => { setResult(null); retry(n => n + 1); }}>Проверить снова</button>
    <h2>Управление</h2>
    <p>Alt + ← / → — история · Ctrl + K — поиск · Ctrl + плюс / минус — масштаб · Ctrl + 0 — сброс</p>
    <p>При закрытии выберите «Нет», чтобы оставить приложение в трее. Для выхода откройте меню значка CareerOS.</p>
  </section>;
}
