#!/bin/sh
set -eu
umask 077
if [ ! -e .env ]; then
  printf 'PG_PASSWORD=%s\n' "$(openssl rand -hex 32)" > .env
fi
test -s .env
docker compose config --quiet
