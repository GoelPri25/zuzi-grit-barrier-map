#!/usr/bin/env bash
# Connects the gateway Android phone (SMS Gateway for Android, Local Server mode) to Zuzi over USB.
# No Wi-Fi or internet needed. Run again after unplugging the phone.
#
#   scripts/connect-phone.sh
#
# Needs in .env: SMSGATE_MODE=local, SMSGATE_USER, SMSGATE_PASS (from the app's Local Server screen).
set -euo pipefail
cd "$(dirname "$0")/.."

envval() { grep -E "^$1=" .env | head -1 | cut -d= -f2- || true; }
USER_=$(envval SMSGATE_USER); PASS_=$(envval SMSGATE_PASS)
if [ -z "$USER_" ] || [ -z "$PASS_" ]; then
  echo "✗ Add SMSGATE_USER= and SMSGATE_PASS= to .env (shown on the app's Local Server screen)."; exit 1
fi

echo "1. Phone on USB"
if ! adb get-state >/dev/null 2>&1; then
  echo "✗ No phone found. Plug it in, turn on USB debugging and tap Allow on the phone."; adb devices; exit 1
fi
echo "  ✓ $(adb shell getprop ro.product.model | tr -d '\r')"

echo "2. Cable links"
adb reverse tcp:8077 tcp:8077 >/dev/null   # phone 127.0.0.1:8077 -> Zuzi on this laptop (incoming texts)
adb forward tcp:8080 tcp:8080 >/dev/null   # laptop 127.0.0.1:8080 -> the phone's SMS API (replies)
echo "  ✓ phone → Zuzi and Zuzi → phone"

echo "3. SMS Gateway app"
code=$(curl -s -o /dev/null -w "%{http_code}" -u "$USER_:$PASS_" --max-time 5 http://127.0.0.1:8080/health || true)
if [ "$code" != "200" ]; then
  echo "✗ The app didn't answer (HTTP $code). In the app: Local Server on, tap Start. Check the username/password."; exit 1
fi
echo "  ✓ app is running"

echo "4. Zuzi"
if ! curl -s -o /dev/null --max-time 3 http://127.0.0.1:8077/api/version; then
  echo "✗ Zuzi isn't running. Start it: .venv/bin/uvicorn app.main:app --port 8077"; exit 1
fi
echo "  ✓ Zuzi is running"

echo "5. Incoming texts → Zuzi"
hook='{"url":"http://127.0.0.1:8077/sms/smsgate","event":"sms:received"}'
existing=$(curl -s -u "$USER_:$PASS_" --max-time 5 http://127.0.0.1:8080/webhooks || true)
if echo "$existing" | grep -q '127.0.0.1:8077/sms/smsgate'; then
  echo "  ✓ already registered"
else
  out=$(curl -s -w " HTTP %{http_code}" -u "$USER_:$PASS_" -H "Content-Type: application/json" -d "$hook" \
        --max-time 5 http://127.0.0.1:8080/webhooks || true)
  case "$out" in *"HTTP 20"*) echo "  ✓ registered";; *) echo "✗ Couldn't register the webhook: $out"; exit 1;; esac
fi

echo
echo "Ready. Text the gateway phone's number from the tester phone and wait about 15-30 seconds for the reply."
echo "In the app, also switch off Settings → Webhooks → 'Require Internet connection' for fully offline use."
