import { tr } from "./locale";
import React from "react";

export default function About() {
  return (
    <article className="showcase">
      <div className="panel hero" style={{ textAlign: "center" }}>
        <div className="eyebrow">{tr("ПОИСК РАБОТЫ С ОТКРЫТЫМ КОДОМ")}</div>
        <h1>
          {tr("Операционная система")}
          <br />
          {tr("для вашей карьеры.")}
        </h1>
        <p>
          {tr("Поиск вакансий, анализ рынка, подготовка резюме и отслеживание откликов в одном месте.")}
        </p>
        <a
          className="btn"
          href="https://kaidoqq.github.io/CareerOS/beta.html"
          target="_blank"
          rel="noreferrer"
        >
          {tr("Скачать бета-версию CareerOS")}
        </a>{" "}
        <a
          className="btn secondary"
          href="https://github.com/KaidoQQ/CareerOS"
          target="_blank"
          rel="noreferrer"
        >
          GitHub
        </a>
        <p><a href="https://github.com/KaidoQQ/CareerOS/archive/refs/heads/main.zip"
          target="_blank" rel="noreferrer">{tr("Скачать исходный код (ZIP)")}</a></p>
        <div
          aria-label={tr("Примеры данных")}
          className="panel"
          style={{ margin: "30px auto", maxWidth: "680px", textAlign: "left" }}
        >
          <h3>{tr("Обзор карьеры")}</h3>
          <div className="show-grid">
            <div className="panel">
              {tr("Доступные позиции")}
              <div className="num">128</div>
            </div>
            <div className="panel">
              {tr("Отклики")}
              <div className="num">47</div>
            </div>
            <div className="panel">
              {tr("Совпадение")}
              <div className="num green">92%</div>
            </div>
          </div>
          <div className="show-bars">
            <div style={{ height: "30%" }}></div>
            <div style={{ height: "60%" }}></div>
            <div style={{ height: "50%" }}></div>
            <div style={{ height: "80%" }}></div>
            <div style={{ height: "65%" }}></div>
            <div style={{ height: "95%" }}></div>
          </div>
        </div>
        <small>{tr("Открытый код · Локальное хранение · Контроль над данными")}</small>
        <h2 style={{ marginTop: "30px" }}>{tr("Инструменты для поиска работы")}</h2>
        <div className="show-grid">
          <div className="panel">
            <h3>{tr("Поиск")}</h3>
            <p>{tr("Найдите подходящие вакансии.")}</p>
          </div>
          <div className="panel">
            <h3>{tr("Анализ рынка")}</h3>
            <p>{tr("Узнайте, какие навыки востребованы.")}</p>
          </div>
          <div className="panel">
            <h3>{tr("Работа с резюме")}</h3>
            <p>{tr("Оцените соответствие вакансии.")}</p>
          </div>
          <div className="panel">
            <h3>{tr("Управление откликами")}</h3>
            <p>{tr("Следите за каждым этапом отбора.")}</p>
          </div>
        </div>
      </div>

      <h2 className="samples">{tr("Примеры карточек")}</h2>

      <div className="show-grid">
        <div className="panel poster">
          <div className="eyebrow">{tr("CareerOS / ОБЗОР РЫНКА")}</div>
          <h2>{tr("Вакансии Python")}</h2>
          <small>{tr("Польша · Обзор за месяц")}</small>
          <div className="show-bars">
            <div style={{ height: "30%" }}></div>
            <div style={{ height: "50%" }}></div>
            <div style={{ height: "42%" }}></div>
            <div style={{ height: "70%" }}></div>
            <div style={{ height: "90%" }}></div>
          </div>
          <small>CAREER INTELLIGENCE</small>
        </div>
        <div className="panel poster" style={{ background: "#292219" }}>
          <div className="eyebrow">{tr("CareerOS / НАВЫКИ")}</div>
          <h2>{tr("Какие навыки ищут работодатели?")}</h2>
          <div style={{ display: "grid", gap: "10px" }}>
            <div className="meter">
              <i style={{ width: "95%", background: "#fcd34d" }}></i>
            </div>
            <div className="meter">
              <i style={{ width: "78%", background: "#fcd34d" }}></i>
            </div>
            <div className="meter">
              <i style={{ width: "60%", background: "#fcd34d" }}></i>
            </div>
            <div className="meter">
              <i style={{ width: "43%", background: "#fcd34d" }}></i>
            </div>
          </div>
          <small>{tr("ОБЗОР ТЕХНОЛОГИЙ")}</small>
        </div>
        <div className="panel poster" style={{ background: "#202020" }}>
          <div className="eyebrow">{tr("CareerOS / ЗАРПЛАТЫ")}</div>
          <h2>{tr("Динамика зарплат разработчиков")}</h2>
          <svg viewBox="0 0 160 80" width="100%">
            <path
              d="M5 70 L30 50 L55 58 L80 30 L110 35 L155 8"
              stroke="#4ade80"
              strokeWidth="3"
              fill="none"
            />
            <path
              d="M5 70 L30 50 L55 58 L80 30 L110 35 L155 8 V80 H5Z"
              fill="#4ade80"
              opacity=".12"
            />
          </svg>
          <small>{tr("АНАЛИЗ РЫНКА")}</small>
        </div>
        <div className="panel poster">
          <div className="eyebrow">{tr("CareerOS / ОБНОВЛЕНИЯ")}</div>
          <h2>{tr("Адаптивная оценка вакансий")}</h2>
          <svg
            viewBox="0 0 100 100"
            width="100%"
            style={{ maxHeight: "120px" }}
          >
            <circle
              cx="50"
              cy="50"
              r="37"
              fill="none"
              stroke="#383838"
              strokeWidth="7"
            />
            <circle
              cx="50"
              cy="50"
              r="37"
              fill="none"
              stroke="#fb923c"
              strokeWidth="7"
              strokeDasharray="210 233"
              transform="rotate(-90 50 50)"
            />
            <text x="50" y="56" fill="white" textAnchor="middle" fontSize="20">
              AI
            </text>
          </svg>
          <small>{tr("ДЛЯ ВАШЕЙ КАРЬЕРЫ")}</small>
        </div>
      </div>
      <details className="samples">
        <summary>{tr("Дизайн-система · Graphite Orange")}</summary>
        <DesignSystem />
      </details>
    </article>
  );
}

const palette = {
  Background: "bg",
  Surface: "panel",
  Border: "line",
  Primary: "primary",
  Accent: "accent",
  Success: "success",
  Warning: "warning",
  Danger: "danger",
  Text: "ink",
};

function DesignSystem() {
  const tokens = getComputedStyle(document.documentElement);
  return (
    <section className="design-system">
      <div className="show-grid">
        {Object.entries(palette).map(([label, variable]) => (
          <div className="panel" key={variable}>
            <div
              className="swatch"
              style={{ background: "var(--" + variable + ")" }}
            />
            <b>{label}</b>
            <br />
            <small>
              {tokens
                .getPropertyValue("--" + variable)
                .trim()
                .toUpperCase()}
            </small>
          </div>
        ))}
      </div>
      <div className="panel typography">
        <div className="eyebrow">{tr("ТИПОГРАФИКА / SPACE GROTESK")}</div>
        <h1>{tr("Ваша карьера в одной системе.")}</h1>
        <h2>{tr("Обзор карьеры")}</h2>
        <p>{tr("Ищите вакансии и изучайте рынок.")}</p>
        <div className="num">128 · 96% · 47</div>
        <p>400 Regular · 500 Medium · 600 Semibold · 700 Bold</p>
        <small>
          {tr("Кириллица: системный запасной шрифт, если символы отсутствуют в Space Grotesk.")}
        </small>
      </div>
    </section>
  );
}
