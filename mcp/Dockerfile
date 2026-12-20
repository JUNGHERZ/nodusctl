# nodectl-mcp als Container (install-mcp.sh --docker). Kein docker.sock: der Server erreicht die Knoten –
# auch den eigenen Host – nur per SSH mit Gateway-Schlüsseln, die ausschließlich nodectl-Befehle dürfen.
# UID/GID = Benutzer nodectl-mcp des Hosts, damit Schlüssel und Konfiguration lesbar sind (ssh braucht einen passwd-Eintrag).
FROM python:3.12-alpine
ARG UID=10001
ARG GID=10001
RUN apk add --no-cache openssh-client \
 && pip install --no-cache-dir "mcp>=1.10,<3" \
 && (getent group "$GID" >/dev/null || addgroup -g "$GID" mcp) \
 && (getent passwd "$UID" >/dev/null || adduser -D -H -h /tmp -u "$UID" -G "$(getent group "$GID" | cut -d: -f1)" mcp)
COPY nodectl_mcp.py /app/nodectl_mcp.py
COPY skill /app/skill
RUN chmod -R a+rX /app
ENV HOME=/tmp PYTHONUNBUFFERED=1
USER ${UID}:${GID}
EXPOSE 8765
ENTRYPOINT ["python", "/app/nodectl_mcp.py"]
CMD ["serve", "--http"]
