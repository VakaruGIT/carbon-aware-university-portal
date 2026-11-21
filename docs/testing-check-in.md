# Testing the QR check-in

How to check attendance end to end (decisions 038–040): automated tests, one laptop, a real
phone, and the API alone. Steps 1–3 need no cluster.

## 1. Automated tests (no cluster)

```sh
cd services/attendance-service && uv run pytest -q     # codes, check-in rules, sessions (Docker for Postgres)
cd services/teacher-ui && npm test                     # attendance page, QR link
cd services/student-ui && npm test                     # check-in page, login then check-in
cd deploy/tests && uv run pytest -q                    # charts, gateway routes, UI copy rule
```

## 2. Prepare the cluster (once)

```sh
make up                       # a new cluster: everything, including attendance-service
make seed SEED_PASSWORD=adminadmin
make passwords                # the logins
```

On a cluster made **before** attendance-service existed, `make up` skips Postgres; run once:

```sh
make postgres-up              # database attendance + Secret postgres-attendance
make attendance-secrets       # Secret attendance-qr-key
make gateway-up               # routes /api/attendance/...
make deploy SERVICE=attendance-service
make deploy SERVICE=teacher-ui && make deploy SERVICE=student-ui
```

Pick a seed teacher and one of their students: log in to `https://teacher.localhost:8443` as a
seed teacher (any `firstname.lastname@example.com` of a teacher, password `adminadmin`); the
Attendance tab lists their classes. A student of that class is any student enrolled in the
course (the student's Timetable tab shows the class).

## 3. One laptop, two browser windows

1. Window 1 (normal): `https://teacher.localhost:8443` → teacher → **Attendance** → **Start
   check-in**. The QR changes every 10 s; "Present: 0 of N".
2. Window 2 (private, so the logins do not mix): `https://student.localhost:8443`, log in as a
   student of that class.
3. In window 1, copy the **Open check-in link** under the QR and open it in window 2 within 20 s.
   Expected: "You are checked in"; window 1 shows "Present: 1 of N" within 5 s.
4. Open the same link again → "You are already checked in".
5. Wait 30 s and open the old link → "The code changed. Scan the code on the screen again."
6. A student of another programme → "You are not on the list of this class."
7. Window 1: **End check-in** → "Check-in closed"; a fresh link in window 2 → "This check-in is
   closed."

## 4. A real phone (same Wi-Fi)

The phone must reach the laptop: same Wi-Fi, and a network that lets devices talk to each other
(university Wi-Fi often does not: use the phone's hotspot and connect the laptop to it).

1. On the laptop: `make phone` (or `make phone PHONE_IP=192.168.1.23` if it picks the wrong
   address). It prints two links and keeps running; leave the terminal open.
2. Laptop browser: open the printed teacher link `https://teacher.<ip>.sslip.io:9443`, accept the
   certificate warning, log in as the teacher, **Start check-in**.
3. Phone: open the camera, point it at the QR, tap the link. Accept the certificate warning once.
   Log in as the student. If the login took longer than 20 s: "The code changed", scan again.
   Expected: "You are checked in"; the teacher screen counts up.
4. Scan again later in the session → "already checked in", no login (the student stays logged in
   on the phone, decision 040).
5. `Ctrl+C` in the terminal: the portal is on `127.0.0.1` only again. `make phone-off` removes
   the extra host names from the charts.

Not working? `curl -k https://student.<ip>.sslip.io:9443/health` from the laptop must answer;
the phone must be able to open `https://<ip>:9443` (a 404 page from Traefik is fine). If the
phone cannot:

- **Laptop firewall** (Linux with ufw): it blocks port 9443. Run `sudo ufw allow 9443/tcp` for the
  test and `sudo ufw delete allow 9443/tcp` afterwards.
- **The Wi-Fi isolates devices** (eduroam does): use the phone's hotspot, connect the laptop to it
  and run `make phone` again, because the laptop's IP address changes.

Last run: Linux laptop and a real phone, 2026-11-07, sections 3–5 passed. Not tried live yet:
logout across tabs and section 6.

## 5. The API alone (no browser)

Through the gateway, with a teacher and a student of one of their classes:

```sh
H="--resolve teacher.localhost:8443:127.0.0.1 --resolve student.localhost:8443:127.0.0.1 -k -s"
T=https://teacher.localhost:8443/api; S=https://student.localhost:8443/api
login() { curl $H -X POST "$1/auth/login" -H 'Content-Type: application/json' \
  -d "{\"email\":\"$2\",\"password\":\"adminadmin\"}" | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])'; }
TT=$(login $T teacher.email@example.com); ST=$(login $S student.email@example.com)
CLASS=<class id from: curl $H "$T/schedule/classes?teacher_id=<teacher person id>" -H "Authorization: Bearer $TT">
SESSION=$(curl $H -X POST "$T/attendance/sessions" -H "Authorization: Bearer $TT" \
  -H 'Content-Type: application/json' -d "{\"class_id\":\"$CLASS\"}" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
CODE=$(curl $H "$T/attendance/sessions/$SESSION/code" -H "Authorization: Bearer $TT" | python3 -c 'import json,sys; print(json.load(sys.stdin)["code"])')
curl $H -X POST "$S/attendance/check-ins" -H "Authorization: Bearer $ST" \
  -H 'Content-Type: application/json' -d "{\"code\":\"$CODE\"}"          # 201
```

The same `POST` again gives `409 already_checked_in`; a changed character in `CODE` gives `422
invalid_code`.

## 6. Critical service: a region move during check-ins

With `make up DEMO=1` (60 s minimum stay), start a check-in, then `POST /override` on
carbon-service (see the demo script) so another region becomes the cleanest. `make status`:
the two `attendance-service` pods move, `attendance-service-anchor` stays in `central`. Check-ins
sent in a loop during the move all answer (0 failed requests).
