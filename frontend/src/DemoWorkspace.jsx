import React, { useEffect, useRef, useState } from "react";
import { currentLanguage } from "./locale";
import { Button, Icon } from "./ui";

// No workspace APIs, browser storage or real applicant data in this sandbox.
const skills = ["Python", "FastAPI", "PostgreSQL", "SQL", "Docker", "Git"];
const jobs = [
  ["Pineworks", "Backend Engineer", "Toronto", ["Python","FastAPI","PostgreSQL","Kafka"]],
  ["Orbit Yard", "Data Engineer", "Melbourne", ["Python","SQL","Docker","Spark"]],
  ["Cloudline", "Platform Engineer", "Singapore", ["Docker","Git","Go","Kubernetes"]],
  ["Fieldnote", "Python Developer", "Austin", ["Python","FastAPI","Git"]],
];
const descriptions = [
  ["Разработка API для отслеживания заказов и обработка событий доставки.", "Build order tracking APIs and process delivery events."],
  ["Объединение данных о рейсах и проверка качества отчётов.", "Combine flight data and validate reporting pipelines."],
  ["Автоматизация развёртывания контейнеров в облаке.", "Automate container deployments across cloud environments."],
  ["Разработка сервиса синхронизации заметок для полевых команд.", "Build a field notes sync service for distributed teams."],
];
const matches = index => jobs[index][3].filter(s => skills.includes(s));
function letter(index, t) {
  const [company, role] = jobs[index];
  const tools = matches(index).join(", ");
  return t(
    `Здравствуйте, команда ${company}!\n\nХочу откликнуться на позицию ${role}. В проекте Parcel Lab я разработал API для отслеживания посылок и добавил историю статусов. Для этой роли особенно пригодится мой опыт с ${tools}.\n\nБуду рад показать проект и обсудить задачи команды.\nАлекс`,
    `Hi ${company} team,\n\nI’m applying for the ${role} position. At Parcel Lab I built a shipment tracking API and added a timeline of delivery updates. I’d bring hands-on experience with ${tools} to this role.\n\nI’d be happy to walk you through the project and learn about your team.\nAlex`
  );
}

export default function DemoWorkspace({ exit }) {
  const dialog = useRef(null);
  const t = (ru, en) => currentLanguage() === "en" ? en : ru;
  const [session, reset] = useState(0);
  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => node.close();
  }, []);
  return <dialog ref={dialog} aria-labelledby="demo-heading" className="demo-workspace"
    onCancel={e=>{ e.preventDefault(); exit(); }}>
    <div className="demo-top">
      <h2 id="demo-heading"><Icon name="spark"/> CareerOS <span>Demo</span></h2>
      <div>
        <Button icon="restore" onClick={()=>reset(n=>n+1)}>{t("Сбросить","Reset")}</Button>
        <Button onClick={exit}>{t("Выйти из демо","Exit demo")}</Button>
      </div>
    </div>
    <p className="demo-note">{t("Данные вымышлены. Отправки и ответы имитируются. При выходе изменения исчезнут.",
      "Fictional data. Sending and replies are simulated. Changes disappear when you leave.")}</p>
    <Session key={session} t={t}/>
  </dialog>;
}

function Session({ t }) {
  const [tab, open] = useState("jobs");
  const [query, search] = useState("");
  const [selected, select] = useState(0);
  const [letters, edit] = useState(()=>({2:letter(2,t),3:letter(3,t)}));
  const [history, update] = useState({3:"reply"});
  const [pending, run] = useState(null);
  const titles = {jobs:t("Вакансии","Jobs"), cv:t("Резюме","Resume"), history:t("Отклики","Applications")};
  const labels = {reply:t("Приглашение","Invitation"), sent:t("Отправлено","Sent"), draft:t("Черновик","Draft")};
  const visible = jobs.map((_,i)=>i).filter(i=>jobs[i].flat().join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  const index = visible.includes(selected) ? selected : visible[0];
  const stage = i => history[i] || (letters[i] !== undefined ? "draft" : null);
  const list = jobs.map((_,i)=>i).filter(i=>stage(i));
  const schedule = action => run({action,index});
  useEffect(()=>{
    if (!pending) return;
    const {action, index:i} = pending;
    const timer = setTimeout(()=>{
      if (action==="draft") edit(old=>({...old,[i]:letter(i,t)}));
      else update(old=>({...old,[i]:action}));
      run(null);
    }, action==="draft" ? 2200 : 1400);
    return ()=>clearTimeout(timer);
  },[pending]);
  const [company, role, city, required] = jobs[index] || [];
  const waiting = pending?.index===index;
  const action = useRef(null);
  useEffect(()=>{
    if (tab==="jobs" && !waiting && stage(index)) {
      action.current?.scrollIntoView({block:"nearest"});
    }
  },[tab, index, waiting]);
  function show(i) { search(""); select(i); open("jobs"); }
  return <>
    <div className="demo-tabs">
      {Object.entries(titles).map(([id,name])=><button key={id} aria-pressed={tab===id} onClick={()=>open(id)}>
        {name}{id==="history" && " · "+list.length}
      </button>)}
    </div>
    {tab==="cv" && <div className="demo-paper">
      <small>{t("Пример резюме","Sample resume")}</small>
      <h2>Alex Rivera</h2><p>Backend Developer · Toronto</p>
      <h3>Parcel Lab</h3>
      <p>{t("Разработал API отслеживания посылок на FastAPI, сохранил историю статусов в PostgreSQL. Упаковал сервис в Docker и вёл проект в Git.",
        "Built a shipment tracking API with FastAPI and stored delivery updates in PostgreSQL. Packaged the service with Docker and managed the project in Git.")}</p>
      <div className="demo-tags">{skills.map(s=><span key={s}>{s}</span>)}</div>
      <Button onClick={()=>open("jobs")}>{t("Сравнить с вакансиями","Compare with jobs")}</Button>
    </div>}
    {tab==="history" && <div className="demo-history">
      {list.map(i=><button key={i} onClick={()=>show(i)}>
        <span><strong>{jobs[i][1]}</strong> · {jobs[i][0]}</span><b>{labels[stage(i)]}</b>
      </button>)}
    </div>}
    {tab==="jobs" && <div className="demo-grid">
      <div className="demo-list">
        <input type="search" aria-label={t("Поиск в демо","Search demo jobs")} placeholder={t("Должность, город, навык","Role, city, skill")}
          value={query} onChange={e=>search(e.target.value)}/>
        {visible.map(i=><button key={i} aria-pressed={index===i} onClick={()=>select(i)}>
          <strong>{jobs[i][1]}</strong><span>{jobs[i][0]} · {jobs[i][2]}</span>
        </button>)}
      </div>
      {index===undefined ? <div><p>{t("Ничего не найдено","No matches")}</p>
        <Button onClick={()=>search("")}>{t("Очистить поиск","Clear search")}</Button></div> :
      <div className="demo-paper">
        <small>{company} · {city}</small>
        <h2>{role}</h2>
        {!history[index] && <p>{t(...descriptions[index])}</p>}
        <p>{t("Совпадение навыков","Skills matched")} · {matches(index).length}/{required.length}</p>
        <div className="demo-tags">{required.map(s=><span key={s} className={skills.includes(s)?"":"missing"}>
          {skills.includes(s) ? "✓ " : "− "}{s}</span>)}</div>
        {history[index] ? <details key={index}>
          <summary>{t("Отправленное письмо","Sent letter")}</summary>
          <p className="demo-sent">{letters[index]}</p>
        </details> : letters[index]===undefined ? <p>{t("Попробуйте создать письмо по навыкам из резюме Алекса. Ключ AI не нужен.",
          "Try a letter based on Alex’s resume. No AI key needed.")}</p> :
          <label>{labels.draft}
            <textarea rows={7} spellCheck={false} autoComplete="off" readOnly={waiting}
              value={letters[index]} onChange={e=>edit({...letters,[index]:e.target.value})}/>
          </label>}
        <div ref={action}>
        {waiting ? <div role="status" className="demo-wait">
          {pending.action==="draft"?t("Готовим письмо…","Drafting letter…"):pending.action==="sent"?t("Имитируем отправку…","Simulating delivery…"):t("Проверяем ответы…","Checking replies…")}
          <div style={{animationDuration:pending.action==="draft"?"2.15s":"1.35s"}}/>
        </div> : history[index]==="reply" ?
          <div className="demo-reply"><strong>{labels.reply} · {company}</strong>
            <p>{t("Алекс, спасибо за отклик! Хотели бы обсудить ваш проект на коротком интервью. Подойдёт четверг?",
              "Thanks for applying, Alex! We’d love to discuss your project in a short interview. Would Thursday work?")}</p>
            <Button onClick={()=>open("history")}>{t("Открыть историю","View history")}</Button></div> :
          history[index]==="sent" ? <Button disabled={!!pending} onClick={()=>schedule("reply")}>
            {t("Получить демоответ","Simulate reply")}</Button> :
          letters[index]!==undefined ? <Button className="primary" icon="send" disabled={!!pending || !letters[index].trim()} onClick={()=>schedule("sent")}>
            {t("Имитировать отправку","Simulate sending")}</Button> :
          <Button className="primary" icon="spark" disabled={!!pending} onClick={()=>schedule("draft")}>
            {t("Создать демописьмо","Draft sample letter")}</Button>}
        </div>
      </div>}
    </div>}
  </>;
}
