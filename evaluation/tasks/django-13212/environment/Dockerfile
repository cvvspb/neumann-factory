FROM --platform=linux/amd64 docker.io/swebench/sweb.eval.x86_64.django_1776_django-13212@sha256:e227ab2b42f174d78b4281b23e14b13f83ad54953f8215cbc0c622c09a84acb0
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl procps ripgrep && rg --version
RUN curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh \
 && UV_PYTHON_INSTALL_DIR=/opt/python uv python install 3.12 \
 && ln -sf "$(UV_PYTHON_INSTALL_DIR=/opt/python uv python find 3.12)" /usr/local/bin/python3.12
RUN curl -fsSL https://nodejs.org/dist/v22.22.0/node-v22.22.0-linux-x64.tar.gz | tar xz -C /usr/local --strip-components=1 \
 && npm install -g @openai/codex@0.179.0 && codex --version
RUN curl -fsSL https://downloads.claude.ai/claude-code-releases/bootstrap.sh | bash -s -- 2.1.355 \
 && ln -sf /root/.local/bin/claude /usr/local/bin/claude && claude --version
