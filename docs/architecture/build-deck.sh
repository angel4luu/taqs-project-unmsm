#!/usr/bin/env bash
# Builds architecture-deck.pdf from architecture-deck.md (Marp).
# Requires Node.js (npx) and Google Chrome/Chromium. Set CHROME_PATH if Chrome is not auto-detected.
#
# Diagrams:
# - funnel.png is always rendered from diagrams/mermaid/funnel.mmd.
# - container-diagram.png, deployment-diagram.png, database-erd.png and layers.png are meant to be PNGs
#   exported from Eraser (diagrams/*.eraser). If one is missing, a Mermaid placeholder is rendered.
set -euo pipefail

cd "$(dirname "$0")"

MARP_CLI="@marp-team/marp-cli@4.5.1"
MERMAID_CLI="@mermaid-js/mermaid-cli@11.17.0"
CHROME_PATH="${CHROME_PATH:-$(command -v google-chrome || command -v chromium || command -v chromium-browser)}"
export CHROME_PATH PUPPETEER_SKIP_DOWNLOAD=1

puppeteer_cfg="$(mktemp --suffix=.json)"
trap 'rm -f "$puppeteer_cfg"' EXIT
printf '{"executablePath": "%s", "args": ["--no-sandbox"]}\n' "$CHROME_PATH" > "$puppeteer_cfg"

render() {
  npx --yes "$MERMAID_CLI" -p "$puppeteer_cfg" -i "diagrams/mermaid/$1.mmd" -o "diagrams/$1.png" \
    -b white -s 3 -q
}

render funnel
for name in container-diagram deployment-diagram database-erd layers; do
  [[ -f "diagrams/$name.png" ]] || render "$name"
done

# Marp occasionally hangs on headless Chrome (seen right after the Mermaid renders); a second
# attempt has always succeeded, so retry once instead of blocking forever.
marp() {
  timeout 120 npx --yes "$MARP_CLI" architecture-deck.md --pdf --allow-local-files -o architecture-deck.pdf
}
marp || { echo "Marp timed out, retrying once..." >&2; marp; }
