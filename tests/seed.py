import os
from app import config, db, mrpro
config.ensure_dirs()
conn = config.connect(); db.init(conn)
for p, dev in [
    (r"D:\BaiduNetdiskDownload\2026-09-05 (HLTE556N).mrpro", "HLTE556N"),
    (r"D:\BaiduNetdiskDownload\2026-11-24 (iFlytek EBook Cube2).mrpro", "Cube2"),
]:
    print(dev, mrpro.import_backup(conn, p, dev, workdir=config.TMP_DIR))
conn.execute("UPDATE devices SET label='手机' WHERE name='HLTE556N'")
conn.execute("UPDATE devices SET label='电纸书' WHERE name='Cube2'")
conn.commit()
print("books", conn.execute("select count(*) from books").fetchone()[0])
print("days", conn.execute("select count(*) from reading_days").fetchone()[0])
