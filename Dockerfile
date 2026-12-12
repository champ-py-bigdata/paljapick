# 로컬(docker compose)과 Railway가 같은 이미지를 쓴다.
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv

WORKDIR /app

# 의존성 먼저 설치 (코드만 바뀌면 이 층은 캐시를 쓴다)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .

# 정적 파일 수집. 빌드 시점에는 실제 비밀값이 없으므로 임시 값을 넣는다.
RUN DJANGO_SETTINGS_MODULE=paljapick.settings.prod \
    SECRET_KEY=build-only-collectstatic-key \
    DATABASE_URL=sqlite:////tmp/build.sqlite3 \
    python manage.py collectstatic --noinput -v0

RUN useradd --create-home --uid 1000 app && chown -R app /app
USER app

ENV DJANGO_SETTINGS_MODULE=paljapick.settings.prod \
    PORT=8000
EXPOSE 8000

# 마이그레이션 → 지식 색인(바뀐 청크만, 실패해도 서버는 뜬다) → ASGI 서버. Railway는 PORT 환경 변수를 넣어 준다.
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py index_knowledge --if-possible && uvicorn paljapick.asgi:application --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
