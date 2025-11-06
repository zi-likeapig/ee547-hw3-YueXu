#!/usr/bin/env bash
# Usage: ./deploy.sh <key_file> <ec2_public_ip>
set -euo pipefail

if [ $# -ne 2 ]; then
  echo "Usage: $0 <key_file> <ec2_public_ip>"
  exit 1
fi

KEY_FILE="$1"
EC2_IP="$2"
SSH_USER="ubuntu"  
REMOTE_DIR="/home/${SSH_USER}/problem2"
TABLE_NAME="arxiv-papers"
REGION="us-west-2"

echo "➡️  Deploying to ${SSH_USER}@${EC2_IP}"

ssh -i "$KEY_FILE" ${SSH_USER}@"$EC2_IP" "mkdir -p ${REMOTE_DIR}"

scp -i "$KEY_FILE" \
  api_server.py query_papers.py load_data.py requirements.txt papers.json \
  ${SSH_USER}@"$EC2_IP":"${REMOTE_DIR}/"

ssh -i "$KEY_FILE" ${SSH_USER}@"$EC2_IP" bash -lc "
  set -euo pipefail
  cd ${REMOTE_DIR}

  if [ ! -d venv ]; then
    python3 -m venv venv
  fi
  source venv/bin/activate

  python -m pip install -q -U pip
  python -m pip install -q -r requirements.txt

  pkill -f 'api_server.py' || true

  nohup python api_server.py 8080 --table ${TABLE_NAME} --region ${REGION} > server.log 2>&1 &

  echo ' Server started on :8080'
"
echo " Deploy finished. Try:"
echo " curl \"http://${EC2_IP}:8080/papers/recent?category=cs.LG&limit=5\""
