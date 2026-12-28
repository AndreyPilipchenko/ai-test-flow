# Isolated workspace for the AI agent. M0 trial code.
FROM node:24.24.0-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl git python3 \
 && rm -rf /var/lib/apt/lists/*
RUN npm install --global @anthropic-ai/claude-code@2.1.358
# Browsers come with the image, so their download site stays off the allowlist.
# Playwright needs to write a lock there, so the folder belongs to node.
# Versions match iTestFlow-Harness v5.1.0: its own runtime, then its test starter.
# Cleanup is off because each Playwright version would delete the other one's browser.
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browsers PLAYWRIGHT_SKIP_BROWSER_GC=1
RUN npx --yes playwright@1.64.0-alpha-1790635538000 install --with-deps chromium \
 && npx --yes playwright@1.63.0 install chromium \
 && rm -rf /var/lib/apt/lists/* /root/.npm \
 && chown -R node:node /opt/browsers
RUN mkdir -p /work /home/node/.claude && chown node:node /work /home/node/.claude
COPY check-isolation.sh /usr/local/bin/check-isolation
COPY open-pr.sh /usr/local/bin/open-pr
RUN chmod 755 /usr/local/bin/check-isolation /usr/local/bin/open-pr
USER node
WORKDIR /work
CMD ["sleep", "infinity"]
