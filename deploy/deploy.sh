#!/usr/bin/env bash
# Usage: ALLOWED_CIDR=203.0.113.7/32 CERT_ARN=arn:aws:acm:... ./deploy/deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."
: "${ALLOWED_CIDR:?Set ALLOWED_CIDR to the address range that may open the app}"
if [[ -z "${CERT_ARN:-}" && "${ALLOW_HTTP:-}" != 1 ]]; then
  echo "Set CERT_ARN for HTTPS, or ALLOW_HTTP=1 for a test with sample data only." >&2; exit 1
fi
export TF_VAR_api_allowed_cidrs="${TF_VAR_api_allowed_cidrs:-[\"$ALLOWED_CIDR\"]}"

terraform -chdir=deploy/terraform init
terraform -chdir=deploy/terraform apply
out() { terraform -chdir=deploy/terraform output -raw "$1"; }
REGION=$(out region); REPO=$(out repository_url)
export IMAGE="$REPO:$(date +%Y%m%d%H%M%S)" ALLOWED_CIDR CERT_ARN="${CERT_ARN:-}"

aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "${REPO%%/*}"
docker build --platform linux/amd64 -t "$IMAGE" .
docker push "$IMAGE"
aws eks update-kubeconfig --region "$REGION" --name "$(out cluster_name)"

manifest() { envsubst '$IMAGE $ALLOWED_CIDR $CERT_ARN' < deploy/k8s/app.yaml; }
if [[ -n "$CERT_ARN" ]]; then manifest; else manifest | sed '/certificateARNs/d'; fi | kubectl apply -f -
kubectl -n cvgen rollout status deployment/cvgen --timeout=10m
echo "Load balancer address (can take a few minutes):"
kubectl -n cvgen get ingress cvgen
