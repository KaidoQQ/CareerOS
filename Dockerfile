FROM node:22-bookworm-slim@sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e AS ui
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/src ./src
COPY desktop/tauri.conf.json /app/desktop/tauri.conf.json
COPY desktop/icons/icon.png /app/desktop/icons/icon.png
RUN npm run build

FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHON_DOTENV_DISABLED=1 HOME=/tmp
COPY requirements.txt .
# Account mode has no desktop browser, AI transport or stdio MCP service.
RUN grep -Ev '^(seleniumbase|google-genai|playwright|mcp|python-docx)[><=]' requirements.txt > /tmp/requirements.txt \
    && pip install --no-cache-dir -r /tmp/requirements.txt \
    && groupadd -g 10001 careeros && useradd --no-create-home -u 10001 -g 10001 careeros \
    && install -d -m 700 -o careeros -g careeros /data /backups /keys
COPY --from=ui /usr/local/bin/node /usr/local/bin/node
COPY integrations/career-ops/ ./integrations/career-ops/
COPY job_studio/ ./job_studio/
COPY --from=ui /app/job_studio/static/studio.js ./job_studio/static/studio.js
COPY LICENSE .
USER 10001:10001
RUN node --version && python -c "import job_studio.server"
EXPOSE 8080
HEALTHCHECK --interval=20s --timeout=5s --start-period=15s --retries=3 CMD ["python","-m","job_studio.container","health"]
ENTRYPOINT ["python","-m","job_studio.container"]
CMD ["serve"]
