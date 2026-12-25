locals {
  region   = get_env("AWS_REGION", "us-east-1")
  jar_path = get_env("AI_STOCK_JAR", "${get_repo_root()}/ai-stock/target/ai-stock-0.0.1-SNAPSHOT.jar")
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
  jar_path      = local.jar_path
  instance_type = get_env("AI_STOCK_INSTANCE_TYPE", "t3.micro")
}
