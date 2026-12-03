# HemaLink AI API

Success: `{"success": true, "data": ...}`  Error: `{"success": false, "error": "message"}`
POST bodies must be JSON. Auth uses an HttpOnly session cookie.
Errors: 400 invalid input, 401 not logged in, 404 not found, 409 conflict, 415 not JSON.

| Method | Endpoint | Login | Parameters | `data` returned |
|---|---|---|---|---|
| GET | /api/options | no | - | groups, areas |
| POST | /api/auth/signup | no | name, email, password (8-128) | name (201) |
| POST | /api/auth/login | no | email, password | name |
| POST | /api/auth/logout | no | `{}` | null |
| GET | /api/auth/me | no | - | name, email or null |
| POST | /api/donors | yes | blood_group, city, area, phone, last_donation?, available, consent=true | null (201) |
| GET | /api/donors/search | no | blood_group, city, area (query) | list: donor_id, blood_group, area, city, distance_km, exact, score |
| POST | /api/requests | yes | patient_group, city, area, hospital, units (1-10), phone | request_id, notified (201) |
| POST | /api/requests/{id}/close | owner | status: fulfilled or cancelled | null |
| POST | /api/matches/{id}/respond | matched donor | response: accepted or declined | null |
| GET | /api/stats | no | - | donors, active_requests, connections, fulfilled |
| GET | /api/dashboard | yes | - | donor, requests, matches, notifications |
| POST | /api/notifications/read | yes | `{}` | null |
