# Generated from qiwo-releases/updates/grammar-models.json; no network at startup.
@CONSTANTS@

qiwo_grammar_init() {
  grammar_owner=""
  grammar_mode=ask
  grammar_explicit=0
  grammar_file="${QIWO_GRAMMAR_FILE:-}"
  grammar_mirror="${QIWO_GRAMMAR_MIRROR:-}"
  grammar_skip_sha256=0
  if [[ -n "$grammar_file" ]]; then
    grammar_mode=file
    grammar_explicit=1
  elif [[ "${QIWO_INSTALL_GRAMMAR:-}" == 1 ]]; then
    grammar_mode=download
    grammar_explicit=1
  elif [[ -n "${QIWO_INSTALL_GRAMMAR:-}" ]]; then
    grammar_mode=off
    grammar_explicit=1
  fi
}

qiwo_grammar_priv() {
  if [[ -n "$grammar_owner" ]]; then
    run_as_login_user "$@"
  elif [[ -w "$grammar_target" || "$(id -u)" -eq 0 ]]; then
    "$@"
  else
    sudo "$@"
  fi
}

qiwo_grammar_verified() {
  local file="$1" actual size
  [[ -f "$file" ]] || return 1
  size="$(wc -c < "$file")" || return 1
  [[ "$size" -eq "$QIWO_MODEL_SIZE" ]] || return 1
  if [[ "$grammar_hash_tool" == shasum ]]; then
    actual="$(shasum -a 256 "$file")" || return 1
  else
    actual="$(sha256sum "$file")" || return 1
  fi
  [[ "${actual%% *}" == "$QIWO_MODEL_SHA256" ]]
}

qiwo_grammar_enabled() {
  [[ -f "$1" ]] && grep -Eq "^[[:space:]]*language:[[:space:]]*['\"]?${QIWO_MODEL_FILENAME%.gram}['\"]?([[:space:]]|$)" "$1"
}

qiwo_grammar_prepare() (
  # The subshell owns its cleanup trap, without changing the main installer's traps.
  local work url reuse=0 work_root="${TMPDIR:-/tmp}"
  if [[ -n "$grammar_owner" && "$(id -un)" != "$grammar_owner" ]]; then
    work_root=/tmp
  fi
  work="$(mktemp -d "$work_root/qiwo-grammar.XXXXXX")" || return 1
  trap 'rm -rf "$work"' EXIT
  if [[ "$grammar_mode" == file ]]; then
    cp -- "$grammar_file" "$work/model" || return 1
  elif qiwo_grammar_verified "$grammar_target/$QIWO_MODEL_FILENAME"; then
    echo "Wanxiang grammar already installed (SHA-256 verified), skipping download."
    if qiwo_grammar_enabled "$grammar_target/qiwo_grammar.yaml"; then
      return 0
    fi
    reuse=1
  else
    url="$QIWO_MODEL_URL"
    if [[ -n "$grammar_mirror" ]]; then
      url="${grammar_mirror%/}/$url"
    fi
    curl -fSL --connect-timeout 20 --max-time 1800 --retry 2 \
      --output "$work/model" "$url" || return 1
  fi
  if [[ "$reuse" == 0 ]]; then
    [[ -s "$work/model" ]] || return 1
    if [[ "$grammar_mode" == file && "$grammar_skip_sha256" == 1 ]]; then
      echo "WARNING: skipping SHA-256 for the explicitly supplied local grammar file." >&2
    elif ! qiwo_grammar_verified "$work/model"; then
      echo "ERROR: grammar size or SHA-256 mismatch (expected $QIWO_MODEL_SHA256)" >&2
      return 1
    fi
  fi
  cat > "$work/config" <<'QIWO_GRAMMAR_CONFIG'
@CONFIG@
QIWO_GRAMMAR_CONFIG
  # A sudo-launched macOS installer must write user data as the login user.
  if [[ -n "$grammar_owner" && "$(id -un)" != "$grammar_owner" ]]; then
    chown "$grammar_owner" "$work"/* "$work" || return 1
  fi
  qiwo_grammar_priv mkdir -p "$grammar_target" || return 1
  # Stage on the destination filesystem. Enable the configuration only after
  # the model is installed; restore an earlier model if the config swap fails.
  qiwo_grammar_priv bash -s -- "$grammar_target" "$QIWO_MODEL_FILENAME" \
    "$work/model" "$work/config" "$reuse" <<'QIWO_GRAMMAR_COMMIT'
set -euo pipefail
root="$1"
name="$2"
txn="$(mktemp -d "$root/.qiwo-grammar.XXXXXX")"
trap 'rm -rf "$txn"' EXIT
cp "$4" "$txn/config"
chmod 644 "$txn/config"
if [[ "$5" == 1 ]]; then
  mv "$txn/config" "$root/qiwo_grammar.yaml"
  exit 0
fi
cp "$3" "$txn/model"
chmod 644 "$txn/model"
if [[ -e "$root/$name" ]]; then
  mv "$root/$name" "$txn/previous-model"
fi
if ! mv "$txn/model" "$root/$name"; then
  [[ ! -e "$txn/previous-model" ]] || mv "$txn/previous-model" "$root/$name"
  exit 1
fi
if ! mv "$txn/config" "$root/qiwo_grammar.yaml"; then
  rm -f "$root/$name"
  [[ ! -e "$txn/previous-model" ]] || mv "$txn/previous-model" "$root/$name"
  exit 1
fi
QIWO_GRAMMAR_COMMIT
)

qiwo_grammar_install() {
  grammar_target="$1"
  local answer=""
  if [[ "$grammar_mode" == ask ]]; then
    grammar_mode=off
    if [[ "$grammar_explicit" == 0 && -t 0 ]]; then
      read -r -p "是否联网下载万象长句语法模型（~366 MB，可显著提升长句准确率）？[y/N] " answer || answer=""
      case "$answer" in y|Y|yes|YES|Yes) grammar_mode=download ;; esac
    fi
  fi
  [[ "$grammar_mode" != off ]] || return 0
  if qiwo_grammar_prepare; then
    echo "==> Wanxiang grammar installed: $grammar_target/$QIWO_MODEL_FILENAME"
  else
    echo "WARNING: 模型安装失败，保留原有语法配置，主程序安装不受影响。" >&2
  fi
  return 0
}
