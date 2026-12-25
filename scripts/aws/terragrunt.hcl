locals {
  region     = get_env("AWS_REGION", "us-east-1")
  image_path = replace(get_env("DSA_IMAGE_PATH", "${get_terragrunt_dir()}/dsa-image.tar"), "\\", "/")
}

terraform {
  source = "${get_terragrunt_dir()}/terraform"
}

# Keep state outside Terragrunt's disposable cache.
generate "backend" {
  path      = "backend.tf"
  if_exists = "overwrite_terragrunt"
  contents  = <<-EOF
    terraform {
      backend "local" {
        path = "${get_terragrunt_dir()}/state/terraform.tfstate"
      }
    }
  EOF
}

inputs = {
  aws_region    = local.region
  image_path    = local.image_path
  allowed_cidr  = get_env("DSA_ALLOWED_CIDR", "")
  instance_type = get_env("DSA_INSTANCE_TYPE", "t3.medium")
}
