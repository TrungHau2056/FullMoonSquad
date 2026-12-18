#!/bin/zsh
# Prints every tester feedback note stored in Vercel Blob, oldest first.
# Usage: ./xem_gop_y.sh   (needs the Vercel CLI signed in to cest-quynhngs-projects)
set -e
cd "$(dirname "$0")"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
vercel env pull "$TMP/env" --environment production --yes --scope cest-quynhngs-projects >/dev/null 2>&1
TOK=$(grep '^BLOB_READ_WRITE_TOKEN=' "$TMP/env" | cut -d= -f2- | tr -d '"')
[ -n "$TOK" ] || { echo "Không lấy được khóa Blob. Kiểm tra đã đăng nhập Vercel chưa."; exit 1; }
env -u VERCEL_OIDC_TOKEN vercel blob list --rw-token "$TOK" --prefix feedback/ --limit 1000 2>&1 | grep -oE 'feedback/[0-9-]+/[^ ]+\.json' | sort -u > "$TMP/list"
[ -s "$TMP/list" ] || { echo "Chưa có góp ý nào."; exit 0; }
while read -r p; do env -u VERCEL_OIDC_TOKEN vercel blob get "$p" --access private --rw-token "$TOK" -o "$TMP/one.json" >/dev/null 2>&1 && cat "$TMP/one.json" && echo; done < "$TMP/list" > "$TMP/all.jsonl"
python3 -I - "$TMP/all.jsonl" <<'P'
import json, sys
from datetime import datetime, timedelta
names = {"bat-dau": "Thiết lập", "hom-nay": "Tổng quan", "viec": "Việc cần làm", "don-hang": "Đơn hàng", "don": "Đơn", "kenh": "Kênh bán", "nhat-ky": "Nhật ký", "cai-dat": "Cài đặt"}
roles = {"acc": "Kế toán", "own": "Chủ shop", "rm": "Cán bộ VPBank"}
rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
for r in sorted(rows, key=lambda r: r["createdAt"]):
    where = names.get(r["screen"], r["screen"]) + (f" {r['order']}" if r.get("order") else "")
    vn = (datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00")) + timedelta(hours=7)).strftime("%H:%M %d/%m/%Y")
    print(f"- {vn} | {r.get('name') or 'Ẩn danh'} | {where} | {r['shop']} | {roles.get(r['role'], r['role'])}\n  {r['message']}")
print(f"\nTổng: {len(rows)} góp ý")
P
