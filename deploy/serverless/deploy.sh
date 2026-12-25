#!/usr/bin/env bash
# Usage: ./deploy/serverless/deploy.sh   
set -euo pipefail
cd "$(dirname "$0")/../.."
export TF_VAR_image_tag="$(date +%Y%m%d%H%M%S)"
tf() { terraform -chdir=deploy/serverless "$@"; }

tf init
tf apply -target=aws_ecr_repository.app   # the image needs somewhere to go first
REPO=$(tf output -raw repository_url); REGION=${TF_VAR_region:-us-east-1}

aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "${REPO%%/*}"
docker buildx build --platform linux/amd64 --provenance=false -f deploy/serverless/Dockerfile \
  -t "$REPO:$TF_VAR_image_tag" --push .
tf apply
echo "App: $(tf output -raw url)"
echo "Stripe webhook: $(tf output -raw url)stripe/webhook"
echo "User pool: $(tf output -raw user_pool_id)"
