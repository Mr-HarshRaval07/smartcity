# Build the React app, then copy it into the Django image. One image serves both.
FROM node:24-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FRONTEND_BUILD=/app/frontend
WORKDIR /app/backend
COPY backend/requirements.txt backend/requirements-production.txt backend/constraints.txt ./
RUN pip install --no-cache-dir -r requirements-production.txt
COPY backend/ ./
COPY --from=frontend /frontend/dist /app/frontend
RUN useradd --no-create-home app
USER app
EXPOSE 8000
CMD ["sh", "start.sh"]
