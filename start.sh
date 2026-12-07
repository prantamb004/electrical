#!/bin/bash
set -e

cd "$(dirname "$0")"

# Start MySQL 8.4 if it is not already listening
if ! ss -lntp 2>/dev/null | grep -q ':3306 '; then
  mysqld_safe --user=mysql >/var/log/mysql/mysqld_safe.log 2>&1 &
  for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    if ss -lntp 2>/dev/null | grep -q ':3306 '; then
      break
    fi
    sleep 1
  done
fi

# Start the Flask API on port 3001 in the background
cd backend
python3 app.py &
BACKEND_PID=$!
cd ..

# Stop the backend when the frontend exits
trap "kill $BACKEND_PID 2>/dev/null" EXIT

sleep 1

# Start the Vite dev server (exposed preview port)
cd frontend
npm run dev
