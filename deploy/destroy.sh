#!/usr/bin/env bash
# Removes the load balancer first, so the network can be deleted afterwards.
set -euo pipefail
cd "$(dirname "$0")/terraform"
aws eks update-kubeconfig --region "$(terraform output -raw region)" --name "$(terraform output -raw cluster_name)"
kubectl delete ingress cvgen -n cvgen --ignore-not-found --wait
kubectl delete ingressclass cvgen --ignore-not-found
echo "Check in the EC2 console that the load balancer is gone, then confirm below."
TF_VAR_api_allowed_cidrs="${TF_VAR_api_allowed_cidrs:-[]}" terraform destroy
