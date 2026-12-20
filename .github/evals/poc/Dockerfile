FROM docker.io/library/python:3.12-slim-trixie@sha256:4a68d3169325c47e1bafbb86425220f03fbdff6f079a419e8d39407183288217
COPY codex/ /opt/codex/
RUN mkdir -p /workspace /home/eval && chown 65532:65532 /workspace /home/eval
ENV PATH="/opt/codex/bin:${PATH}" HOME=/home/eval CODEX_HOME=/home/eval/.codex
USER 65532:65532
