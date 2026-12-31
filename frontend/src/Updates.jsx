import React, { useEffect, useRef, useState } from "react";
import { currentLanguage, dateLocale } from "./locale";
import { post, readOnly } from "./studio";
import { Button, Icon } from "./ui";

const endpoint = "desktop/updates";

export function useUpdates(enabled, visible) {
  const [data, set] = useState(null);
  const [failed, fail] = useState(false);
  const [posting, lock] = useState(false);
  const serial = useRef(0);

  useEffect(() => {
    if (!enabled || posting) return;
    const controller = new AbortController();
    let timer;
    async function refresh() {
      const ticket = ++serial.current;
      let delay = 60000;
      try {
        const next = await readOnly(endpoint, controller.signal);
        if (controller.signal.aborted || ticket !== serial.current) return;
        set(next);
        fail(false);
        if (next.job) delay = 450;
        else if (!next.auto && !visible) return;
      } catch {
        if (!controller.signal.aborted && ticket === serial.current) fail(true);
      }
      if (!controller.signal.aborted) timer = setTimeout(refresh, delay);
    }
    refresh();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [enabled, visible, posting]);

  async function act(action, extra = {}) {
    if (posting) return;
    ++serial.current;
    lock(true);
    if (action === "auto") set({ ...data, auto: extra.enabled, days: extra.days ?? data.days });
    try {
      set(await post(endpoint, { action, version: data?.offer?.version, ...extra }));
      fail(false);
    } catch {
      if (action === "auto") set(data);
      fail(true);
    }
    finally { lock(false); }
  }
  return { data, failed, posting, act };
}

export default function Updates({ updates }) {
  const { data, failed, posting, act } = updates;
  const lang = currentLanguage();
  const t = (ru, en) => lang === "en" ? en : ru;
  const [confirm, ask] = useState(null);
  const notes = useRef(null);
  if (!data) return <p role="status">{failed ? t("Обновления недоступны", "Updates unavailable") : t("Загрузка…", "Loading…")}</p>;
  const { version, offer, ready, queued, job, result, beta } = data;
  const busy = posting || Boolean(job);
  const status = {
    check: t("Проверяем версию…", "Checking for updates…"),
    download: beta ? t("Выберите скачанный файл для проверки", "Select the downloaded file to verify") : t("Скачиваем и проверяем…", "Downloading and verifying…"),
    verify: t("Проверяем установщик…", "Verifying the installer…"),
    current: t("Установлена последняя версия", "You’re up to date"),
    installed: t("Обновление установлено", "Update installed"),
    interrupted: t("Установка не завершена. Можно повторить попытку.", "Installation did not finish. You can try again."),
    unpublished: t("В этом канале пока нет доступных выпусков", "No releases are available on this channel yet"),
  };
  const errors = {
    network: t("Не удалось подключиться. Проверьте сеть и повторите.", "Couldn’t connect. Check your network and try again."),
    local: t("Проверьте свободное место и доступ к файлам.", "Check available disk space and file access."),
    busy: t("Дождитесь завершения активных задач.", "Wait for active tasks to finish."),
    verification: t("Файл или данные выпуска не прошли проверку. Проверьте обновления заново.", "File or release verification failed. Check for updates again."),
    cancelled: t("Загрузка отменена", "Download cancelled"),
  };
  return <section className="panel updates" aria-label={t("Обновления", "Updates")}>
    <div className="updates-heading">
      <div>
        <h2>{t("Обновления", "Updates")}</h2>
        <span className="muted">CareerOS {version} · {beta ? "Beta" : "Stable"}</span>
      </div>
      <Button icon="restore" disabled={busy || queued} onClick={() => act("check")}>
        {t("Проверить обновления", "Check for updates")}
      </Button>
    </div>
    <div role="status">
      {failed ? t("Не удалось обновить статус", "Couldn’t refresh status") :
       job ? status[job] : data.error ? errors[data.error] :
       queued ? t("Закройте CareerOS и подтвердите выход. Сворачивание в трей не запустит установку.", "Close CareerOS and confirm quit. Minimizing to the tray won’t start installation.") :
       status[result]}
    </div>
    {job === "download" && <div className="updates-transfer">
      <progress max="100" value={data.progress} aria-label={status.download}/>
      <span>{data.progress}%</span>
      <button disabled={posting} onClick={() => act("cancel")}>{t("Отменить", "Cancel")}</button>
    </div>}
    {offer && <div className="updates-offer">
      <strong><Icon name="download"/> {ready ? t("Готово к установке", "Ready to install") : t("Доступна версия", "Version available")} {offer.version}</strong>
      <span className="muted"> · {(offer.size / 1048576).toFixed(1)} MiB</span>
      <p className="update-description">{offer.notes?.[lang] || t("Описание выпуска отсутствует.", "No release notes provided.")}</p>
      {beta && !ready && <p>{t("Скачайте файл через приглашённый аккаунт Google и выберите его здесь. Пароль остаётся в браузере.", "Download using your invited Google account and select the file here. Sign-in stays in your browser.")}</p>}
      {ready && data.headless && <p>{t("Отключите MCP и перезапустите CareerOS перед установкой.", "Disconnect MCP and restart CareerOS before installing.")}</p>}
      {ready && !queued && confirm === offer.version && <p>{t("Сохраните работу и отключите MCP. При выходе откроется установщик. Перед заменой файлов он создаст резервную копию.", "Save your work and disconnect MCP. The installer will open on quit and back up your workspace before replacing files.")}</p>}
      <div className="actions">
        {queued ? <button onClick={() => act("cancel")} disabled={busy}>{t("Отменить установку", "Cancel installation")}</button> :
         ready ? confirm === offer.version ? <>
           <button className="primary" disabled={busy || data.headless} onClick={() => {ask(null); act("install");}}>{t("Установить при выходе", "Install on quit")}</button>
           <button onClick={() => ask(null)}>{t("Назад", "Back")}</button>
         </> : <button className="primary" disabled={busy || data.headless} onClick={() => ask(offer.version)}>{t("Установить", "Install")}</button> :
         <>
           {beta && <a href="https://kaidoqq.github.io/CareerOS/beta.html" target="_blank" rel="noreferrer">{t("Скачать бету ↗", "Download beta ↗")}</a>}
           <button className="primary" disabled={busy} onClick={() => act("download")}>{beta ? t("Выбрать установщик", "Select installer") : t("Скачать", "Download")}</button>
         </>}
        {!queued && !data.hidden && !confirm && <button disabled={busy} onClick={() => act("skip")}>{t("Скрыть уведомление", "Hide notification")}</button>}
      </div>
    </div>}
    <label className="updates-auto"><input type="checkbox" checked={data.auto} disabled={busy || data.headless}
      onChange={event => act("auto", {enabled:event.target.checked})}/>
      {t("Проверять обновления, пока приложение работает", "Check for updates while the app is running")}
    </label>
    {data.auto && <select aria-label={t("Частота проверок", "Check frequency")} value={data.days || 1}
      disabled={busy || data.headless} onChange={event => act("auto", {enabled: true, days: Number(event.target.value)})}>
      <option value="1">{t("Раз в сутки", "Daily")}</option>
      <option value="7">{t("Раз в неделю", "Weekly")}</option>
    </select>}
    <small className="muted">{data.checked ? t("Последняя проверка", "Last check") + " · " + new Date(data.checked * 1000).toLocaleString(dateLocale()) :
      t("Проверка обращается к GitHub. Загрузка только по запросу.", "Checks contact GitHub. Downloads only start on request.")}</small>
    <div><button onClick={() => notes.current.showModal()}>{t("Что нового", "What’s new")}</button></div>
    <dialog ref={notes} className="panel release-notes" aria-labelledby="release-title">
      <h2 id="release-title">{t("Что нового", "What’s new")} · {version}</h2>
      <p>{data.history[0]?.notes?.[lang] || t("Нет описания выпуска", "No release notes")}</p>
      <button onClick={() => notes.current.close()}>{t("Закрыть", "Close")}</button>
    </dialog>
    <details className="version-history">
      <summary>{t("История версий", "Version history")}</summary>
      {data.history.map(item => <article key={item.version}><strong>{item.version}</strong>
        <p>{item.notes?.[lang] || t("Нет описания выпуска", "No release notes")}</p></article>)}
    </details>
  </section>;
}
