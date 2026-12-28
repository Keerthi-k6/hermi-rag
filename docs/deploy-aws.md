# Deploy to AWS (untested)

**Nobody has run these steps for this project.** AWS App Runner is
[closed to new customers](https://docs.aws.amazon.com/apprunner/latest/dg/apprunner-availability-change.html), and AWS
recommends Amazon ECS Express Mode. Checked against the AWS docs on 2026-12-28.

Set `HERMI_API_KEYS` first: Express Mode creates a public URL by default. The server also rejects unknown `Host`
headers, including those of load balancer health checks. Once authentication is in front of it, set
`HERMI_ALLOWED_HOSTS='["*"]'`.

1. Push the image to Amazon ECR.
2. Create the task execution and infrastructure roles from the
   [Express Mode guide](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-getting-started.html).
3. Create the service. Leaving `HERMI_QDRANT_URL` unset runs Qdrant in the process, which is enough for this corpus.

```sh
aws ecs create-express-gateway-service \
  --service-name hermi-rag \
  --execution-role-arn arn:aws:iam::<account>:role/ecsTaskExecutionRole \
  --infrastructure-role-arn arn:aws:iam::<account>:role/ecsInfrastructureRoleForExpressServices \
  --primary-container '{"image":"<account>.dkr.ecr.<region>.amazonaws.com/hermi-rag:latest","containerPort":8000}' \
  --cpu 2 --memory 4 \
  --health-check-path /api/health \
  --monitor-resources
```

Keep LLM keys in AWS Secrets Manager, not in plain environment variables. Each new task downloads the models at
startup; bake them into the image if that is too slow. Existing App Runner customers can use the same image and port.
