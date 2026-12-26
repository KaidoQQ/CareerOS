import { tr } from "./locale";
import { useTransferField } from "./Recovery";
import React, { useEffect, useRef, useState } from "react";
import { post } from "./studio";
import { Button } from "./ui";

export default function ResumeEditor({ owner, jobId, title, close, initial }) {
  const dialog = useRef(null);
  const [cv, setCv] = useState(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(true);
  const [message, setMessage] = useState("");
  useTransferField("cv",owner,cv && cv.text!==text ? {id:jobId,text,revision:cv.revision} : null);
  const target = { owner, job_id: jobId };
  useEffect(() => {
    dialog.current.showModal();
    let active = true;
    post("cv/read", { owner, job_id: jobId }).then(result => {
      if (active) { setCv(result);
        if (initial?.id===jobId && initial.revision===result.revision) setText(initial.text);
        else {
          setText(result.text);
          if(initial?.id===jobId) setMessage(tr("Версия CV изменилась. Сверьте текст с прежней вкладкой."));
        } }
    }).catch(err => { if (active) setMessage(err.message); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [owner, jobId]);

  function leave() {
    if (!busy && (!cv || text === cv.text || window.confirm(tr("Закрыть без сохранения изменений CV?")))) close();
  }
  async function run(task) {
    setBusy(true);
    setMessage("");
    try { await task(); } catch (err) { setMessage(err.message); } finally { setBusy(false); }
  }
  async function save() {
    const saved = await post("cv/save", { ...target, revision: cv.revision, text });
    setCv({ ...saved, text: text.trim() });
    setText(text.trim());
    setMessage(tr("CV сохранено"));
  }
  async function download(pdf = false) {
    const file = await post(pdf ? "cv/pdf" : "cv/export", { ...target, download: true, revision: cv.revision });
    const blob = new Blob([Uint8Array.from(atob(file.base64), c => c.charCodeAt(0))],
      { type: pdf ? "application/pdf" : "application/vnd.openxmlformats-officedocument.wordprocessingml.document" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url; link.download = file.filename; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return <dialog ref={dialog} className="panel resume-editor" aria-labelledby="cv-title"
    onCancel={e => { e.preventDefault(); leave(); }}>
    <h2 id="cv-title">{jobId ? tr("CV под вакансию") : tr("Моё CV")}</h2>
    <p>{jobId ? title : tr("Базовая версия профиля")}</p>
    <textarea aria-label={tr("Текст CV")} rows="16" maxLength="40000" disabled={busy || !cv}
      value={text} onChange={e => setText(e.target.value)} />
    <div className="actions">
      <Button icon="file" disabled={busy || !cv} onClick={() => run(async () => {
        const result = await post("cv/preview", { ...target, text });
        setText(result.text); setMessage(tr("Черновик готов. Проверьте факты перед сохранением."));
      })}>{jobId ? tr("Адаптировать с AI") : tr("Составить с AI")}</Button>
      <Button className="primary" disabled={busy || !cv || !text.trim()} onClick={() => run(save)}>{tr("Сохранить CV")}</Button>
      <Button disabled={busy || !cv?.revision || text !== cv.text} onClick={() => run(download)}>{tr("Скачать DOCX")}</Button>
      <Button disabled={busy || !cv?.revision || text !== cv.text} onClick={() => run(() => download(true))}>{tr("Скачать PDF")}</Button>
      <Button disabled={busy} onClick={leave}>{tr("Закрыть")}</Button>
    </div>
    <p role="status">{busy ? tr("Обработка…") : message}</p>
  </dialog>;
}
