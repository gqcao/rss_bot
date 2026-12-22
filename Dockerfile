FROM python:3.12-slim

# curl_cffi ships manylinux wheels, so it installs cleanly here; on Alpine
# (musl) it has to be compiled from source together with curl-impersonate.
# py3-requests was replaced by pip so curl_cffi and requests live in one place.
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl git tini \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir requests curl_cffi

# Install supercronic
RUN curl -fsSLO https://github.com/aptible/supercronic/releases/download/v0.2.1/supercronic-linux-amd64 \
    && chmod +x supercronic-linux-amd64 \
    && mv supercronic-linux-amd64 /usr/local/bin/supercronic

# Set working directory
WORKDIR /app

# Copy repository files
COPY . .

# Make the script executable
RUN chmod +x update_rss.sh

# Configure Git (will use env var for token)
RUN git config --global user.email "rssbot@example.com" && \
    git config --global user.name "rssbot"

# Create crontab entry (every 1 hour / 10 minutes)
# RUN echo '0 * * * * cd /app && ./update_rss.sh' > /etc/crontab
RUN echo '*/10 * * * * cd /app && ./update_rss.sh' > /etc/crontab

# Clean zombie processes (Debian's tini lives in /usr/bin, not /sbin)
ENTRYPOINT ["/usr/bin/tini", "--"]

# Start supercronic
CMD ["supercronic", "/etc/crontab"]
