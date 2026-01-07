# NokiaCore API

A serverless backend application for the NokiaCore video conversion service. This API handles file uploads, triggers video conversion jobs, and manages status tracking. It utilizes AWS Lambda for the API layer and AWS ECS (Fargate) for processing heavy video conversion tasks using FFmpeg.

## Architecture

- **API Layer**: AWS Lambda + API Gateway (Serverless Framework)
- **Processing**: AWS ECS Fargate (Docker + FFmpeg)
- **Storage**: AWS S3 (Input and Output buckets)
- **Language**: Python 3.13

## Features

- **Upload Management**: Generates presigned S3 URLs for secure direct-to-bucket uploads.
- **Video Conversion**: Converts `.mp4` files to `.3gp` format (H.263 video / AMR-NB audio) to mimic old Nokia phone recordings.
- **Job Status**: Tracks the status of conversion tasks running on ECS.
- **Scalable**: Uses serverless and containerized architecture to handle varying loads.

## Endpoints

- `POST /upload-url`: Get a presigned URL to upload an MP4 file.
- `POST /convert`: Start a conversion job for an uploaded file.
- `GET /status/{taskArn}`: Check the status of a conversion job.

## Environment Variables

The application relies on several environment variables for configuration. Some are used during deployment (e.g., via `deploy-ecs.ps1` or `serverless.yml`), and others are used at runtime.

### Deployment / Local Config
```bash
AWS_PROFILE=   # AWS CLI profile to use
REGION=        # AWS Region (e.g., ap-southeast-1)
SERVICE=       # Service name (e.g., nokiacore-encoder)
ECR_REPO=      # URI of the ECR repository for the encoder image
CLUSTER=       # ECS Cluster name
LOG_GROUP=     # CloudWatch Log Group for ECS tasks
```

### Runtime (Lambda & ECS)
```bash
INPUT_BUCKET=  # S3 bucket for uploaded MP4 files
OUTPUT_BUCKET= # S3 bucket for converted 3GP files
```

> **Note**: The Serverless configuration (`serverless.yml`) also fetches ECS configuration (Cluster, Task Definition, Subnets, Security Groups) from AWS Systems Manager (SSM) Parameter Store.

## Development

### Prerequisites
- Python 3.13
- Node.js & NPM (for Serverless Framework)
- Docker
- AWS CLI configured

### Deployment

1. **Configure Environment**:
   Create a `.env` file based on the environment variables list above.

2. **Deploy ECS Infrastructure**:
   Run the `deploy-ecs.ps1` script to build the Docker image, push it to ECR, create the ECS Cluster, and register the Task Definition.
   ```powershell
   ./deploy-ecs.ps1
   ```

3. **Deploy API & SSM Config**:
   Run the `deploy.ps1` script to update SSM parameters and deploy the Serverless application.
   ```powershell
   ./deploy.ps1
   ```
   > **Important**: The script will prompt you to manually set the `/nokiacore/ecs/subnets` and `/nokiacore/ecs/securityGroup` parameters in AWS Systems Manager (SSM) Parameter Store. These are required for the ECS tasks to launch in your VPC.
