# Fixture: every resource here is expected to PASS all custom policies.

variable "db_password" {
  type      = string
  sensitive = true
}

# CKV_CUSTOM_1 — password comes from a variable, not a literal
resource "aws_db_instance" "good" {
  identifier = "good-db"
  password   = var.db_password

  tags = {
    Owner       = "platform-team"
    Environment = "prod"
  }
}

resource "aws_instance" "good" {
  ami           = "ami-12345678"
  instance_type = "t3.micro"

  tags = {
    Owner       = "platform-team"
    Environment = "prod"
  }
}

# CKV_CUSTOM_5 — egress scoped to the VPC CIDR
resource "aws_security_group" "good" {
  name   = "good-sg"
  vpc_id = "vpc-12345678"

  egress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["10.0.0.0/16"]
  }

  tags = {
    Owner       = "platform-team"
    Environment = "prod"
  }
}

# CKV_CUSTOM_6 — wildcard action, but scoped by a Condition
resource "aws_iam_policy" "good" {
  name = "good-policy"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "s3:*"
        Resource = "arn:aws:s3:::example-bucket/*"
        Condition = {
          StringEquals = {
            "aws:PrincipalTag/Environment" = "prod"
          }
        }
      }
    ]
  })
}
