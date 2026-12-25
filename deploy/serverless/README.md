# Serverless deployment with accounts

Needs: AWS CLI (signed in), Terraform 1.9+, Docker with buildx.

    ./deploy/serverless/deploy.sh

People sign up and sign in on Cognito's pages (the "Sign up" link is on the sign-in page).

## Payments (Stripe, start in test mode)

1. Deploy once, and note the printed webhook address.
2. In Stripe: create a product with a recurring price; add a webhook to that address for
   `customer.subscription.created`, `.updated` and `.deleted`; switch on the customer portal.
3. Create `deploy/serverless/terraform.tfvars` (never commit it):

       stripe_secret_key     = "sk_test_..."
       stripe_webhook_secret = "whsec_..."
       stripe_price_id       = "price_..."

4. Deploy again.

## Access without payment

    aws cognito-idp admin-add-user-to-group --user-pool-id <pool id> --username <email> --group-name subscribers

The user then signs out and in again. Removal takes effect at the next sign-in (at most 8 hours).

## Notes

- Secrets are in the Terraform state file and an encrypted SSM parameter.
- Cognito's built-in email sender has a low daily limit; connect Amazon SES before launch.
- Deleting a user: remove them in Cognito, delete their DynamoDB item and cancel in Stripe.
- `terraform destroy` needs deletion protection on the user pool switched off first.
