import sqlite3

conn = sqlite3.connect("data/intelligence.db")
print("== Count by status ==")
for row in conn.execute("SELECT status, COUNT(*) FROM projects GROUP BY status"):
    print(row)
print("\n== Found by more than one source ==")
for row in conn.execute("SELECT canonical_url, sources FROM projects WHERE sources LIKE '%,%'"):
    print(row)
print("\n== Filtered ==")
for row in conn.execute("SELECT canonical_url, filter_reason FROM projects WHERE status = 'filtered'"):
    print(row)

print("\n== README stage ==")
for row in conn.execute("""SELECT status, readme_status, COUNT(*), CAST(AVG(LENGTH(readme)) AS INT)
                           FROM projects GROUP BY status, readme_status"""):
    print(row)
print("\n== Sample cleaned README (first 600 chars) ==")
row = conn.execute("SELECT canonical_url, readme FROM projects WHERE status='readme_ready' LIMIT 1").fetchone()
if row:
    print(row[0], "\n", row[1][:600])