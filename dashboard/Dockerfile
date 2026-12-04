# The dashboard (ADR-014). Stage 1 builds the Vue app; the image that runs
# is Python's standard library and the built files, nothing else.
FROM node:22-alpine@sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde88481a AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
# vue-tsc type-checks first; Vite writes to ../static, here /static.
RUN npm run build

FROM python:3.14-alpine@sha256:5862d971d1f0ae26b258cefa4e893556b1d3aba81bd2ff30888704ad378bab67
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
# The feed's SQLite file lives on a volume, owned by the user that runs.
RUN mkdir /data && chown 65534:65534 /data
COPY *.py dashboard/
COPY --from=web /static dashboard/static
USER 65534:65534
EXPOSE 8080 9095
CMD ["python", "-m", "dashboard"]
