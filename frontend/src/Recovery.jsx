import React, { useEffect, useState } from "react";
import { Button } from "./ui";

// An expiring, same-origin rendezvous. Only the requesting tab knows the
// random channel name until the operator copies it to the authorized tab.
export function Recovery({ expired, owner, retry }) {
  const [code, setCode] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => {
    if (!expired) {
      setCode("");
      setMessage("");
      return;
    }
    if (!code) return;
    const channel = new BroadcastChannel("career-session-" + code);
    const ctl = new AbortController();
    const timeout = setTimeout(() => {
      setCode("");
      setMessage("Срок действия кода истёк. Создайте новый.");
    }, 120000);
    channel.onmessage = async ({ data }) => {
      if (typeof data !== "string" || !data) return;
      try {
        const response = await fetch("/api/ui/revision?owner=" + owner, {
          headers: { "X-Studio-Token": data },
          signal: ctl.signal,
          cache: "no-store",
          redirect: "error",
        });
        if (!response.ok) throw Error();
        await response.json();
        if (ctl.signal.aborted) return;
        sessionStorage.setItem("studioToken", data);
        channel.postMessage({ accepted: true });
        setCode("");
        retry();
        window.dispatchEvent(new Event("online"));
      } catch {
        if (!ctl.signal.aborted)
          setMessage("Сервер не подтвердил новую сессию.");
      }
    };
    return () => {
      clearTimeout(timeout);
      ctl.abort();
      channel.close();
    };
  }, [expired, owner, code]);
  if (!expired) return null;
  return (
    <section className="panel recovery" role="alert">
      <h3>Сессия CareerOS истекла</h3>
      <p>
        Оставьте вкладку открытой. Запустите start_job_studio.bat, проверьте
        адрес {location.origin} и в новой вкладке выберите «Восстановить
        вкладку» в меню «Система».
      </p>
      <p>
        После входа проверьте историю отправок. Действия не повторяются
        автоматически.
      </p>
      {code ? (
        <label>
          Одноразовый код на 2 минуты
          <input readOnly value={code} onFocus={(e) => e.target.select()} />
        </label>
      ) : (
        <Button onClick={() => setCode(crypto.randomUUID())}>
          Получить код
        </Button>
      )}
      {message && <p>{message}</p>}
    </section>
  );
}

export function Authorize() {
  const [code, setCode] = useState("");
  const [pending, setPending] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => {
    if (!pending) return;
    const channel = new BroadcastChannel("career-session-" + pending);
    const timeout = setTimeout(() => {
      setPending("");
      setMessage(
        "Нет подтверждения. Проверьте код и совпадение адресов обеих вкладок.",
      );
    }, 10000);
    channel.onmessage = ({ data }) => {
      if (data?.accepted) {
        setMessage("Подключение восстановлено. Вернитесь в прежнюю вкладку.");
        setPending("");
        setCode("");
      }
    };
    channel.postMessage(sessionStorage.getItem("studioToken"));
    return () => {
      clearTimeout(timeout);
      channel.close();
    };
  }, [pending]);
  return (
    <form
      className="panel narrow"
      onSubmit={(e) => {
        e.preventDefault();
        if (
          window.confirm(
            "Предоставить доступ к этой сессии вашей прежней вкладке CareerOS?",
          )
        ) {
          setMessage("");
          setPending(code.trim());
        }
      }}
    >
      <h2>Восстановить вкладку</h2>
      <p>
        Введите код только из своей вкладки CareerOS по адресу {location.origin}
        . Не используйте коды, полученные от других людей.
      </p>
      <label>
        Код из прежней вкладки
        <input
          required
          autoComplete="off"
          pattern="[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}"
          value={code}
          onChange={(e) => setCode(e.target.value)}
        />
      </label>
      <button className="primary" disabled={!!pending}>
        {pending ? "Проверка…" : "Подтвердить доступ"}
      </button>
      <p role="status">{message}</p>
    </form>
  );
}
