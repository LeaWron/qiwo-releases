# Generated from qiwo-releases/updates/grammar-models.json; no network at startup.
@CONSTANTS@

qiwo_grammar_init() {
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
  if [[ -w "$grammar_target" || "$(id -u)" -eq 0 ]]; then
    "$@"
  else
    sudo "$@"
  fi
}

qiwo_grammar_prepare() (
  # The subshell owns its cleanup trap, without changing the main installer's traps.
  local work actual url
  work="$(mktemp -d "${TMPDIR:-/tmp}/qiwo-grammar.XXXXXX")" || return 1
  trap 'rm -rf "$work"' EXIT
  if [[ "$grammar_mode" == file ]]; then
    cp -- "$grammar_file" "$work/model" || return 1
  else
    url="$QIWO_MODEL_URL"
    if [[ -n "$grammar_mirror" ]]; then
      url="${grammar_mirror%/}/$url"
    fi
    curl -fSL --connect-timeout 20 --max-time 1800 --retry 2 \
      --output "$work/model" "$url" || return 1
  fi
  # A bypass is permitted only for explicit local imports, never downloads.
  if [[ "$grammar_mode" != file || "$grammar_skip_sha256" != 1 ]]; then
    if [[ "$grammar_hash_tool" == shasum ]]; then
      actual="$(shasum -a 256 "$work/model")" || return 1
    else
      actual="$(sha256sum "$work/model")" || return 1
    fi
    actual="${actual%% *}"
    if [[ "$actual" != "$QIWO_MODEL_SHA256" ]]; then
      echo "ERROR: grammar SHA-256 mismatch (expected $QIWO_MODEL_SHA256, got $actual)" >&2
      return 1
    fi
  else
    echo "WARNING: skipping SHA-256 for the explicitly supplied local grammar file." >&2
  fi
  [[ -s "$work/model" ]] || return 1
  cat > "$work/config" <<'QIWO_GRAMMAR_CONFIG'
@CONFIG@
QIWO_GRAMMAR_CONFIG
  qiwo_grammar_priv mkdir -p "$grammar_target" || return 1
  # Stage on the destination filesystem. Enable the configuration only after
  # the model is installed; restore an earlier model if the config swap fails.
  qiwo_grammar_priv bash -s -- "$grammar_target" "$QIWO_MODEL_FILENAME" \
    "$work/model" "$work/config" <<'QIWO_GRAMMAR_COMMIT'
set -euo pipefail
root="$1"
name="$2"
txn="$(mktemp -d "$root/.qiwo-grammar.XXXXXX")"
trap 'rm -rf "$txn"' EXIT
cp "$3" "$txn/model"
cp "$4" "$txn/config"
chmod 644 "$txn/model" "$txn/config"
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
    echo "WARNING: 模型安装失败，已保留默认离线模式，主程序安装不受影响。" >&2
  fi
  return 0
}
