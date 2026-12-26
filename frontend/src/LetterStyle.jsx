import React from "react";
import { tr } from "./locale";

export default function LetterStyle({ value, onChange, profile, disabled }) {
  const styles = {
    concise: tr("Краткий"),
    professional: tr("Деловой"),
    conversational: tr("Разговорный"),
    custom: tr("Свой стиль"),
  };
  const selected = value.letter_style || (profile ? "profile" : "concise");
  return <div className="letter-style">
    <label>{tr("Стиль письма")}
      <select value={selected} disabled={disabled} onChange={e => {
        const letter_style = e.target.value;
        onChange(letter_style === "profile" ? {} : {letter_style, letter_custom: ""});
      }}>
        {profile && <option value="profile">{tr("Из профиля")} · {styles[profile]}</option>}
        {Object.entries(styles).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select>
    </label>
    {selected === "custom" && <label>{tr("Опишите тон и длину письма, без личных данных")}
      <textarea rows={2} maxLength={400} required disabled={disabled}
        value={value.letter_custom || ""}
        onChange={e => onChange({letter_style: "custom", letter_custom: e.target.value})} />
    </label>}
  </div>;
}
