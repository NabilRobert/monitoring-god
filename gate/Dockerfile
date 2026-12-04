# The gate (ADR-014): Python's standard library only.
FROM python:3.14-alpine@sha256:5862d971d1f0ae26b258cefa4e893556b1d3aba81bd2ff30888704ad378bab67
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN mkdir /data && chown 65534:65534 /data
COPY *.py gate/
COPY static gate/static
USER 65534:65534
EXPOSE 8080
CMD ["python", "-m", "gate", "serve"]
