# DEMO ONLY — deliberately insecure. Used to exercise the PR delta scanner.
resource "aws_s3_bucket" "demo_insecure" {
  bucket = "delta-scan-demo-bucket"
}

resource "aws_s3_bucket_public_access_block" "demo_insecure" {
  bucket                  = aws_s3_bucket.demo_insecure.id
  block_public_acls       = false
  block_public_policy     = false
  ignore_public_acls      = false
  restrict_public_buckets = false
}
