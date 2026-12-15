# Scenario Runner UI

Web UI for **image 3** (`assets/devtool-scenario-runner.svg`). After deploy:

1. Submit runs to the control Lambda with stack, path count, chunk size.
2. Poll job status from Batch / Step Functions / ECS APIs.
3. Capture browser view for the `run_id` cited in `article.md` Section 7.

Stack: React + API Gateway + Lambda (or App Runner) — implement when Terraform outputs API URL.