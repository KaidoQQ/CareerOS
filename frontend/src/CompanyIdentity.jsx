import React, { useEffect, useState } from "react";
import { post } from "./studio";
import { Button, Field } from "./ui";

export default function CompanyIdentity({owner,data,update}) {
  const [query,setQuery] = useState("");
  const [items,setItems] = useState([]);
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  const [offset,setOffset] = useState(0);
  const [sources,setSources] = useState([]);
  const [expanded,setExpanded] = useState(false);
  useEffect(()=>{
    if (!expanded) return;
    const ctl = new AbortController();
    post("outreach/sources",{owner,id:data.id,offset},ctl.signal)
      .then(r=>{if (!ctl.signal.aborted) setSources(r.items);})
      .catch(e=>{if(!ctl.signal.aborted) setError(e.message);});
    return ()=>ctl.abort();
  },[expanded,offset,owner,data]);
  useEffect(()=>{
    setItems([]);
    if (!query.trim()) return;
    const ctl = new AbortController();
    const timer=setTimeout(()=>post("outreach/list",{owner,query,limit:10},ctl.signal)
      .then(r=>{if(!ctl.signal.aborted) setItems(r.items.filter(x=>x.id!==data.id));})
      .catch(e=>{if(!ctl.signal.aborted) setError(e.message);}),250);
    return ()=>{clearTimeout(timer);ctl.abort();};
  },[query,owner,data]);
  async function change(operation,item,title) {
    if (!window.confirm(title+"? Изменится общий каталог всех профилей. История сохранится.")) return;
    setBusy(true);setError("");
    try {
      await post("outreach/identity",{owner,id:data.id,operation,confirmed:true,...item});
      setQuery("");setOffset(0);update();
    } catch(e) {setError(e.message);}
    finally {setBusy(false);}
  }
  return <details onToggle={e=>setExpanded(e.currentTarget.open)}>
    <summary>Объединить или разделить компании · #{data.id}</summary>
    <p>Основной останется карточка «{data.name}». Контакты и черновики второй компании доступны после отмены объединения.</p>
    <Field label="Найди вторую компанию"><input value={query} onChange={e=>setQuery(e.target.value)} /></Field>
    {items.map(c=><Button key={c.id} disabled={busy} onClick={()=>change("merge",{other:c.id,name:c.name},
      "Объединить "+c.name+" с "+data.name)}>Объединить с {c.name} #{c.id} · {c.website}</Button>)}
    {data.aliases.map(c=><Button key={c.id} disabled={busy} onClick={()=>change("unmerge",{other:c.id,name:c.name},
      "Отменить объединение с "+c.name)}>Отделить {c.name} #{c.id}</Button>)}
    <p>Выделить вакансию в отдельную компанию. История останется в исходной карточке.</p>
    {sources.slice(0,10).map(j=><Button key={j.id} disabled={busy} onClick={()=>{
      const name=window.prompt("Название новой компании",data.name);
      if(name) change("split",{name,job:j.id},"Перенести "+j.title+" в отдельную карточку «"+name+"»");
    }}>{j.title} · {j.source} · {j.id.slice(0,8)}</Button>)}
    {offset>0 && <Button onClick={()=>setOffset(offset-10)}>Назад</Button>}
    {sources.length>10 && <Button onClick={()=>setOffset(offset+10)}>Ещё вакансии</Button>}
    {data.splits.map(s=><Button key={s.job_id} disabled={busy} onClick={()=>change("restore",{job:s.job_id},
      "Вернуть вакансию и присоединить карточку "+s.name)}>Вернуть из {s.name} #{s.id}</Button>)}
    {error && <p role="alert">{error}</p>}
  </details>;
}
