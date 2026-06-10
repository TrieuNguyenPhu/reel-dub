# Architecture

ReelDub is a low-traffic SaaS that localizes user-authorized videos into Vietnamese.

## Request path

```text
Browser ──Cognito JWT──► API Gateway HTTP API ──► Lambda (apps/api)
   │                                              │
   │                                              ├─ DynamoDB (users, jobs)
   │                                              └─ Batch SubmitJob
   │
   └──presigned PUT/GET──► private S3 media bucket
```

## Processing path

```text
AWS Batch (Fargate) ──► video-processor worker
  1. Validate media (FFprobe)
  2. Extract audio
  3. Amazon Transcribe
  4. Amazon Translate
  5. Vietnamese TTS (external HTTP provider)
  6. Generate ASS subtitles
  7. Mix dubbed timeline + FFmpeg render
  8. Upload artifacts; conditional DynamoDB status updates
```

## Object layout

All media and intermediates stay under:

```text
users/{userId}/jobs/{jobId}/input/...
users/{userId}/jobs/{jobId}/work/...
users/{userId}/jobs/{jobId}/output/dubbed.mp4
```

API and worker adapters must never expose internal keys to clients. Downloads use short-lived presigned GET URLs.

## Cost posture

- DynamoDB On-Demand
- Batch Fargate (public subnets + public IP; no NAT)
- Finite CloudWatch log retention
- S3 lifecycle on `users/` plus legacy top-level prefixes
- AWS Budget alarm in monitoring module

## Explicit non-goals

NAT Gateway, interface VPC endpoints, EKS, RDS, ALB, EFS, OpenSearch, MediaConvert, GPU workers.
