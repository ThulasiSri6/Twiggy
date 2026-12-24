FROM python:3.14-slim AS backend
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/backend
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --uid 10001 --create-home app \
    && mkdir /data && chown app:app /data
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/alembic.ini ./alembic.ini
COPY backend/scripts ./scripts
COPY ["Dataset twiggy_genie_v1/restaurants.json", "Dataset twiggy_genie_v1/dishes.json", "/srv/Dataset twiggy_genie_v1/"]
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]

FROM node:24-alpine AS frontend-build
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM caddy:2.11.7-alpine AS web
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=frontend-build /src/dist /srv

# Railway automatically builds the last stage. Compose uses explicit targets above.
FROM backend AS railway
USER root
COPY --from=frontend-build /src/dist /srv/frontend
COPY deploy/railway-start.sh /srv/railway-start.sh
ENV FRONTEND_DIR=/srv/frontend
CMD ["sh", "/srv/railway-start.sh"]
