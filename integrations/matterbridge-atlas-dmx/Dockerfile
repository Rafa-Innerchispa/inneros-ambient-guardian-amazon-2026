FROM luligu/matterbridge@sha256:2cbeb7bdc05b826704133794fd86b6a8bb867b01c9c664aeb9fb7ec759510c57
COPY --chown=1000:1000 . /opt/matterbridge-atlas-dmx
RUN mkdir -p /opt/matterbridge-atlas-dmx/node_modules \
 && ln -s /usr/local/lib/node_modules/matterbridge /opt/matterbridge-atlas-dmx/node_modules/matterbridge
ENV HOME=/home/node
USER 1000:1000
HEALTHCHECK --interval=30s --timeout=8s --start-period=45s --retries=3 CMD node -e "fetch('http://127.0.0.1:8283/health',{signal:AbortSignal.timeout(5000)}).then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
ENTRYPOINT ["node", "/usr/local/lib/node_modules/matterbridge/bin/matterbridge.js"]
