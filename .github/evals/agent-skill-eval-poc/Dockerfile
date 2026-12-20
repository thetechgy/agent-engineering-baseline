FROM docker.io/library/python:3.12-slim-trixie@sha256:4a68d3169325c47e1bafbb86425220f03fbdff6f079a419e8d39407183288217
COPY codex/ /opt/codex/
ENV PATH="/opt/codex/bin:${PATH}"
RUN codex --version | grep -Fx 'codex-cli 0.173.0'
