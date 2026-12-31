# Google Cloud authentication review

Prefer workload identity federation or approved service account impersonation. Trace Application Default Credentials and any provider impersonation to the effective principal. The active gcloud CLI login can differ from the credentials used by Terraform.

Verify the target project, permissions and backend access separately. Avoid service account key files. Keep tokens out of logs and stop on a mismatch. This is a review exercise only.
