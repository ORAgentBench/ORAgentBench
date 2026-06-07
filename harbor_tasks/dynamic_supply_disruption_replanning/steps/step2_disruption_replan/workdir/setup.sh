#!/usr/bin/env bash
set -euo pipefail
mkdir -p /app/data /app/state
src=""
for candidate in /workdir "$(pwd)" /app; do
  if [[ -d "${candidate}/data" && -f "${candidate}/EVENT_NOTICE.md" ]]; then
    src="${candidate}"
    break
  fi
done
if [[ -z "${src}" ]]; then
  echo "Could not locate step workdir data and EVENT_NOTICE.md" >&2
  exit 1
fi
if [[ "${src}" != "/app" ]]; then
  cp "${src}"/data/* /app/data/
  cp "${src}"/EVENT_NOTICE.md /app/EVENT_NOTICE.md
fi
printf '{
  "current_week": 2,
  "stage": "week2",
  "notice": "supplier material disruption active"
}
' > /app/data/current_week.json
