import { tr } from "./locale";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

export const managed = document.documentElement.dataset.accounts === "true";
const launch = !managed && new URLSearchParams(location.hash.slice(1)).get("studio");
if (launch) {
  history.replaceState(null, "", location.pathname + location.search);
  sessionStorage.setItem("studioToken", launch);
}
const headers = () => ({ "X-Studio-Token": sessionStorage.getItem("studioToken") || "" });
export const PAGE_SIZE = 20;
const POLL = 3000;
// A cold desktop may take longer than the normal UI deadline. Keep the
// original GET in flight: never probe a replacement listener or replay a POST.
const desktop = !managed && document.documentElement.dataset.desktop === "true";
const SLOW_READ = 8000;
const READ_TIMEOUT = desktop ? 120000 : SLOW_READ;

async function decode(response) {
  const data = await response.json();
  if (!response.ok) {
    const error = Error(tr(data.error) || `HTTP ${response.status}`);
    error.code = data.code;
    error.status = response.status;
    throw error;
  }
  return data;
}

// A failed transport ends trust in this listener for the lifetime of the tab.
// Do not probe a replacement listener with a stale credential.
let disconnected = false;
const listeners = new Set();
const subscribe = fn => { listeners.add(fn); return () => listeners.delete(fn); };
export function useDisconnected() {
  return useSyncExternalStore(subscribe, () => disconnected);
}
function freeze() {
  disconnected = true;
  listeners.forEach(fn => fn());
}
export async function readOnly(path, signal) {
  return request(path, {signal, cache: "no-store"});
}
async function request(path, options, consume = decode) {
  if (disconnected) throw Error(tr("Связь прервана. Запрос не отправлен."));
  try {
    return await consume(await fetch("/api/" + path, {
      ...options, redirect:"error", credentials:"omit",
      headers:{...headers(), ...options.headers},
    }));
  } catch (error) {
    // Superseded reads can reject with TypeError while decoding an aborted body.
    // They say nothing about the health of the current connection.
    if (options.signal?.aborted) throw error;
    if (managed && error.status === 401 && sessionStorage.studioToken) {
      sessionStorage.removeItem("studioToken");
      sessionStorage.removeItem("reviewOwner");
      location.replace("/");
    }
    if ((!managed && error.status === 403) || (!error.status && error.name !== "AbortError")) freeze();
    throw error;
  }
}
export function post(path, data = {}, signal) {
  return request(path, {
    method:"POST", headers:{"Content-Type":"application/json"},
    body:JSON.stringify(data), signal,
  });
}

// A resource keeps its last successful value during an outage. A result for
// another owner, URL or unmounted view never reaches the active consumer.
function useRead(path, version, { poll = false, focus = false } = {}) {
  const [snapshot, setSnapshot] = useState(null);
  useEffect(() => {
    if (!path) return;
    let active = true, retry, pending, failures = 0, loaded = false;
    async function read() {
      if (disconnected || !active || pending || document.hidden) return;
      clearTimeout(retry);
      pending = new AbortController();
      const controller = pending;
      const slow = desktop && setTimeout(() => {
        if (!active || controller.signal.aborted || disconnected) return;
        setSnapshot(previous => ({
          ...(previous?.path === path ? previous : {}), path,
          error: tr("Ожидаем ответ CareerOS…"),
        }));
      }, SLOW_READ);
      const timeout = setTimeout(() => {
        if (active && !controller.signal.aborted) { freeze(); controller.abort(); }
      }, READ_TIMEOUT);
      try {
        const data = await readOnly(path, controller.signal);
        if (active && !controller.signal.aborted) {
          loaded = true;
          failures = 0;
          setSnapshot({ path, data, at: Date.now(), error: "" });
        }
      } catch (error) {
        if (active && !document.hidden && (!controller.signal.aborted || disconnected)) {
          failures++;
          setSnapshot(previous => ({
            ...(previous?.path === path ? previous : {}), path,
            code: error.code, status: error.status,
            error: controller.signal.aborted ? tr("Ответ сервера не получен вовремя") :
              error.status ? error.message : tr("Нет соединения с CareerOS. Не закрывайте вкладку. Для восстановления заново запустите CareerOS. Перед повторной отправкой проверьте историю."),
          }));
        }
      } finally {
        if (slow) clearTimeout(slow);
        clearTimeout(timeout);
        pending = null;
        if (!disconnected && active && !document.hidden) {
          if (controller.signal.aborted) retry = setTimeout(read, 0);
          else if (poll || failures)
            retry = setTimeout(read, failures ? Math.min(POLL * 2 ** (failures - 1), 30000) : POLL);
        }
      }
    }
    function onFocus() {
      if (focus || failures || !loaded) read();
    }
    function onVisibility() {
      if (document.hidden) {
        clearTimeout(retry);
        pending?.abort();
      } else {
        onFocus();
      }
    }
    read();
    window.addEventListener("focus", onFocus);
    window.addEventListener("online", onFocus);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      active = false;
      clearTimeout(retry);
      pending?.abort();
      window.removeEventListener("focus", onFocus);
      window.removeEventListener("online", onFocus);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [path, version, poll, focus]);
  return snapshot?.path === path ? snapshot : null;
}

function legacyView(data, filters, selected, offset) {
  if (!data) return {};
  const matching = new Set(data.search.ids);
  const jobs = data.jobs.filter(job => {
    const age = Date.now() - Date.parse(job.published_at);
    return (filters.scope === "all" || matching.has(job.id)) &&
      (!filters.status || job.status === filters.status) &&
      (!filters.days || (age >= 0 && age < Number(filters.days) * 86400000)) &&
      [job.title, job.company, job.source].join(" ").toLowerCase().includes(filters.query.toLowerCase());
  });
  if (filters.scope === "matches") {
    const ranks = new Map(data.search.ids.map((id, rank) => [id, rank]));
    jobs.sort((a, b) => ranks.get(a.id) - ranks.get(b.id));
  }
  return {
    ...data, job: data.jobs.find(j => j.id === selected),
    attempt: data.applications.find(a => a.job_id === selected),
    list: { jobs: jobs.slice(offset, offset + PAGE_SIZE), total: jobs.length,
      next_offset: offset + PAGE_SIZE < jobs.length ? offset + PAGE_SIZE : null, matched_total: matching.size,
      stats: { total: data.jobs.length, draft: data.jobs.filter(j => j.status === "draft" && j.draft).length,
        reviewed: data.jobs.filter(j => j.status === "reviewed").length } },
  };
}

export function useStudio({ owner, page, selected, filters, offset, cursor }) {
  const [epoch, setEpoch] = useState(0), [notice, setNotice] = useState(""), [busy, setBusy] = useState(false);
  const lock = useRef(false), timer = useRef();
  const legacy = new URLSearchParams(location.search).get("reads") === "legacy";
  const legacyRead = useRead(legacy ? "state?owner=" + owner : null, page + "/" + epoch, { poll: true, focus: true });
  const revision = useRead(!legacy ? "ui/revision?owner=" + owner : null, epoch, { poll: true, focus: true });
  const ready = revision?.data;
  const bootstrap = useRead(ready ? "ui/bootstrap?owner=" + owner : null, ready?.profile_revision);
  const workers = useRead(!legacy ? "ui/workers" : null, epoch, { poll: true, focus: true });
  const params = new URLSearchParams({ owner, ...filters, offset, limit: PAGE_SIZE });
  if (cursor) params.set("cursor", cursor);
  const list = useRead(ready && ["inbox", "overview", "pipeline", "discovery"].includes(page) ? "ui/vacancies?" + params : null,
    ready?.revision + "/" + ready?.profile_revision);
  const detail = useRead(ready && ["inbox", "assistant"].includes(page) && selected ? "ui/vacancy?id=" + encodeURIComponent(selected) : null,
    ready?.revision);
  const activity = useRead(!legacy && ["activity", "overview"].includes(page) ? "ui/activity" : null, epoch, { poll: true });
  const resources = [legacyRead, revision, bootstrap, workers, list, detail, activity].filter(Boolean);
  const staleCursor = list?.code === "stale_cursor";
  const missingProfile = resources.some(r => r.code === "missing_profile");
  const expired = resources.some(r => r.error && r.status === 403);
  const error = expired ? tr("Нужна повторная авторизация") : resources.find(r => r.error)?.error;
  const lastLoaded = Math.max(0, ...resources.map(r => r.at || 0));
  const state = legacy ? legacyRead?.data && legacyView(legacyRead.data, filters, selected, offset)
    : bootstrap?.data && workers?.data && {
      ...bootstrap.data, ...workers.data, list: list?.data, job: detail?.data?.job, attempt: detail?.data?.attempt,
      run: { ...workers.data.run, events: activity?.data?.run_events },
      application_events: activity?.data?.application_events || [],
    };
  useEffect(() => () => clearTimeout(timer.current), []);
  function notify(message) {
    clearTimeout(timer.current);
    setNotice(message);
    timer.current = setTimeout(() => setNotice(""), 6000);
  }
  async function act(fn, message) {
    if (lock.current) return false;
    lock.current = true;
    setBusy(true);
    try {
      await fn();
      if (message) notify(message);
      return true;
    } catch (error) {
      notify(error.message);
      return false;
    } finally {
      // Check current server revisions even when an operation returned a conflict.
      setEpoch(value => value + 1);
      lock.current = false;
      setBusy(false);
    }
  }
  return { state, error, expired, staleCursor, missingProfile, lastLoaded, notice, act, busy, retry: () => setEpoch(value => value + 1) };
}

export function previewLetter(data, signal, onText) {
  return request("job/preview", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify(data), signal,
  }, async response => {
    if (!response.ok) return decode(response);
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let pending = "", text = "";
    try {
      while (true) {
        const part = await reader.read();
        if (part.done) break;
        pending += part.value;
        let end;
        while ((end = pending.indexOf("\n")) !== -1) {
          const event = JSON.parse(pending.slice(0, end));
          pending = pending.slice(end + 1);
          if (event.error) throw Object.assign(Error(tr("Черновик не создан. Проверьте профиль и настройки AI.")), {status: 422});
          if (event.done?.draft?.trim() && event.done.revision === data.revision) return event.done.draft;
          if (typeof event.delta !== "string") throw Error(tr("Поток прерван. Исходный текст сохранён."));
          text += event.delta;
          onText(text);
        }
      }
      throw Error(tr("Поток прерван. Исходный текст сохранён."));
    } catch (error) {
      // A truncated provider response is local to this preview. The server
      // accepted the request, so don't freeze unrelated workspace controls.
      if (error.status || signal.aborted) throw error;
      throw Object.assign(Error(tr("Поток прерван. Исходный текст сохранён.")), {status: 502});
    } finally { await reader.cancel().catch(() => {}); }
  });
}
