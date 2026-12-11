# API contract

All application requests use the same origin. All mutation requests require `Content-Type: application/json`, `X-Flame-Request: 1`, and an `Origin` equal to `APP_ORIGIN`. The browser sets Origin automatically. Authentication uses the server-set `flame_access` and `flame_refresh` cookies. Do not manually handle tokens in the frontend. Errors return `{ "error": "message" }` and validation failures can contain `fields` without raw input.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness/version |
| GET | `/api/ready` | Configuration/database readiness |
| POST | `/api/register` | Register adult profile; confirmation required |
| POST | `/api/login` | Verified email sign-in |
| POST | `/api/refresh` | Rotate session cookies |
| POST | `/api/logout` | Revoke local session and clear cookies |
| GET | `/api/me` | Current private profile or null |
| PATCH | `/api/profile` | Replace editable profile fields; birth date unchanged |
| GET | `/api/discover` | Up to 30 reciprocal eligible profiles |
| POST | `/api/swipe` | Like/pass; return mutual match if applicable |
| GET | `/api/matches` | Latest 100 matches with last message |
| GET | `/api/matches/{mid}/messages?before=ID` | Up to 100 messages and older-page flag |
| POST | `/api/matches/{mid}/messages` | Send as authenticated participant |
| DELETE | `/api/matches/{mid}` | Unmatch and remove history |
| POST | `/api/block` | Block target and remove match |
| POST | `/api/report` | Record reason and block target |
| POST | `/api/photo` | Base64 JPEG/PNG/WebP upload, max 2 MB |
| GET | `/api/photo/{target}` | Authorized private JPEG retrieval |
| DELETE | `/api/photo` | Remove own photo |
| DELETE | `/api/account` | Password-confirmed Auth account deletion |

All profile, match, sender and message IDs are numeric. The authenticated account's Supabase UUID is private and is not accepted as a request parameter for dating actions. Message timestamps are epoch seconds. Public profiles omit email and birth date; the API returns calculated age only. Mutations are validated with Pydantic. `docs/openapi.json` is generated directly from the application, excluding static routes.
