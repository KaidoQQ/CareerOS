import { tr } from "./locale";
import React, { useEffect, useRef, useState } from "react";
import { readOnly, useDisconnected } from "./studio";
import { Button, statuses } from "./ui";

// This promise is created only once, while loading the trusted application.
const bridge = document.documentElement.dataset.accounts ? Promise.resolve(null) : import("/recovery.js").catch(() => null);
const fields = new Map();
export function useTransferField(name, owner, value) {
  useEffect(() => {
    fields.set(name, { owner, value });
    return () => fields.delete(name);
  }, [name, owner, value]);
}
function filtersOf(value) {
  return {
    query: typeof value?.query === "string" ? value.query : "",
    scope: value?.scope === "all" ? "all" : "matches",
    status: Object.hasOwn(statuses, value?.status) ? value.status : "",
    days: ["1", "7"].includes(value?.days) ? value.days : "",
  };
}
function snapshot({ owner, tab, filters, discovery, selected, edit }) {
  const drafts = {};
  const extraFilters = {};
  if (owner === 1 && selected && edit)
    drafts.letter = { id: selected, text: edit.draft, revision: edit.revision };
  for (const [name, field] of fields) {
    if (field.owner !== owner || !field.value) continue;
    if (name === "directory" || name === "mail")
      extraFilters[name] = field.value;
    else if (["company", "cv", "importText"].includes(name))
      drafts[name] = field.value;
  }
  return {
    owner,
    tab,
    filters: {
      ...filtersOf(filters),
      ...extraFilters,
      selected,
      discovery: filtersOf(discovery),
    },
    drafts,
  };
}

export function Recovery(props) {
  const desktop = document.documentElement.dataset.desktop === "true";
  const dialog = useRef(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  useEffect(() => {
    dialog.current.showModal();
  }, []);
  async function deposit() {
    if (
      !window.confirm(
        tr("Передать фильтры и тексты черновиков в новую вкладку CareerOS? Вложения, ключи настроек и очередь не переносятся."),
      )
    )
      return;
    setBusy(true);
    try {
      const api = await bridge;
      if (!api) throw Error();
      const data = snapshot(props);
      if (new TextEncoder().encode(JSON.stringify(data)).length > 99000) {
        setMessage(
          tr("Объём данных больше 99 000 байт. Скопируйте черновики вручную."),
        );
        return;
      }
      await api.deposit(code, data);
      setMessage(
        tr("Проверьте получение в новой вкладке. До проверки не закрывайте эту страницу."),
      );
    } catch {
      setMessage(
        tr("Не удалось передать данные. Проверьте код и установку CareerOS. Для новой попытки получите новый код."),
      );
    } finally {
      setCode("");
      setBusy(false);
    }
  }
  return (
    <>
      <Button onClick={() => dialog.current.showModal()}>
        {tr("Перенести данные в новую вкладку")}
      </Button>
      <dialog
        className="panel recovery"
        ref={dialog}
        onCancel={(e) => e.preventDefault()}
      >
        <h2>{tr("Нет соединения с CareerOS")}</h2>
        <p>
          {desktop
            ? tr("Скопируйте несохранённый текст из старого окна. Полностью закройте CareerOS и откройте приложение снова.")
            : tr("Оставьте вкладку открытой. Запустите start_job_studio.bat. В новой вкладке откройте «Система → Восстановить вкладку» и скопируйте код.")}
        </p>
        <p>
          {tr("Запросы остановлены. Результат прерванной отправки неизвестен. Проверьте историю перед повтором.")}
        </p>
        <label>
          {tr("Код из новой вкладки")}
          <input
            autoComplete="off"
            disabled={busy}
            value={code}
            onChange={(e) => setCode(e.target.value)}
          />
        </label>
        <Button
          className="primary"
          disabled={busy || !code.trim()}
          onClick={deposit}
        >
          {tr("Передать черновики")}
        </Button>
        <p role="status">{message}</p>
        <Button onClick={() => dialog.current.close()}>
          {tr("Просмотреть старую вкладку")}
        </Button>
      </dialog>
    </>
  );
}

function validId(id) {
  return typeof id === "string" && id.length > 0 && id.length <= 512;
}
function validDraft(value) {
  return (
    typeof value?.text === "string" &&
    Number.isSafeInteger(value.revision) &&
    value.revision >= 0
  );
}
async function reconcile(data, pages, signal) {
  const { owner, tab, filters, drafts } = data;
  if (
    !Number.isSafeInteger(owner) ||
    owner < 1 ||
    typeof tab !== "string" ||
    !pages.includes(tab) ||
    !filters ||
    !drafts
  )
    throw Error();
  const bootstrap = await readOnly("ui/bootstrap?owner=" + owner, signal);
  if (!bootstrap.search.profiles.some((p) => p.id === owner)) throw Error();
  await readOnly("ui/activity", signal);
  await readOnly("ui/workers", signal);
  const selected = filters.selected;
  if (selected != null && !validId(selected)) throw Error();
  const job =
    selected &&
    (await readOnly("ui/vacancy?id=" + encodeURIComponent(selected), signal))
      .job;
  if (selected && job?.id !== selected) throw Error();
  const { letter, company, cv, importText } = drafts;
  const result = {
    owner,
    tab,
    selected,
    filters: filtersOf(filters),
    discovery: filtersOf(filters.discovery),
    edit: null,
  };
  if (tab.startsWith("outreach")) {
    const { directory, mail } = filters;
    const validDate = (s) =>
      typeof s === "string" && /^\d{4}-\d{2}-\d{2}$/.test(s) ? s : "";
    result.directory = {
      query: typeof directory?.query === "string" ? directory.query : "",
      state: typeof directory?.state === "string" ? directory.state : "",
      order: ["name", "score", "intern"].includes(directory?.order)
        ? directory.order
        : "name",
      search: typeof mail?.search === "string" ? mail.search.slice(0, 200) : "",
      filter: typeof mail?.filter === "string" ? mail.filter : "all",
      start: validDate(mail?.start),
      end: validDate(mail?.end),
    };
  }
  if (letter) {
    if (owner !== 1 || !job || letter.id !== selected || !validDraft(letter))
      throw Error();
    result.edit = {
      draft: letter.text,
      revision: letter.revision,
      status: job.status,
      recovered: true,
    };
  }
  if (company) {
    if (
      !tab.startsWith("outreach") ||
      !Number.isSafeInteger(company.id) ||
      company.id < 1 ||
      !validDraft(company)
    )
      throw Error();
    result.company = {
      id: company.id,
      text: company.text,
      revision: company.revision,
      internships: company.internships === true,
    };
  }
  if (cv) {
    if (!validDraft(cv) || (cv.id !== "" && !validId(cv.id))) throw Error();
    if (
      cv.id &&
      (await readOnly("ui/vacancy?id=" + encodeURIComponent(cv.id), signal)).job
        ?.id !== cv.id
    )
      throw Error();
    result.cv = { id: cv.id, text: cv.text, revision: cv.revision };
  }
  if (
    importText &&
    tab === "imports" &&
    ["csv", "json", "jsonld"].includes(importText.source) &&
    typeof importText.text === "string"
  ) {
    result.importText = { source: importText.source, text: importText.text };
  }
  return result;
}

export function Authorize({ pages, restore }) {
  const [ticket, setTicket] = useState(null);
  const [left, setLeft] = useState(0);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const offline = useDisconnected();
  const [received, setReceived] = useState(null);
  useEffect(() => {
    if (offline) setTicket(null);
  }, [offline]);
  async function issue() {
    setMessage("");
    setBusy(true);
    try {
      const api = await bridge;
      const start = Date.now();
      const { id, code, ttl } = await api.issue();
      if (!mounted.current) return;
      const seconds = Math.min(ttl || 120, 120);
      setLeft(seconds);
      setTicket({ id, code, until: start + seconds * 1000 });
    } catch {
      setMessage(
        tr("Не удалось получить код. Откройте CareerOS через файл запуска."),
      );
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    if (!ticket || offline) return;
    const ctl = new AbortController();
    let next;
    function stop(text) {
      ctl.abort();
      setTicket(null);
      setMessage(text);
    }
    const timer = setInterval(() => {
      const seconds = Math.ceil((ticket.until - Date.now()) / 1000);
      if (seconds <= 0)
        stop(tr("Срок действия кода истёк. Получение не подтверждено."));
      else setLeft(seconds);
    }, 500);
    async function poll() {
      if (ctl.signal.aborted || Date.now() >= ticket.until) return;
      try {
        const api = await bridge;
        if (ctl.signal.aborted || Date.now() >= ticket.until) return;
        const response = await api.take(ticket.id);
        if (ctl.signal.aborted || Date.now() >= ticket.until) return;
        if (response.status === "waiting") {
          next = setTimeout(poll, 1500);
          return;
        }
        if (response.status !== "ready") throw Error();
        clearInterval(timer);
        setReceived(response.state);
        setTicket(null);
        setMessage("");
      } catch {
        if (!ctl.signal.aborted)
          stop(tr("Получение не подтверждено. Запросите новый код."));
      }
    }
    next = setTimeout(poll, 1200);
    return () => {
      ctl.abort();
      clearTimeout(next);
      clearInterval(timer);
    };
  }, [ticket, offline]);
  const mounted = useRef(true);
  useEffect(
    () => () => {
      mounted.current = false;
    },
    [],
  );
  async function apply() {
    if (
      !window.confirm(
        tr("Проверить историю и заменить локальные фильтры и черновики выбранного профиля? Данные не будут отправлены работодателям."),
      )
    )
      return;
    setBusy(true);
    try {
      const value = await reconcile(
        received,
        pages,
        AbortSignal.timeout(12000),
      );
      if (mounted.current) restore(value);
    } catch {
      setMessage(
        tr("Не удалось проверить профиль, записи или историю. Оставьте прежнюю вкладку открытой."),
      );
    } finally {
      setBusy(false);
    }
  }
  if (offline) return null;
  return (
    <section className="panel narrow">
      <h2>{tr("Перенос из прежней вкладки")}</h2>
      <p>
        {tr("Скопируйте одноразовый код в прежнюю вкладку CareerOS и подтвердите передачу там. Не сообщайте код другим людям.")}
      </p>
      {received ? (
        <>
          <p>
            {tr("Данные получены. Перед восстановлением проверьте профиль №")}
            {Number.isSafeInteger(received.owner) ? received.owner : "—"}.
          </p>
          <Button disabled={busy} onClick={apply}>
            {tr("Проверить и восстановить")}
          </Button>
          <Button disabled={busy} onClick={() => setReceived(null)}>
            {tr("Отменить")}
          </Button>
        </>
      ) : ticket ? (
        <>
          <label>
            {tr("Одноразовый код ·")} {left} {tr("с")}
            <textarea
              readOnly
              rows={5}
              value={ticket.code}
              onFocus={(e) => e.target.select()}
            />
          </label>
          <Button
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(ticket.code);
                setMessage(tr("Код скопирован."));
              } catch {
                setMessage(tr("Выделите и скопируйте код вручную."));
              }
            }}
          >
            {tr("Скопировать код")}
          </Button>
          <Button onClick={() => setTicket(null)}>{tr("Прекратить ожидание")}</Button>
        </>
      ) : (
        <Button className="primary" disabled={busy} onClick={issue}>
          {tr("Получить код")}
        </Button>
      )}
      <p role="status">{message}</p>
    </section>
  );
}
