#!/usr/bin/env bash
# Executed on a fresh checkout. Only encrypted bytes enter Git's object store.
set -euo pipefail
: "${FITNESS_DB_KEY:?Set FITNESS_DB_KEY in prod}"
db=fitness.sqlite3
branch=refs/heads/fitness-data
state=$(git rev-parse --git-path fitness-state)
mkdir -p "$state"
crypt() {
  gpg --batch --yes --no-symkey-cache --pinentry-mode loopback --passphrase-fd 3 \
    "$@" 3<<<"$FITNESS_DB_KEY"
}
validate() {
  python3 - "$1" <<'PY'
import sqlite3, sys
conn = sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True)
if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
    sys.exit("Database failed integrity check")
for table in ("sessions", "health"):
    conn.execute(f"SELECT date, external_id FROM {table} LIMIT 1")
PY
}

case "$1" in
  restore)
    test ! -e "$db"
    git fetch --no-tags --depth=1 origin "$branch"
    git rev-parse FETCH_HEAD > "$state/base"
    git show "FETCH_HEAD:$db.gpg" | crypt --decrypt --output "$state/restored"
    validate "$state/restored"
    mv "$state/restored" "$db"
    git hash-object "$db" > "$state/hash"
    ;;
  initialize|save)
    validate "$db"
    parents=()
    if [[ "$1" == save ]]; then
      parents=(-p "$(cat "$state/base")")
      if [[ "$(cat "$state/hash")" == "$(git hash-object "$db")" ]]; then
        echo "No database changes"
        exit 0
      fi
    fi
    crypt --symmetric --cipher-algo AES256 --output "$state/snapshot" "$db"
    crypt --decrypt "$state/snapshot" | cmp - "$db"
    blob=$(git hash-object -w "$state/snapshot")
    tree=$(printf '100644 blob %s\t%s.gpg\n' "$blob" "$db" | git mktree)
    commit=$(git -c user.name=github-actions -c user.email=github-actions@github.com \
      commit-tree "$tree" ${parents[@]+"${parents[@]}"} -m "Save encrypted fitness database")
    # Fast-forward only. A competing update or repeat initialization fails.
    git push origin "$commit:$branch"
    ;;
  *) exit 2 ;;
esac
