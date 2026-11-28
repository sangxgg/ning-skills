#!/usr/bin/env bash
# 检查 ning-skill-review 的部分内部一致性；不检查目标 skill 的行为。
# 用法：bash scripts/check.sh；退出码：0 通过，1 发现问题，2 缺文件。
set -u
cd "$(dirname "$0")/.." || exit 2
S=SKILL.md
C=references/checklist.md
K=references/knowledge.md
X=references/fixes.md
for f in "$S" "$C" "$K" "$X"; do
  [ -f "$f" ] || { echo "找不到 $f"; exit 2; }
done
TMP=$(mktemp -d) || exit 2
trap 'rm -rf "$TMP"' EXIT
N=0
hit() { printf '  %s\n' "$*"; N=$((N + 1)); }

echo '1) 判据编号和数量'
awk '/^- \[ \] \*\*/ {
  s=$0; sub(/^- \[ \] \*\*/, "", s); n=s+0
  if (n != ++count) printf "第 %d 行：期望编号 %d，实际 %d\n", NR, count, n
} END { if (count != 29) printf "期望 29 条，实际 %d 条\n", count }' "$C" > "$TMP/issues"
while IFS= read -r line; do hit "$line"; done < "$TMP/issues"

echo '2) 改法引用'
awk '
function check() {
  if (item != "" && refs != 1) printf "第 %s 条：期望 1 个改法引用，实际 %d 个\n", item, refs
}
/^- \[ \] \*\*/ {
  check(); item=$0; sub(/^- \[ \] \*\*/, "", item); sub(/\*\*.*/, "", item); refs=0
}
item != "" {
  line=$0
  while (match(line, /可用改法：「[^」]+」/)) { refs++; line=substr(line, RSTART+RLENGTH) }
}
END { check() }
' "$C" > "$TMP/issues"
while IFS= read -r line; do hit "$line"; done < "$TMP/issues"
sed -n 's/.*可用改法：「\([^」]*\)」.*/\1/p' "$C" | sort -u > "$TMP/names"
[ -s "$TMP/names" ] || hit '没有找到改法引用'
while IFS= read -r name; do
  awk -v n="$name" '/^## / { s=substr($0,4); sub(/（.*/, "", s); if (s==n) found=1 } END { exit !found }' "$X" || hit "找不到改法：$name"
done < "$TMP/names"
printf "  已核对 %s 个不同的改法引用\n" "$(wc -l < "$TMP/names" | tr -d " ")"
actual=$(grep -c '^## ' "$X")
[ "$actual" -eq 16 ] || hit "期望 16 种改法，实际 $actual 种"
actual=$(grep -c '^## ' "$K")
[ "$actual" -eq 8 ] || hit "期望 8 节知识，实际 $actual 节"

echo '3) 深查步骤的完成条件'
awk '/^### 步骤/ {
  if (step != "" && !ok) print step "缺少完成条件"
  step=$0; ok=0; count++; next
}
/^## / && step != "" { if (!ok) print step "缺少完成条件"; step="" }
step != "" && /^\*\*做到什么算完\*\*：/ { ok=1 }
END { if (step != "" && !ok) print step "缺少完成条件"; if (count != 5) print "期望 5 个深查步骤，实际 " count " 个" }' "$S" > "$TMP/issues"
while IFS= read -r line; do hit "$line"; done < "$TMP/issues"

echo "发现 $N 处问题。"
[ "$N" -eq 0 ]
