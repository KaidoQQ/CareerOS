import { tr } from "./locale";
import { Brand } from "./ui";
import React, { useEffect, useState } from "react";
import { post, readOnly } from "./studio";

export function signOut() {
  sessionStorage.removeItem("studioToken");
  sessionStorage.removeItem("reviewOwner");
  location.replace("/");
}

export default function Account({ children }) {
  const [user, setUser] = useState(null);
  const [busy, setBusy] = useState(!!sessionStorage.studioToken);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!sessionStorage.studioToken) return;
    readOnly("account/me").then(setUser).catch(() => {
      sessionStorage.removeItem("studioToken");
      setError(tr("Сессия истекла или сервер недоступен."));
    }).finally(() => setBusy(false));
  }, []);
  async function login(event) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    setBusy(true);
    setError("");
    try {
      const result = await post("account/login", data);
      sessionStorage.setItem("studioToken", result.token);
      sessionStorage.removeItem("reviewOwner");
      location.replace("/");
    } catch (e) {
      form.elements.password.value = "";
      setError(e.message);
      setBusy(false);
    }
  }
  if (user) return children(user);
  return (
    <div className="account-entry">
      <form className="panel" onSubmit={login}>
        <Brand />
        <h1>{tr("Вход в рабочее пространство")}</h1>
        <label>{tr("Имя пользователя")}<input name="name" required autoComplete="username" maxLength={40} /></label>
        <label>{tr("Пароль")}<input type="password" name="password" required autoComplete="current-password" maxLength={256} /></label>
        {error && <div role="alert">{error}</div>}
        <button className="primary" disabled={busy}>{busy ? tr("Проверяем…") : tr("Войти")}</button>
      </form>
    </div>
  );
}

export function Identity({ user }) {
  const [error, setError] = useState("");
  return <div className="actions">
    <strong>{user.name}</strong>
    <span className="muted">{user.role === "viewer" ? tr("Просмотр") : tr("Редактор")}</span>
    <button onClick={async () => {
      if (!confirm(tr("Выйти из CareerOS? Несохранённые изменения будут потеряны."))) return;
      try {
        await post("account/logout");
        signOut();
      } catch {
        setError(tr("Сервер не подтвердил выход."));
      }
    }}>{tr("Выйти")}</button>
    {error && <span role="alert">{error}</span>}
  </div>;
}
