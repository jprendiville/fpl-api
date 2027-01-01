FROM python:3.14-slim AS build
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev libpq-dev
COPY fpl-app/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
COPY fpl-app/ .
RUN sed -i 's/^manager_ids *=.*/manager_ids =/' fpl/properties.ini

FROM python:3.14-slim
RUN apt-get update && apt-get install -y --no-install-recommends libpq5 libgomp1 \
    && rm -rf /var/lib/apt/lists/* && useradd --create-home fpl
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DJANGO_SETTINGS_MODULE=fpl.settings FPL_LOG_CONSOLE=1
COPY --from=build /install/ /usr/local/
COPY --from=build /app/ .
COPY --chmod=755 entrypoint.sh /entrypoint.sh
RUN python manage.py collectstatic --noinput
ARG APP_VERSION=local
ENV APP_VERSION=$APP_VERSION FPL_ENV=production
USER fpl
EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]
CMD ["api"]
