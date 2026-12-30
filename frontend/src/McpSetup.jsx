import React, { useEffect, useRef, useState } from "react";
import { post } from "./studio";
import { Button } from "./ui";
import { tr } from "./locale";

const clients = {
  codex: ["Codex", "~/.codex/config.toml"],
  claude: ["Claude Desktop", "claude_desktop_config.json"],
  vscode: ["VS Code", ".vscode/mcp.json"],
};

function Connection() {
  const [client, setClient] = useState("codex");
  const [mode, setMode] = useState("read");
  const [config, setConfig] = useState(null);
  const [busy, setBusy] = useState(false);
  const [notice, say] = useState("");
  const [error, fail] = useState("");
  const field = useRef(null);
  const options = {client, mode};
  const reset = () => {setConfig(null); fail(""); say("");};
  useEffect(() => {
    const controller = new AbortController();
    post("mcp-setup/config", {client,mode}, controller.signal)
      .then(data => {if (!controller.signal.aborted) setConfig(data);})
      .catch(() => {if (!controller.signal.aborted) fail(tr("Не удалось получить настройки MCP. Обновите CareerOS."));});
    return () => controller.abort();
  }, [client,mode]);

  async function check() {
    setBusy(true); say(""); fail("");
    try {
      const result = await post("mcp-setup/check", options);
      const errors = {
        busy:tr("Другая проверка уже идёт. Повторите позже."),
        catalog:tr("Список инструментов не соответствует режиму. Обновите CareerOS."),
        workspace:tr("MCP запущен, но рабочая область недоступна. Перезапустите CareerOS."),
        launch:tr("Не удалось запустить MCP. Проверьте установку CareerOS и повторите."),
      };
      if (result.count) say(tr("Локальная проверка пройдена. Доступно инструментов") + " · " + result.count);
      else fail(errors[result.errorCode] || errors.launch);
    } catch {fail(tr("Не удалось проверить подключение MCP."));}
    finally {setBusy(false);}
  }
  async function copy() {
    fail(""); say("");
    try {
      await navigator.clipboard.writeText(config.config);
      say(tr("Конфигурация скопирована"));
    } catch {
      field.current?.select();
      fail(tr("Нажмите Ctrl+C, чтобы скопировать выделенный текст."));
    }
  }
  return <div className="mcp-body">
    <div className="mcp-options">
      <label>{tr("Приложение агента")}
        <select value={client} disabled={busy} onChange={e=>{reset();setClient(e.target.value);}}>
          {Object.entries(clients).map(([id,[label]])=><option key={id} value={id}>{label}</option>)}
        </select>
      </label>
      <label>{tr("Доступ через MCP")}
        <select value={mode} disabled={busy} onChange={e=>{reset();setMode(e.target.value);}}>
          <option value="read">{tr("Только чтение")}</option>
          <option value="full">{tr("Все инструменты")}</option>
        </select>
      </label>
    </div>
    <p className={mode==="full" ? "mcp-warning" : "muted"}>{mode==="full"
      ? tr("Агент сможет менять данные, расходовать квоту AI и запускать отклики. Подключайте только доверенный клиент.")
      : tr("Агент увидит профили, вакансии, черновики и историю. Изменения и отправка через этот MCP отключены.")}</p>
    {config && <>
      <div className="mcp-target"><code>{clients[client][1]}</code>
        <Button icon="copy" onClick={copy} disabled={busy}>{tr("Скопировать конфигурацию")}</Button></div>
      <textarea ref={field} readOnly spellCheck={false} aria-label={tr("Конфигурация MCP")} value={config.config}/>
      <ol>
        <li>{client==="codex" ? tr("Добавьте блок в config.toml. Если job_studio уже есть, замените его настройки.") :
          tr("Добавьте job_studio в раздел серверов. Сохраните остальные записи файла.")}</li>
        <li>{tr("Перезапустите клиент и попросите агента вызвать studio_status.")}</li>
      </ol>
      <p className="muted">{config.desktop ? tr("Для подключения используется установленный runtime.exe.") :
        tr("Оставьте локальный сервер CareerOS запущенным.")} {tr("Конфигурация содержит локальные пути. Не публикуйте её.")}</p>
      <Button className="primary" icon="check" disabled={busy} onClick={check}>
        {busy ? tr("Проверяем…") : tr("Проверить MCP локально")}</Button>
    </>}
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert">{error}</p>}
  </div>;
}

export default function McpSetup({ expanded = false }) {
  const [opened, open] = useState(false);
  if (expanded) return <div className="mcp-setup"><Connection/></div>;
  return <details className="panel mcp-setup" onToggle={e=>{if(e.currentTarget.open) open(true);}}>
    <summary><span>{tr("Подключить агента")} · MCP</span><small>Codex · Claude Desktop · VS Code</small></summary>
    {opened && <Connection/>}
  </details>;
}
