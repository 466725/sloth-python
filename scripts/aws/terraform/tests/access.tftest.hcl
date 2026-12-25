mock_provider "aws" {}

mock_provider "aws" {
  alias = "global"
}

mock_provider "random" {}

variables {
  image_path = "versions.tf"
}

run "restricted_ipv4" {
  command = plan

  providers = {
    aws        = aws
    aws.global = aws.global
    random     = random
  }

  variables {
    allowed_cidr = "203.0.113.10/32"
  }

  assert {
    condition     = aws_cloudfront_distribution.app.is_ipv6_enabled == false
    error_message = "The IPv4 allowlist requires IPv4-only CloudFront."
  }

  assert {
    condition     = length(aws_wafv2_web_acl.app.default_action[0].block) == 1 && aws_wafv2_ip_set.allowed.addresses == toset([var.allowed_cidr])
    error_message = "WAF must block by default and allow only the configured CIDR."
  }
}

run "reject_open_network" {
  command = plan

  variables {
    allowed_cidr = "0.0.0.0/0"
  }

  expect_failures = [var.allowed_cidr]
}

run "reject_ipv6" {
  command = plan

  variables {
    allowed_cidr = "2001:db8::/32"
  }

  expect_failures = [var.allowed_cidr]
}

run "reject_noncanonical_network" {
  command = plan

  variables {
    allowed_cidr = "203.0.113.10/24"
  }

  expect_failures = [var.allowed_cidr]
}
