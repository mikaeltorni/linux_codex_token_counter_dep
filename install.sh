#!/usr/bin/env bash
# Install the shared Codex token query for local consumers.
set -euo pipefail

if [[ $EUID == 0 && -n ${SUDO_USER:-} && $SUDO_USER != root ]]; then
  exec sudo -H -u "$SUDO_USER" bash "$0" "$@"
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_HOME="$HOME"
export SCRIPT_DIR TARGET_HOME
source "$SCRIPT_DIR/.installer-support/bootstrap.sh"
isc_load_helpers
isc_activate_components

# Install the common executable and its importable module as a single file.
# Parameters: none.
# Returns: status of the installation.
install_counter() {
  printf 'install_counter parameters=none\n' >&2
  local status=0
  install -D -m 0755 "$SCRIPT_DIR/linux_codex_token_counter.py" "$TARGET_HOME/.local/bin/linux_codex_token_counter.py" || status=$?
  printf 'install_counter return=%s\n' "$status" >&2
  return "$status"
}

# Detect the installed executable.
# Parameters: none.
# Returns: 0 if installed, 1 otherwise.
detect_counter() {
  printf 'detect_counter parameters=none\n' >&2
  local status=0
  [[ -x "$TARGET_HOME/.local/bin/linux_codex_token_counter.py" ]] || status=1
  printf 'detect_counter return=%s\n' "$status" >&2
  return "$status"
}

# Remove the installed executable.
# Parameters: none.
# Returns: status of the removal.
uninstall_counter() {
  printf 'uninstall_counter parameters=none\n' >&2
  local status=0
  rm -f -- "$TARGET_HOME/.local/bin/linux_codex_token_counter.py" || status=$?
  printf 'uninstall_counter return=%s\n' "$status" >&2
  return "$status"
}

ISC_REPO_NAME=linux_codex_token_counter_dep
ISC_REPO_LABEL="Codex token counter dependency"
ISC_COMPONENTS=(
  "token_counter|Install shared Codex token query|on|install_counter|detect_counter|uninstall_counter"
)
component_main "$@"
