# Moon Reader Hub — HTTP API 契约 (v1.2)

所有响应均为 `application/json; charset=utf-8`。错误响应：`{"error": "消息"}` + 4xx/5xx。
时间字段：`day` 为「1970-01-01 起的天数」整数，`date` 为 `YYYY-MM-DD` 字符串。
时长字段统一用毫秒整数 `ms`，另附 `hours`（保留 1 位小数）。

## 总览

`GET /api/overview?device_id=<可选>`

```json
{
  "totals": {"ms": 0, "hours": 0.0, "words": 0, "books": 0, "active_days": 0,
             "first_date": "2023-01-01", "last_date": "2026-11-24"},
  "today": {"ms": 0, "date": "2026-11-27"},
  "week": {"ms": 0}, "month": {"ms": 0},
  "streak": {"current": 0, "longest": 0, "longest_start": "2023-02-01", "longest_end": "2023-03-01"},
  "finished": {"total": 0, "last30": 0},
  "status_counts": {"finished": 0, "reading": 0, "unread": 0, "dropped": 0, "": 0},
  "devices": [{"id": 1, "name": "HLTE556N", "label": "手机", "ms": 0, "days": 0, "percent": 0.0}],
  "daily": [{"date": "2026-11-01", "ms": 0, "devices": {"1": 0}}],
  "top_books": [{"id": 1, "title": "书名", "author": "作者", "ms": 0, "hours": 0.0,
                 "days": 0, "cover": "", "progress": 0.0, "last_date": "2026-11-20"}],
  "recent": [{"book_id": 1, "title": "书名", "date": "2026-11-20", "ms": 0,
              "devices": [{"id": 1, "name": "HLTE556N", "label": "手机", "ms": 0}]}],
  "device_filter": null
}
```

- `daily` 覆盖最近 365 天（含 0 值）。传 `device_id` 后 `daily` 只包含该设备的数据；
  `totals` / `streak` / `finished` 始终是全局值。
- 前端画「最近 30 天」时，系列应取自 `devices`（全部设备），`daily[].devices` 里缺失即视为 0。
- `finished.total` = 状态为「已读」的书籍数；`finished.last30` = 近 30 天标记完成的书籍数。

## 书籍

`GET /api/books?q=&sort=recent|time|title|progress|finished&hidden=0|1&status=&finished_within=30&tags=a,b&tag_mode=any|all`

排序默认 `recent`（最近阅读）。`tags` 为逗号分隔的标签，`tag_mode=all` 表示必须同时具备（默认 any）。

```json
{"books": [{"id": 1, "title": "书名", "author": "作者", "cover": "", "visible": 1,
            "status": "reading", "finished_at": null, "category": "",
            "tags": ["玄幻", "合集"], "progress": 42.5,
            "progress_auto": 42.5, "progress_manual": 40.0,
            "ms": 0, "hours": 0.0, "words": 0, "days": 0, "last_date": "2026-11-20",
            "file_count": 1, "device_count": 1}]}
```

`progress` 是最终展示值：备份里的进度若 > 1% 则以它为准，否则用手动值 `progress_manual`（都没有则为 `null`）。

`status` 过滤值：`unread` / `reading` / `finished` / `dropped`；`finished_within=30` 只返回近 30 天完成的。

`GET /api/books/<id>`

```json
{"book": {"id": 1, "title": "书名", "author": "作者", "description": "", "review": "",
          "cover": "", "visible": 1, "status": "finished", "finished_at": "2026-11-20",
          "category": "科幻", "created_at": "", "updated_at": ""},
 "totals": {"ms": 0, "hours": 0.0, "words": 0, "days": 0, "progress": null,
            "first_date": "2023-01-01", "last_date": "2026-11-20"},
 "files":  [{"id": 1, "key": "文件名.txt", "path": "/sdcard/x.txt", "ms": 0, "days": 0,
             "progress": null, "last_date": "2026-11-20"}],
 "devices":[{"id": 1, "name": "HLTE556N", "label": "手机", "ms": 0, "days": 0}],
 "timeline":[{"day": 20700, "date": "2026-11-20", "ms": 0, "percent": null,
              "devices": [{"id": 1, "name": "HLTE556N", "label": "手机", "ms": 0}]}]}
```

`PATCH /api/books/<id>` — 可选字段：`title`、`author`、`description`、`review`、`category`、
`visible`(0/1)、`status`(`unread|reading|finished|dropped` 或空串)、`finished_at`(`YYYY-MM-DD`)、
`progress_manual`(0–100 或 `null`)。

- `finished_at` 只允许在状态为 `finished` 时设置，否则返回 400；
- 把状态改为 `finished` 且未给 `finished_at` 时，自动取**最后阅读日**（没有阅读记录则取今天）；
- 切换到其它状态会清空 `finished_at`。

返回 `{"ok": true, "book": {...}}`。

`POST /api/books/auto-finish` — 重新扫描：把「状态未设置且最新进度 ≥ 97%」的书标记为已读，
完成日期取最后阅读日。返回 `{"ok": true, "changed": 0}`。

`GET /api/tags` → `{"tags": [{"tag": "玄幻", "count": 12}]}`，按添加次数降序。

`PATCH /api/books/<id>/tags` — `{"tags": ["玄幻", "合集"]}`，整体替换并保留数组顺序（即手动排序）。
返回 `{"ok": true, "tags": ["玄幻", "合集"]}`。

`POST /api/books/<id>/cover` — `multipart/form-data`，字段名 `cover`，接受 png/jpeg/webp/gif，≤5MB。
返回 `{"ok": true, "cover": "/covers/<file>"}`。

`DELETE /api/books/<id>/cover` → `{"ok": true}`

## 合并

`GET /api/book-files?q=` → `{"files": [{"id": 1, "key": "", "path": "", "book_id": 1, "title": "", "ms": 0}]}`

`POST /api/merge/preview` — `{"target_book_id": 1, "source_book_ids": [2, 3]}`

```json
{"target": {"id": 1, "title": "书名", "ms": 0, "days": 0},
 "sources": [{"id": 2, "title": "另一书名", "ms": 0, "days": 0}],
 "before": {"target_ms": 0, "target_days": 0},
 "after": {"ms": 0, "days": 0, "file_count": 0, "device_count": 0},
 "daily": [{"date": "2026-11-20", "per_book": {"1": 0, "2": 0}, "total": 0}]}
```

`daily` 覆盖最近 60 天。`POST /api/merge/apply` 同参数，返回 `{"ok": true, "files_moved": 0, "books_removed": 0, "ms": 0}`。

`GET /api/merges?book_id=` → `{"merges": [{"id": 1, "target_book_id": 1, "target_title": "",
  "sources": [{"id": 2, "title": ""}], "file_count": 1, "created_at": ""}]}`

`POST /api/merges/<id>/undo` → `{"ok": true, "restored_books": 1, "files_restored": 1}`

`POST /api/books/<id>/unlink-file` — `{"file_id": 1}`：把某个文件拆分成独立书籍。

## 设备

设备列表按购买日期从新到旧排序（未填购买日期的排在最后）。

`GET /api/devices` → `{"devices": [{"id": 1, "name": "HLTE556N", "label": "手机",
  "ms": 0, "hours": 0.0, "days": 0, "books": 0, "last_date": "2026-11-20", "imports": 0,
  "purchased_on": "2026-01-01", "price": 1999.0, "days_owned": 330,
  "utilization": 42.1, "cost_per_hour": 3.5}]}`

- `utilization` = 阅读天数 / 拥有天数 × 100（上限 100），`purchased_on` 为空时为 `null`
- `cost_per_hour` = `price` / 总小时数，`price` 或时长为空时为 `null`

`PATCH /api/devices/<id>` — `{"label": "", "purchased_on": "YYYY-MM-DD", "price": 1999}`；
日期非法或价格非数字返回 400。返回 `{"ok": true, "device": {...}}`。

`POST /api/devices/<id>/merge` — `{"target_id": 2}`：把这台设备并入另一台。
同一天重叠的数据取**较大值**（不累加），导入记录也会转移过去。
返回 `{"ok": true, "moved_days": 0, "overlapping_days": 0, "removed": 0}`。

`DELETE /api/devices/<id>` — 删除设备及其全部阅读记录：
`{"ok": true, "removed_days": 0}`。

## WebDAV 源

`GET /api/sources` → `{"sources": [{"id": 1, "name": "", "enabled": 1, "url": "", "username": "",
  "remote_path": "", "schedule": "0 4 * * *", "insecure_tls": 1, "device_name": "",
  "last_run_at": null, "last_status": null, "last_message": null, "next_run_at": null,
  "has_password": true}]}`

`POST /api/sources` / `PATCH /api/sources/<id>` — 字段 `name`、`url`、`username`、`password`（不传则保留）、
`remote_path`、`schedule`、`insecure_tls`、`device_name`、`enabled`。返回 `{"ok": true, "id": 1}`。

`DELETE /api/sources/<id>` → `{"ok": true}`

`POST /api/sources/<id>/test` → `{"ok": true, "message": "", "files": [{"name": "a.mrpro", "size": 123, "modified": "2026-11-24T10:00:00"}]}`

`POST /api/sources/<id>/fetch` → `{"ok": true, "job_id": 1}`（后台执行，前端轮询 `/api/jobs/<id>`）

`GET /api/sources/<id>/files?path=` → 同 test，用于浏览远端目录

## 导入与任务

`POST /api/import` — `multipart/form-data`：`file`(.mrpro)、`device_name`、`force`(可选 `1`)。
返回 `{"ok": true, "summary": {...}, "device": "HLTE556N", "label": "手机"}`。
设备身份优先取文件名括号里的内容（`2026-11-24 (iFlytek EBook Cube2).mrpro` → `iFlytek EBook Cube2`），
`device_name` 只在文件名没有括号时作为身份，否则作为显示用的备注名。
`summary` 里的 `stale: true` 表示这是比已导入备份更旧的备份，只补充了缺失日期；
`auto_finished` 是本次导入后自动标记为已读的书籍数。

`GET /api/imports` → `{"imports": [{"id": 1, "filename": "", "backup_date": "2026-11-24",
  "device": "", "device_label": "", "imported_at": "", "books_seen": 0, "days_written": 0,
  "size": 0, "sha256": "", "note": ""}]}`

`DELETE /api/imports/<id>` → 删除该次导入写入的每日记录并删除备份文件：
`{"ok": true, "removed_days": 0, "affected_books": 0, "filename": "", "legacy": false}`。
`legacy: true` 表示这是 v1.1 之前导入的记录（每日数据没有关联到具体导入），只会删掉记录本身。

`GET /api/jobs/<id>` → `{"job": {"id": 1, "kind": "", "status": "running|ok|error", "message": "", "created_at": "", "finished_at": null}}`

`GET /api/health` → `{"ok": true, "version": "1.3.0", "books": 0, "days": 0}`

## 静态资源

- `GET /` → HTML 单页
- `GET /static/*` → css/js
- `GET /covers/<file>` → 上传的封面
