#!/usr/bin/env bash
set -e

# Make sure we are in the script directory
CWD="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$CWD"

echo "============================================="
echo "Building JobWingman-Resume-Evaluator Docker Image..."
echo "============================================="
docker build -t jobwingman-resume-evaluator .

echo ""
echo "============================================="
echo "Starting Docker Container on http://localhost:8000 ..."
echo "============================================="
# Run container with host network mode to reach host's Ollama instance,
# or direct matching of localhost ports.
docker run --rm -it -p 8000:8000 --env-file .env jobwingman-resume-evaluator
