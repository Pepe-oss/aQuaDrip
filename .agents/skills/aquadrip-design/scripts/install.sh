#!/usr/bin/env bash
# install.sh — 把 aquadrip-design skill 安装到 ~/.agents/skills（默认软链，随仓库同步）
#
# 用法：install.sh [--copy] [--force] [--root 目录] [-h]
#   --copy   复制而不是软链（skill 发现机制不跟随软链时用；复制版会记录仓库路径）
#   --force  目标已存在时先删除
#   --root   安装根目录（默认 ~/.agents/skills；也可用环境变量 AQD_SKILL_ROOT）
set -euo pipefail

SKILL="aquadrip-design"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
MODE=symlink
FORCE=0
ROOT=""

usage() { sed -n '2,7p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

while [ $# -gt 0 ]; do
  case "$1" in
    --copy) MODE=copy ;;
    --force) FORCE=1 ;;
    --root) shift; ROOT="${1:-}" ;;
    -h|--help) usage; exit 0 ;;
    *) echo "未知参数：$1" >&2; usage >&2; exit 1 ;;
  esac
  shift
done
ROOT="${ROOT:-${AQD_SKILL_ROOT:-$HOME/.agents/skills}}"
DST="$ROOT/$SKILL"

mkdir -p "$ROOT"
if [ -e "$DST" ] || [ -L "$DST" ]; then
  if [ "$FORCE" = 1 ]; then
    if [ -L "$DST" ]; then rm "$DST"; else rm -rf "$DST"; fi
  elif [ -L "$DST" ] && [ "$(cd "$DST" 2>/dev/null && pwd -P)" = "$SRC" ]; then
    echo "已安装（软链）：$DST → $SRC"
    exit 0
  else
    echo "目标已存在：$DST（加 --force 覆盖）" >&2
    exit 1
  fi
fi

if [ "$MODE" = symlink ]; then
  ln -s "$SRC" "$DST"
  echo "已安装（软链）：$DST → $SRC"
else
  cp -R "$SRC" "$DST"
  mkdir -p "$HOME/.config/aquadrip-skill"
  echo "$SRC" > "$HOME/.config/aquadrip-skill/repo_root"
  echo "已安装（复制）：$DST ← $SRC（仓库路径记录在 ~/.config/aquadrip-skill/repo_root）"
fi
echo "自检：$DST/scripts/aqd selftest"
