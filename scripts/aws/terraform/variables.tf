variable "aws_region" {
  description = "AWS region for the EC2 instance and artifact bucket."
  type        = string
  default     = "us-east-1"
}

variable "image_path" {
  description = "Absolute path to the Docker image archive tagged dsa:deployment."
  type        = string

  validation {
    condition     = fileexists(var.image_path)
    error_message = "Build the DSA Docker image and save it as an archive before planning or applying."
  }
}

variable "allowed_cidr" {
  description = "Canonical IPv4 CIDR permitted to access CloudFront."
  type        = string

  validation {
    condition     = try(cidrnetmask(var.allowed_cidr) != "" && cidrsubnet(var.allowed_cidr, 0, 0) == var.allowed_cidr && var.allowed_cidr != "0.0.0.0/0", false)
    error_message = "Set DSA_ALLOWED_CIDR to a canonical, restricted IPv4 CIDR, such as 203.0.113.10/32."
  }
}

variable "instance_type" {
  description = "An x86_64 T-family EC2 instance with enough memory for DSA and MySQL."
  type        = string
  default     = "t3.medium"
}
