FROM n8nio/n8n:latest

USER root
RUN mkdir -p /opt/telecode/workflows
COPY ["workflows/Utilities/TeleCode Ingress.json", "/opt/telecode/workflows/TeleCode Ingress.json"]
COPY ["workflows/Utilities/TeleCode Events.json", "/opt/telecode/workflows/TeleCode Events.json"]
COPY docker/telecode-n8n/telecode-entrypoint.sh /opt/telecode/telecode-entrypoint.sh
RUN chmod +x /opt/telecode/telecode-entrypoint.sh && chown -R node:node /opt/telecode

USER node
ENTRYPOINT ["/opt/telecode/telecode-entrypoint.sh"]
CMD ["n8n", "start"]