import LetterStyle from "./LetterStyle";
import { tr } from "./locale";
import React, { useState } from "react";
import { Button, Field } from "./ui";

const textFields = {
  get name() { return tr("Имя профиля"); }, get keywords() { return tr("Фильтр заголовков (через запятую)"); },
  get office_cities() { return tr("Города для офиса"); }, get hybrid_cities() { return tr("Города для гибрида"); },
  get prescore_roles() { return tr("Целевые должности для оценки"); }, get profile() { return tr("Подтверждённый опыт"); },
  get cv_path() { return tr("Путь к PDF-резюме на этом компьютере"); }, get prescore_annual_pln() { return tr("Минимум PLN в год (необязательно)"); },
};
const modes = { get office() { return tr("Офис"); }, get hybrid() { return tr("Гибрид"); }, get remote() { return tr("Удалёнка"); }, get unknown() { return tr("Включать вакансии без данных о формате или городе"); } };

export default function ReviewSettings({ data, busy, action }) {
  const [form, setForm] = useState(null);
  const [creating, setCreating] = useState(false);
  function open(create) {
    setCreating(create);
    if (!create) return setForm({ ...data.config });
    const empty = { size: 30, days: 14, office: true, hybrid: true, remote: true, unknown: true };
    for (const k of Object.keys(textFields)) empty[k] = "";
    setForm(empty);
  }
  function change(key, value) { setForm(prev => ({ ...prev, [key]: value })); }
  return <div>
    <div className="actions">
      <Field label={tr("Профиль поиска")}>
        <select value={data.owner} disabled={busy} onChange={e => action("state", {owner: Number(e.target.value)})}>
          {data.profiles.map(p => <option key={p.id} value={p.id}>{p.id === 1 && p.name === "Основной" ? tr("Основной") : p.name}</option>)}
        </select>
      </Field>
      <Button disabled={busy} onClick={() => open(false)}>{tr("Настройки поиска")}</Button>
      <Button disabled={busy} onClick={() => open(true)}>{tr("Создать профиль")}</Button>
    </div>
    {form && <form className="panel" onSubmit={async e => {
      e.preventDefault();
      if (await action("profile", {config: form, create: creating})) setForm(null);
    }}>
      <h3>{creating ? tr("Новый профиль поиска") : tr("Настройки поиска вакансий")}</h3>
      <p className="muted">{tr("Города, формат и ключевые слова применяются к выдаче этого профиля. Источники вакансий общие для этой установки и доступны во вкладке «Настройки».")}</p>
      <LetterStyle value={form} onChange={v => setForm(prev => ({ ...prev, ...v }))} />
      <div className="row">
        {Object.entries(textFields).map(([key, label]) => <Field key={key} label={label}>
          {key === "profile"
            ? <textarea value={form[key]} onChange={e => change(key,e.target.value)} />
            : <input required={key === "name"} value={form[key]} onChange={e => change(key,e.target.value)} />}
        </Field>)}
        {[["size",tr("Вакансий в подборке"),100],["days",tr("Свежесть в днях"),90]].map(([k,label,max]) =>
          <Field key={k} label={label}><input type="number" required min="1" max={max} value={form[k]} onChange={e => change(k,Number(e.target.value))} /></Field>)}
      </div>
      <p className="muted">{tr("Укажите города через запятую. Пустое поле разрешает любой город для выбранного формата.")}</p>
      {Object.entries(modes).map(([k,label]) => <label className="check" key={k}>
        <input type="checkbox" checked={form[k]} onChange={e => change(k,e.target.checked)} />{label}
      </label>)}
      <div className="actions"><button type="submit" className="primary" disabled={busy}>{tr("Сохранить профиль")}</button>
        <Button onClick={() => setForm(null)}>{tr("Отмена")}</Button></div>
    </form>}
  </div>;
}
