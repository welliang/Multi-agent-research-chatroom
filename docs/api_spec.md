# API 摘要

统一响应格式：

```json
{
  "success": true,
  "code": "OK",
  "message": "success",
  "data": {},
  "request_id": "req_xxx"
}
```

核心接口：

- `GET /api/v1/health`
- `GET /api/v1/models/list`
- `POST /api/v1/models/create`
- `POST /api/v1/models/test_connection`
- `POST /api/v1/models/update_thinking`
- `POST /api/v1/chat/send`
- `GET /api/v1/conversations/list`
- `GET /api/v1/conversations/detail?conversation_id=...`
- `POST /api/v1/files/upload`
- `POST /api/v1/files/parse`
- `GET /api/v1/files/preview?file_id=...`
- `POST /api/v1/workspaces/create`
- `GET /api/v1/workspaces/file_tree?workspace_id=...`
- `POST /api/v1/workspaces/read_file`
- `GET /api/v1/templates/list`
- `GET /api/v1/logs/list`
- `POST /api/v1/tools/export_markdown`
