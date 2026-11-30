# Enterprise Strategy Agent API Reference

Version: `0.1.0`

Generated from FastAPI OpenAPI schema (`docs/openapi.json`).

## Endpoints

| Method | Path | Summary |
|---|---|---|
| `GET` | `/admin/audit` | Get Audit Log |
| `POST` | `/admin/invitations` | Invite User |
| `PATCH` | `/admin/users/{target_user_id}/role` | Change User Role |
| `POST` | `/auth/login` | Login |
| `POST` | `/auth/logout` | Logout |
| `GET` | `/briefs` | List Exports |
| `POST` | `/briefs/{message_id}/export` | Export Brief |
| `GET` | `/citations/{citation_id}` | Get Citation |
| `GET` | `/exports/{export_id}` | Download Export |
| `GET` | `/files` | List Files |
| `POST` | `/files/upload-url` | Request Upload Url |
| `DELETE` | `/files/{file_id}` | Delete File |
| `GET` | `/files/{file_id}` | Get File |
| `POST` | `/files/{file_id}/complete` | Complete Upload |
| `GET` | `/files/{file_id}/content` | Get File Content |
| `GET` | `/files/{file_id}/passage` | Get File Passage |
| `GET` | `/healthz` | Healthz |
| `GET` | `/me` | Me |
| `GET` | `/metrics` | Metrics |
| `GET` | `/results/{result_id}/rows` | Get Result Rows |
| `DELETE` | `/runs/{run_id}` | Cancel Run |
| `GET` | `/runs/{run_id}/events` | Stream Run Events |
| `GET` | `/threads` | List Threads |
| `POST` | `/threads` | Create Thread |
| `GET` | `/threads/suggestions` | Thread Suggestions |
| `DELETE` | `/threads/{thread_id}` | Delete Thread |
| `GET` | `/threads/{thread_id}` | Get Thread |
| `PATCH` | `/threads/{thread_id}` | Update Thread |
| `POST` | `/threads/{thread_id}/messages` | Post Message |
| `GET` | `/watches` | List Watches |
| `POST` | `/watches` | Create Watch |
| `DELETE` | `/watches/{watch_id}` | Delete Watch |
| `PATCH` | `/watches/{watch_id}` | Patch Watch |
| `GET` | `/workspace` | Get Workspace |
| `PATCH` | `/workspace` | Update Workspace |
