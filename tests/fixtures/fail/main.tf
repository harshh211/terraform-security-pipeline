# Fixture: every resource here is expected to FAIL a custom policy.

# CKV_CUSTOM_1 — hardcoded literal on a sensitive attribute
# CKV_CUSTOM_2 — no tags at all
resource "aws_db_instance" "bad" {
  identifier = "bad-db"
  password   = "SuperSecret123!"
}

# CKV_CUSTOM_2 — tags present but Environment missing
resource "aws_instance" "bad" {
  ami           = "ami-12345678"
  instance_type = "t3.micro"

  tags = {
    Owner = "platform-team"
  }
}

# CKV_CUSTOM_5 — egress open to the world
resource "aws_security_group" "bad" {
  name   = "bad-sg"
  vpc_id = "vpc-12345678"

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Owner       = "platform-team"
    Environment = "test"
  }
}

# CKV_CUSTOM_6 — wildcard Allow with no Condition
resource "aws_iam_policy" "bad" {
  name = "bad-policy"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "s3:*"
        Resource = "*"
      }
    ]
  })
}
