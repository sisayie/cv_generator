# Deploy to AWS EKS

Needs: AWS CLI (signed in), Terraform 1.9+, Docker with buildx, kubectl, envsubst (gettext).

    ALLOWED_CIDR=<your-ip>/32 CERT_ARN=<acm-certificate-arn> ./deploy/deploy.sh
    ./deploy/destroy.sh     # when finished

- The certificate must be in the same region. Point your domain (CNAME) at the load balancer address.
- The app has no login. Keep ALLOWED_CIDR narrow.
- Region: `TF_VAR_region` (default eu-central-1). Use the same value for every run.
- Terraform state is local (`deploy/terraform/terraform.tfstate`). Keep it, or move it to an S3 backend.
- Costs accrue while it exists: EKS control plane (about USD 73 a month in standard support), nodes plus the Auto Mode fee, NAT gateway and load balancer.
