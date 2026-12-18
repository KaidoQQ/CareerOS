import React from "react";

export default function About() {
  return (
    <article className="showcase" lang="en">
      <div className="panel hero" style={{ textAlign: "center" }}>
        <div className="eyebrow">OPEN-SOURCE CAREER INTELLIGENCE</div>
        <h1>
          The operating system
          <br />
          for your career.
        </h1>
        <p>
          One intelligent workspace for job discovery, market insights, resume
          optimization and application management.
        </p>
        <a
          className="btn"
          href="https://github.com/KaidoQQ/job-studio-web/archive/refs/heads/main.zip"
        >
          Download CareerOS
        </a>{" "}
        <a
          className="btn secondary"
          href="https://github.com/KaidoQQ/job-studio-web"
          target="_blank"
          rel="noreferrer"
        >
          GitHub
        </a>
        <div
          aria-label="Sample data"
          className="panel"
          style={{ margin: "30px auto", maxWidth: "680px", textAlign: "left" }}
        >
          <h3>Career Overview</h3>
          <div className="show-grid">
            <div className="panel">
              Opportunities
              <div className="num">128</div>
            </div>
            <div className="panel">
              Applications
              <div className="num">47</div>
            </div>
            <div className="panel">
              Match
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
        <small>Open Source · Local-first · Your data, your control</small>
        <h2 style={{ marginTop: "30px" }}>Everything your career needs.</h2>
        <div className="show-grid">
          <div className="panel">
            <h3>Discover smarter</h3>
            <p>Find relevant opportunities.</p>
          </div>
          <div className="panel">
            <h3>Learn your market</h3>
            <p>Understand demand and skills.</p>
          </div>
          <div className="panel">
            <h3>Improve your resume</h3>
            <p>Evaluate your candidacy.</p>
          </div>
          <div className="panel">
            <h3>Manage applications</h3>
            <p>Track your entire journey.</p>
          </div>
        </div>
      </div>

      <h2 className="samples">Marketing cards · Demo</h2>

      <div className="show-grid">
        <div className="panel poster">
          <div className="eyebrow">CareerOS / MARKET REPORT</div>
          <h2>The Python Job Market</h2>
          <small>Poland · Monthly Insights</small>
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
          <div className="eyebrow">CareerOS / SKILL REPORT</div>
          <h2>What skills do employers want?</h2>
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
          <small>TECHNOLOGY INSIGHTS</small>
        </div>
        <div className="panel poster" style={{ background: "#202020" }}>
          <div className="eyebrow">CareerOS / SALARY REPORT</div>
          <h2>Developer Salary Trends</h2>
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
          <small>MARKET INTELLIGENCE</small>
        </div>
        <div className="panel poster">
          <div className="eyebrow">CareerOS / PRODUCT UPDATE</div>
          <h2>Meet Adaptive Scoring.</h2>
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
          <small>BUILT FOR YOUR CAREER</small>
        </div>
      </div>
      <details className="samples">
        <summary>Design system · Graphite Orange</summary>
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
        <div className="eyebrow">TYPOGRAPHY / SPACE GROTESK</div>
        <h1>Your career. One operating system.</h1>
        <h2>Career Overview</h2>
        <p>Discover opportunities and understand your market.</p>
        <div className="num">128 · 96% · 47</div>
        <p>400 Regular · 500 Medium · 600 Semibold · 700 Bold</p>
        <small lang="ru">
          Кириллица: системный запасной шрифт, если символы отсутствуют в Space
          Grotesk.
        </small>
      </div>
    </section>
  );
}
