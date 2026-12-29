#!/usr/bin/env bash
# Build locally and deploy the prebuilt output, so the build reads the real eval/ and data/
# files and the vendored agent package is in the Python function bundle.
#
#   web/scripts/deploy.sh          # preview deploy
#   web/scripts/deploy.sh --prod   # production
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

PROD=""
if [[ "${1:-}" == "--prod" ]]; then PROD="--prod"; fi
ENVIRONMENT=$([[ -n "$PROD" ]] && echo production || echo preview)

uv run python web/scripts/prepare_assets.py

cd web
npx vercel pull --yes --environment="$ENVIRONMENT"
npx vercel build $PROD
npm run -s check-numbers

# Never upload env files or private notes, not even inside a server bundle.
if find .vercel/output -name ".env*" -o -name "BUILD_PLAN*" | grep -q . ||
  grep -rlE '"[^"]*(\.env|BUILD_PLAN)[^"]*":' .vercel/output/functions --include=.vc-config.json; then
  echo "Refusing to deploy: private file in the build output. Move web/.env.local away and rebuild." >&2
  exit 1
fi
npx vercel deploy --prebuilt $PROD
