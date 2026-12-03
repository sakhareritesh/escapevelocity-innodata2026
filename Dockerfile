# EscapeVelocity pipeline image: the `ev` CLI, Harbor 0.25 and the Docker CLI.
#
# Task containers (calibration, mutation testing, Harbor trials) run on the HOST's
# Docker daemon through the mounted socket. Mount the working directory at the same
# path inside and outside the container, so paths Harbor hands to the daemon exist
# on the host:
#
#   docker build -t escapevelocity .
#   docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock \
#       -v "$PWD":"$PWD" -w "$PWD" -e ANTHROPIC_API_KEY \
#       escapevelocity generate ./click --repo click --harbor ./harbor_output
#   docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock \
#       -v "$PWD":"$PWD" -w "$PWD" escapevelocity harbor-validate ./harbor_output

FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# Docker CLI + compose/buildx plugins (no daemon: the host's daemon is used)
COPY --from=docker:27-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker:27-cli /usr/local/libexec/docker/cli-plugins /usr/local/libexec/docker/cli-plugins

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    LITELLM_LOCAL_MODEL_COST_MAP=True

WORKDIR /opt/escapevelocity
COPY cli/ ./cli/
RUN pip install --no-cache-dir ./cli "harbor==0.25.*"

# The repository clone is mounted from the host and owned by another user.
RUN git config --global --add safe.directory '*'

WORKDIR /work
ENTRYPOINT ["ev"]
CMD ["--help"]
