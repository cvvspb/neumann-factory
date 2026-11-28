#!/bin/sh
set -eu

case_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
destination=${1:-"$case_dir/source"}
mkdir "$destination"
destination=$(CDPATH= cd -- "$destination" && pwd)
source_tree="$case_dir/target"

export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
export GIT_AUTHOR_NAME='Evaluation Fixture' GIT_AUTHOR_EMAIL='fixture@example.invalid'
export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
export GIT_AUTHOR_DATE='2026-01-01T00:00:00Z'
export GIT_COMMITTER_DATE="$GIT_AUTHOR_DATE"
git init -q --template= --object-format=sha1 "$destination"
cp -R "$source_tree/." "$destination/"
git -C "$destination" add --all
git -C "$destination" update-index --chmod=+x bin/linecount
git -C "$destination" commit -qm 'Create the line-counting command'
git -C "$destination" rev-parse --verify HEAD
