Review Terraform changes without applying them.

Check:
- accidental NAT Gateway, interface endpoint, ALB, RDS, EFS, or always-on compute,
- public S3 access,
- IAM `*` actions/resources,
- missing log/S3/ECR retention,
- secrets entering state,
- missing variable validation,
- Batch public-IP/network assumptions,
- recurring hourly costs,
- destructive replacement.

Run `terraform fmt -check` and `terraform validate` where possible. Produce minimal fixes and a concise cost-impact summary.
