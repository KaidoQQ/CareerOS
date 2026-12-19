import { useTransferField } from "./Recovery";
import React, { useEffect, useState } from "react";
import { Button, Field } from "./ui";
import { post } from "./studio";

const outcomes = {
  running: "Выполняется",
  done: "Завершён",
  partial: "Частично завершён",
  stopped: "Остановлен",
  failed: "Ошибка",
  interrupted: "Прерван",
  missed: "Пропущен",
};
const localZone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
function date(seconds, zone = localZone) {
  if (!seconds) return "—";
  return new Date(seconds * 1000).toLocaleString("ru-RU", {
    timeZone: zone,
    dateStyle: "short",
    timeStyle: "short",
  });
}

function useOperation(path, owner) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function run(operation, params, receive) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const data = await post(
        path,
        { owner, operation, ...params },
        AbortSignal.timeout(25000),
      );
      receive(data);
    } catch (e) {
      setError(
        e.status === 404
          ? "Функция пока недоступна на этом сервере. Обновите CareerOS."
          : e.status === 403
            ? "Сессия истекла. Восстановите доступ."
            : e.status
              ? e.message
              : "Нет ответа сервера. Проверьте состояние перед повтором.",
      );
    } finally {
      setBusy(false);
    }
  }
  return { run, busy, error };
}

export function Schedule({ owner }) {
  const { run, busy, error } = useOperation("schedule", owner);
  const [status, setStatus] = useState(null);
  const [form, setForm] = useState({
    at: "09:00",
    zone: localZone,
    days: [1, 2, 3, 4, 5],
  });
  function load(data) {
    setStatus(data);
    if (data.zone) setForm({ at: data.at, zone: data.zone, days: data.days });
  }
  const refresh = () => run("status", {}, setStatus);
  useEffect(() => {
    run("status", {}, load);
  }, [owner]);
  function save(operation) {
    const enable = operation === "set";
    if (
      !window.confirm(
        enable
          ? "Запускать поиск по этому расписанию без отправки откликов?"
          : "Отключить автоматический поиск?",
      )
    )
      return;
    run(operation, { ...(enable ? form : {}), confirmed: true }, load);
  }
  return (
    <section className="automation">
      <div className="panel">
        <div className="split">
          <h2>Автоматический поиск</h2>
          <Button
            disabled={busy}
            onClick={status ? refresh : () => run("status", {}, load)}
          >
            Обновить
          </Button>
        </div>
        <p>
          Поиск работает при запущенном сервере. Письма и отклики не
          отправляются.
        </p>
        {error && <p role="alert">{error}</p>}
        {busy && <p role="status">Обновляем расписание…</p>}
        {status && (
          <>
            <strong
              className={
                status.hold ? "warning" : status.enabled ? "green" : "muted"
              }
            >
              {status.hold
                ? "Поиск приостановлен после восстановления"
                : status.enabled
                  ? "Расписание включено"
                  : "Расписание отключено"}
            </strong>
            <div className="row">
              <Field label="Время запуска">
                <input
                  type="time"
                  value={form.at}
                  onChange={(e) => setForm({ ...form, at: e.target.value })}
                />
              </Field>
              <Field label="Часовой пояс">
                <input
                  list="zones"
                  value={form.zone}
                  onChange={(e) => setForm({ ...form, zone: e.target.value })}
                />
              </Field>
            </div>
            <datalist id="zones">
              {["UTC", ...(Intl.supportedValuesOf?.("timeZone") || [])].map(
                (z) => (
                  <option key={z} value={z} />
                ),
              )}
            </datalist>
            <div className="actions" role="group" aria-label="Дни недели">
              {["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"].map((day, i) => {
                const checked = form.days.includes(i + 1);
                return (
                  <Button
                    key={day}
                    aria-pressed={checked}
                    className={checked ? "primary" : ""}
                    onClick={() =>
                      setForm({
                        ...form,
                        days: checked
                          ? form.days.filter((d) => d !== i + 1)
                          : [...form.days, i + 1],
                      })
                    }
                  >
                    {day}
                  </Button>
                );
              })}
            </div>
            <hr />
            <div className="actions">
              <Button
                className="primary"
                disabled={
                  busy || !form.days.length || !form.at || !form.zone.trim()
                }
                onClick={() => save("set")}
              >
                {status.enabled
                  ? "Сохранить расписание"
                  : "Включить расписание"}
              </Button>
              {status.enabled && (
                <Button disabled={busy} onClick={() => save("disable")}>
                  Отключить
                </Button>
              )}
            </div>
          </>
        )}
      </div>
      {status && (
        <div className="metrics">
          <div className="panel">
            Следующий запуск
            <h3>
              {status.hold ? "Приостановлен" : date(status.due, status.zone)}
            </h3>
            <small>{status.zone}</small>
          </div>
          <div className="panel">
            Предыдущий запуск<h3>{date(status.last_slot, status.zone)}</h3>
            <small>{status.zone}</small>
          </div>
          <div className="panel">
            Последний результат
            <h3>{outcomes[status.outcome] || "Запусков пока нет"}</h3>
            {status.added != null && (
              <small>Новых вакансий · {status.added}</small>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

const formats = {
  csv: "CSV",
  json: "JSON",
  jsonld: "JSON-LD",
  arbeitnow: "Arbeitnow",
};
const examples = {
  csv: "name,website\nAcme,https://example.org",
  json: '[{"name":"Acme","website":"https://example.org"}]',
  jsonld: '{"@type":"Organization","name":"Acme","url":"https://example.org"}',
};
function Pager({ data, offset, go, busy }) {
  if (!offset && data.next_offset == null) return null;
  return (
    <div className="actions">
      <Button
        disabled={busy || !offset}
        onClick={() => go(Math.max(0, offset - 25))}
      >
        Назад
      </Button>
      <small>
        {offset + 1}–{offset + data.items.length}
      </small>
      <Button
        disabled={busy || data.next_offset == null}
        onClick={() => go(data.next_offset)}
      >
        Дальше
      </Button>
    </div>
  );
}

export function Imports({ owner, initial }) {
  const { run, busy, error } = useOperation("outreach/import", owner);
  const [source, setSource] = useState(initial?.source || "csv");
  const [text, setText] = useState(initial?.text || "");
  const [fileInput,setFileInput] = useState(false);
  useTransferField("importText",owner,!fileInput && text ? {text,source} : null);
  const [feed, setFeed] = useState({ page: 1, query: "", remote: false });
  const [preview, setPreview] = useState(null);
  const [filter, setFilter] = useState("");
  const [history, setHistory] = useState(null);
  const [message, setMessage] = useState("");
  const live = source === "arbeitnow";
  function batches(offset = 0) {
    run("history", { offset }, (data) => setHistory({ ...data, offset }));
  }
  useEffect(() => {
    batches();
  }, [owner]);
  function clear() {
    setPreview(null);
    setFilter("");
    setMessage("");
  }
  function prepare() {
    if (
      live &&
      !window.confirm(
        "Запросить страницу вакансий у Arbeitnow? Фильтры применяются локально.",
      )
    )
      return;
    clear();
    run(
      "preview",
      {
        source,
        ...(live
          ? { ...feed, page: Number(feed.page), authorized: true }
          : { text }),
      },
      (data) => setPreview({ ...data, offset: 0 }),
    );
  }
  function page(offset) {
    run("page", { preview: preview.preview, offset }, (data) =>
      setPreview({ ...data, offset }),
    );
  }
  function commit() {
    if (
      !window.confirm(
        "Импортировать все компании из предпросмотра (" +
          preview.total +
          "), включая другие страницы и скрытые фильтром строки?",
      )
    )
      return;
    run("commit", { preview: preview.preview, confirmed: true }, (data) => {
      clear();
      setMessage("Импорт №" + data.batch + " · добавлено " + data.added);
      batches();
    });
  }
  function undo(batch) {
    if (
      !window.confirm(
        "Отменить импорт №" +
          batch +
          "? Неиспользуемые компании будут удалены. История работы и проверенные контакты сохранятся.",
      )
    )
      return;
    run("undo", { batch, confirmed: true }, (data) => {
      setMessage("Импорт отменён. Удалено компаний · " + data.removed);
      batches();
    });
  }
  const rows =
    preview?.items.filter((row) =>
      (row.name + " " + row.website)
        .toLowerCase()
        .includes(filter.trim().toLowerCase()),
    ) || [];
  return (
    <section className="automation">
      <div className="panel">
        <h2>Импорт компаний</h2>
        <fieldset disabled={busy} onChange={clear}>
          <Field label="Источник импорта">
            <select
              value={source}
              onChange={(e) => {
                setSource(e.target.value);
                setText("");
                setFileInput(false);
              }}
            >
              {Object.entries(formats).map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          {live ? (
            <>
              <div className="row">
                <Field label="Страница Arbeitnow">
                  <input
                    type="number"
                    min="1"
                    max="100"
                    value={feed.page}
                    onChange={(e) => setFeed({ ...feed, page: e.target.value })}
                  />
                </Field>
                <Field label="Фильтр по должности">
                  <input
                    maxLength={120}
                    value={feed.query}
                    onChange={(e) =>
                      setFeed({ ...feed, query: e.target.value })
                    }
                  />
                </Field>
              </div>
              <label className="check">
                <input
                  type="checkbox"
                  checked={feed.remote}
                  onChange={(e) =>
                    setFeed({ ...feed, remote: e.target.checked })
                  }
                />
                Только удалённые вакансии
              </label>
            </>
          ) : (
            <>
              <Field label="Файл UTF-8 до 64 КиБ">
                <input
                  type="file"
                  key={source}
                  accept={source === "csv" ? ".csv" : ".json,.jsonld"}
                  onChange={async (e) => {
                    const file = e.target.files[0];
                    if (!file) return;
                    setFileInput(true);
                    setText("");
                    if (file.size > 65536) {
                      window.alert("Файл больше 64 КиБ");
                      return;
                    }
                    try {
                      setText(
                        new TextDecoder("utf-8", { fatal: true }).decode(
                          await file.arrayBuffer(),
                        ),
                      );
                    } catch {
                      setMessage("Проверьте кодировку файла UTF-8.");
                    }
                  }}
                />
              </Field>
              <Field label="Данные компаний">
                <textarea
                  rows={5}
                  value={text}
                  placeholder={examples[source]}
                  onChange={(e) => setText(e.target.value)}
                />
              </Field>
            </>
          )}
          <Button
            className="primary"
            disabled={
              live
                ? !(
                    Number.isInteger(+feed.page) &&
                    +feed.page >= 1 &&
                    +feed.page <= 100
                  )
                : !text.trim()
            }
            onClick={prepare}
          >
            Предпросмотр
          </Button>
        </fieldset>
        {error && <p role="alert">{error}</p>}
        <p role="status">{busy ? "Загрузка…" : message}</p>
      </div>
      {preview && (
        <div className="panel">
          <h3>Предпросмотр · {preview.total}</h3>
          {!!preview.total && (
            <Field label="Фильтр на этой странице">
              <input
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
              />
            </Field>
          )}
          {!rows.length && <p>Компаний не найдено</p>}
          {rows.map((row, i) => (
            <div className="import-row" key={i}>
              <b>{row.name}</b>
              <small>{row.website}</small>
            </div>
          ))}
          <Pager data={preview} offset={preview.offset} go={page} busy={busy} />
          <hr />
          <div className="actions">
            <Button disabled={busy} onClick={clear}>
              Отменить
            </Button>
            {preview.preview && (
              <Button disabled={busy} className="primary" onClick={commit}>
                Импортировать все ({preview.total})
              </Button>
            )}
          </div>
        </div>
      )}
      <div className="panel">
        <div className="split">
          <h3>История импорта</h3>
          <Button disabled={busy} onClick={() => batches()}>
            Обновить
          </Button>
        </div>
        {history && !history.items.length && <p>Импортов пока нет</p>}
        {history?.items.map((row) => (
          <div key={row.id} className="import-row">
            <span>
              №{row.id} · {formats[row.source] || row.source} · {row.size}
              <small>{date(row.created)}</small>
            </span>
            <Button disabled={busy} onClick={() => undo(row.id)}>
              Отменить импорт
            </Button>
          </div>
        ))}
        {history && (
          <Pager
            data={history}
            offset={history.offset}
            go={batches}
            busy={busy}
          />
        )}
      </div>
    </section>
  );
}
