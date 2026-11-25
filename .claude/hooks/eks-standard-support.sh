#!/bin/bash
# PreToolUse hook — blocks EKS cluster creation that could land on (paid) extended support.
# EKS extended support bills $0.60/hr per cluster vs $0.10/hr standard.
#
# eksctl create cluster  -> must use -f/--config-file <literal path>; the file must contain
#                           "supportType: STANDARD" and its "version:" must be in STANDARD_SUPPORT.
# aws eks create-cluster -> must pass --upgrade-policy supportType=STANDARD; if
#                           --kubernetes-version is given it must be in STANDARD_SUPPORT.

INPUT=$(cat)
COMMAND=$(echo "$INPUT" | jq -r '.tool_input.command // ""')

is_eksctl=0; is_aws=0
# Ignore text inside quotes (pgrep -f "eksctl create cluster ...", grep, echo) so only
# real invocations match. Known gap: bash -c "eksctl create cluster ..." is not caught.
UNQUOTED=$(echo "$COMMAND" | sed -E "s/\"[^\"]*\"//g; s/'[^']*'//g")
echo "$UNQUOTED" | grep -qE 'eksctl[[:space:]]+create[[:space:]]+cluster' && is_eksctl=1
echo "$UNQUOTED" | grep -qE 'aws[[:space:]]+eks[[:space:]]+create-cluster' && is_aws=1
[ $is_eksctl = 0 ] && [ $is_aws = 0 ] && exit 0
# Dry runs create nothing.
echo "$COMMAND" | grep -qE -- '--dry-run' && exit 0

block() {
  echo "Blocked EKS cluster create: $1" >&2
  echo "Pin standard support: eksctl config 'upgradePolicy: {supportType: STANDARD}' or aws '--upgrade-policy supportType=STANDARD', and use a version that is in STANDARD_SUPPORT (aws eks describe-cluster-versions)." >&2
  exit 2
}

check_version() {
  local v=$1 status
  [ -z "$v" ] && return 0
  status=$(aws eks describe-cluster-versions --cluster-versions "$v" \
    --query 'clusterVersions[0].versionStatus' --output text 2>/dev/null)
  [ "$status" = "STANDARD_SUPPORT" ] || block "Kubernetes $v is '${status:-unknown}', not STANDARD_SUPPORT."
}

if [ $is_eksctl = 1 ]; then
  FILE=$(echo "$COMMAND" | grep -oE -- '(-f|--config-file)[ =]+[^ ;&|]+' | head -1 | sed -E 's/^(-f|--config-file)[ =]+//')
  [ -z "$FILE" ] && block "eksctl without a config file (-f). Use a config file with upgradePolicy.supportType: STANDARD."
  FILE="${FILE%\"}"; FILE="${FILE#\"}"; FILE="${FILE%\'}"; FILE="${FILE#\'}"
  FILE="${FILE/#\~/$HOME}"
  case "$FILE" in *'$'*) block "config path '$FILE' uses a shell variable; pass a literal path so it can be checked." ;; esac
  [ -f "$FILE" ] || block "config file '$FILE' not found."
  grep -qE '^[[:space:]]*supportType:[[:space:]]*"?STANDARD"?[[:space:]]*$' "$FILE" \
    || block "'$FILE' does not set upgradePolicy.supportType: STANDARD."
  V=$(grep -m1 -E '^[[:space:]]+version:' "$FILE" | sed -E 's/.*version:[[:space:]]*"?([0-9.]+)"?.*/\1/')
  check_version "$V"
fi

if [ $is_aws = 1 ]; then
  echo "$COMMAND" | grep -qE -- '--upgrade-policy[ =]+("|'"'"')?supportType=STANDARD' \
    || block "aws eks create-cluster without --upgrade-policy supportType=STANDARD."
  V=$(echo "$COMMAND" | grep -oE -- '--kubernetes-version[ =]+"?[0-9.]+' | grep -oE '[0-9.]+$' | head -1)
  check_version "$V"
fi

exit 0
