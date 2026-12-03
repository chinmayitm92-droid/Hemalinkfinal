# HemaLink AI

## Run
    pip install -r requirements.txt
    python app.py
Open http://127.0.0.1:5000 . The database `hemalink.db` is created automatically and starts empty.

## Test
    python -m unittest discover tests

## Demo flow
1. Sign up as a donor and save a donor profile.
2. In a private/incognito window, sign up as a requester and submit an emergency request in the same city.
3. Donor accepts from the dashboard; the requester sees the donor's phone in notifications.

## Team split
- Frontend: `templates/`, `static/`
- Backend: `app.py`, `tests/`
- Agree changes through `API.md`.

## Before real use
Prototype only. Needs phone/email and hospital verification, rate limiting, CSRF tokens, HTTPS, a production server,
a fixed SECRET_KEY environment variable (otherwise logins reset on restart) and medical and legal review.
