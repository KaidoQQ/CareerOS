import React, { useEffect, useRef, useState } from "react";
import { currentLanguage } from "./locale";
import { post } from "./studio";
import McpSetup from "./McpSetup";

const api = "desktop/connections";

export default function Connections({ owner, primary, activate, busy, initial }) {
  const t = (ru, en) => currentLanguage() === "en" ? en : ru;
  const [tab, select] = useState(initial || "ai");
  const [provider, choose] = useState(primary);
  const [data, setData] = useState(null);
  const [revision, refresh] = useState(0);
  const [error, fail] = useState("");
  const [saving, wait] = useState(false);
  const [saved, done] = useState(false);
  const key = useRef(null);
  const alerts = {
    external: t("Значение задано окружением. Измените его там.", "This value is managed by the environment."),
    exists: t("Настройки уже существуют. Обновите статус.", "Settings already exist. Refresh the status."),
    invalid: t("Проверьте ключ или JSON настольного клиента Google.", "Check the key or Google desktop client JSON."),
    vault: t("Не удалось открыть хранилище Windows. Проверьте статус перед повтором.", "Cannot access Windows credentials. Check the status before retrying."),
  };
  useEffect(() => {
    const controller = new AbortController();
    post(api, {action:"status", owner}, controller.signal).then(result => {
      if (!controller.signal.aborted) setData(result);
    }, () => { if (!controller.signal.aborted) fail("vault"); });
    return () => controller.abort();
  }, [owner, revision]);
  useEffect(() => { if(initial) select(initial); }, [initial]);

  async function save(file) {
    fail(""); done(false); wait(true);
    try {
      if (file) {
        if (file.size > 32768) throw new SyntaxError();
        const { installed } = JSON.parse(await file.text()) || {};
        if (!installed?.client_id || !installed.client_secret) throw new SyntaxError();
        if (!window.confirm(t("Сохранить клиент Google в хранилище Windows? Доступ к почте выдаётся отдельно.",
          "Save this Google client in Windows credentials? Mail access requires separate consent."))) return;
        await post(api, {owner, action:"google", clientId:installed.client_id, secret:installed.client_secret});
      } else {
        const replace = data.keys[provider];
        if (replace && !window.confirm(t("Заменить сохранённый ключ?", "Replace the saved key?"))) return;
        await post(api, {owner, action:"ai", provider, key:key.current.value.trim(), replace});
        key.current.value = "";
      }
      done(true); refresh(n=>n+1);
    } catch (e) { fail(e instanceof SyntaxError ? "invalid" : e.code || "vault"); }
    finally { wait(false); }
  }
  const locked = busy || saving;
  return <section className="panel connections" id="connections">
    <div className="actions">
      <h2>{t("Подключения", "Connections")}</h2>
      <button disabled={locked} onClick={()=>{fail("");done(false);setData(null);refresh(n=>n+1);}}>
        {t("Обновить статус", "Refresh status")}</button>
    </div>
    <p className="muted">{t("Все подключения необязательны. Ключи доступны профилям этого пользователя Windows.",
      "All connections are optional. Keys are shared across this Windows user’s profiles.")}</p>
    <div className="connection-tabs">
      {["ai","gmail","mcp"].map(id=><button key={id} disabled={locked} aria-pressed={tab===id}
        onClick={()=>{fail("");done(false);select(id);}}>{id==="gmail"?"Gmail":id.toUpperCase()}</button>)}
    </div>
    {tab==="ai" && data && <>
      <label>{t("Сервис генерации", "Writing provider")}
        <select disabled={locked} value={provider} onChange={e=>{
          choose(e.target.value);fail("");done(false);
        }}><option value="gemini">Gemini</option><option value="infercom">Infercom</option></select>
      </label>
      <p>{data.keys[provider] ? t("Ключ сохранён. Доступ к модели не проверялся.", "Key present. Model access has not been tested.") :
        provider==="gemini" ? t("Создайте ключ в Google AI Studio → API Keys.", "Create a key in Google AI Studio → API Keys.") :
          t("Скопируйте ключ из кабинета Infercom.", "Copy a key from your Infercom dashboard.")}</p>
      <a href={provider==="gemini" ? "https://aistudio.google.com/apikey" : "https://infercom.ai/"}
        target="_blank" rel="noopener noreferrer">{provider==="gemini" ? "Google AI Studio" : "Infercom"} ↗</a>
      {data.external.includes(provider) ? <p>{alerts.external}</p> :
        <form key={provider} onSubmit={e=>{e.preventDefault();save();}}>
          <label>API key · {provider}<input ref={key} type="password" autoComplete="new-password" maxLength={1024} required disabled={locked}/></label>
          <button type="submit" disabled={locked}>{data.keys[provider]?t("Заменить ключ","Replace key"):t("Сохранить ключ","Save key")}</button>
        </form>}
      {primary===provider ? <small>{t("Основной провайдер", "Default provider")} · {provider}</small> :
        <button disabled={locked || !data.keys[provider]} onClick={()=>activate(provider)}>{t("Сделать основным", "Set as default")}</button>}
    </>}
    {tab==="gmail" && data && <>
      <h3>{data.linked?t("Gmail подключён", "Gmail linked"):data.google?t("Клиент Google настроен","Google client configured"):t("Добавьте клиент Google","Add a Google client")}</h3>
      {!data.google && <>
        <p>{t("В Google Cloud включите Gmail API. В Google Auth Platform → Clients создайте Desktop app и скачайте JSON. Выберите его здесь. Файл останется на компьютере.",
          "Enable Gmail API in Google Cloud. In Google Auth Platform → Clients create a Desktop app and download its JSON. Choose it here. The file stays on this computer.")}</p>
        <div className="actions">
          <a href="https://console.cloud.google.com/apis/library/gmail.googleapis.com" target="_blank" rel="noopener noreferrer">Gmail API ↗</a>
          <a href="https://console.cloud.google.com/auth/clients" target="_blank" rel="noopener noreferrer">Google OAuth clients ↗</a>
        </div>
        <label>{t("JSON клиента Google","Google client JSON")}<input type="file" accept=".json,application/json" disabled={locked}
          onChange={e=>{const file=e.target.files[0];e.target.value="";if(file) save(file);}}/></label>
      </>}
      <p>{t("Почта привязывается к текущему профилю. На следующем экране выберите отправку или также проверку ответов.",
        "Gmail links to the current profile. On the next screen choose sending only or include reply checks.")}</p>
      <button disabled={!data.google || locked} onClick={()=>{location.hash="outreach/gmail";}}>{t("Перейти к Gmail","Open Gmail setup")}</button>
    </>}
    {tab==="mcp" && <McpSetup expanded/>}
    {error ? <p role="alert">{alerts[error] || alerts.vault}</p> :
      <span role="status">{saving?t("Сохраняю…","Saving…"):!data && tab!=="mcp"?t("Проверяю…","Checking…"):saved?t("Сохранено","Saved"):""}</span>}
  </section>;
}
