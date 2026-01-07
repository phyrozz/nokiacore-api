import os
import json
import uuid
import boto3
from botocore.config import Config
import logging
import traceback
from urllib.parse import unquote

# SETUP LOGGING
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(job_id)s] %(filename)s:%(lineno)d - %(message)s"
)
logger = logging.getLogger(__name__)

# ENVIRONMENT VARIABLES
INPUT_BUCKET = os.environ["INPUT_BUCKET"]
OUTPUT_BUCKET = os.environ["OUTPUT_BUCKET"]
ECS_CLUSTER = os.environ["ECS_CLUSTER"]
ECS_TASK_DEFINITION = os.environ["ECS_TASK_DEFINITION"]
ECS_SUBNETS = os.environ["ECS_SUBNETS"].split(",")
ECS_SECURITY_GROUP = os.environ["ECS_SECURITY_GROUP"]

# AWS CLIENTS
s3 = boto3.client(
    "s3",
    region_name="ap-southeast-1",
    config=Config(signature_version="s3v4"),
)
ecs = boto3.client("ecs")

# Helper function to inject job_id into logs
def log_with_id(level, msg, job_id="N/A"):
    extra = {"job_id": job_id}
    if level == "info":
        logger.info(msg, extra=extra)
    elif level == "warning":
        logger.warning(msg, extra=extra)
    elif level == "error":
        logger.error(msg, extra=extra)
    elif level == "debug":
        logger.debug(msg, extra=extra)


# /upload-url
def create_upload_url(event, context):
    job_id = str(uuid.uuid4())
    try:
        body = json.loads(event.get("body", "{}"))
        file_size = body.get("size")
        file_type = body.get("type")

        # avoid filename injection. Only allow MP4 files
        if file_type != "video/mp4":
            return {
                "statusCode": 400,
                "body": json.dumps({
                    "error": "Only MP4 files are allowed",
                    "jobId": job_id
                }),
                "headers": {"Access-Control-Allow-Origin": "*", "Content-Type": "application/json"},
            }

        # file size limit: 800MB
        MAX_SIZE = 800 * 1024 * 1024  # 800 MB
        if not file_size or file_size > MAX_SIZE:
            return {
                "statusCode": 400,
                "body": json.dumps({
                    "error": "File exceeds 800MB limit",
                    "jobId": job_id
                }),
                "headers": {"Access-Control-Allow-Origin": "*", "Content-Type": "application/json"},
            }

        file_id = str(uuid.uuid4())
        filename = f"uploads/{file_id}.mp4"

        url = s3.generate_presigned_url(
            ClientMethod="put_object",
            Params={"Bucket": INPUT_BUCKET, "Key": filename, "ContentType": "video/mp4"},
            ExpiresIn=300,
        )

        log_with_id("info", f"Generated upload URL for {filename}", job_id)
        return {
            "statusCode": 200,
            "body": json.dumps({"uploadUrl": url, "key": filename, "jobId": job_id}),
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Headers": "Content-Type",
                "Access-Control-Allow-Methods": "OPTIONS,POST,GET,PUT,DELETE"
            },
        }

    except Exception as e:
        log_with_id("error", f"Error generating upload URL: {str(e)}", job_id)
        log_with_id("debug", traceback.format_exc(), job_id)
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e), "jobId": job_id}),
            "headers": {"Access-Control-Allow-Origin": "*", "Content-Type": "application/json"},
        }


# /convert
def start_conversion(event, context):
    job_id = str(uuid.uuid4())
    try:
        body = json.loads(event.get("body") or "{}")
        input_key = body["key"]
        quality = body.get("quality", "cif")

        log_with_id("info", f"Starting conversion: input_key={input_key}, quality={quality}", job_id)

        # Run ECS task -> convert.py
        response = ecs.run_task(
            cluster=ECS_CLUSTER,
            launchType="FARGATE",
            taskDefinition=ECS_TASK_DEFINITION,
            networkConfiguration={
                "awsvpcConfiguration": {
                    "subnets": ECS_SUBNETS,
                    "securityGroups": [ECS_SECURITY_GROUP],
                    "assignPublicIp": "ENABLED",
                }
            },
            overrides={
                "containerOverrides": [
                    {
                        "name": "ffmpeg",
                        "environment": [
                            {"name": "INPUT_KEY", "value": input_key},
                            {"name": "QUALITY", "value": quality},
                            {"name": "JOB_ID", "value": job_id},
                        ],
                    }
                ]
            },
        )

        if not response.get("tasks"):
            raise Exception(f"No tasks started: {json.dumps(response)}")

        task_arn = response["tasks"][0]["taskArn"]
        log_with_id("info", f"ECS task started: {task_arn}", job_id)

        return {
            "statusCode": 200,
            "body": json.dumps({"taskArn": task_arn, "jobId": job_id}),
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Headers": "Content-Type",
                "Access-Control-Allow-Methods": "OPTIONS,POST,GET,PUT,DELETE"
            },
        }

    except Exception as e:
        log_with_id("error", f"Error starting conversion: {str(e)}", job_id)
        log_with_id("debug", traceback.format_exc(), job_id)
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e), "jobId": job_id}),
            "headers": {"Access-Control-Allow-Origin": "*", "Content-Type": "application/json"},
        }


# /status/{taskArn}
def job_status(event, context):
    job_id = event["pathParameters"].get("jobId", "N/A")
    try:
        raw_arn = unquote(event["pathParameters"]["taskArn"])
        task_id = raw_arn.split("/")[-1]
        log_with_id("info", f"Checking status for taskArn={raw_arn}", job_id)

        print(f"Task ARN: {raw_arn}")

        response = ecs.describe_tasks(cluster=ECS_CLUSTER, tasks=[task_id])

        if not response.get("tasks"):
            log_with_id("warning", f"Task not found: {raw_arn}", job_id)
            return {"statusCode": 404, "body": "Task not found"}

        task = response["tasks"][0]
        last_status = task.get("lastStatus", "UNKNOWN")
        body = {"status": last_status}
        log_with_id("info", f"Task status: {last_status}", job_id)

        if last_status == "STOPPED":
            container_envs = task.get("overrides", {}).get("containerOverrides", [])
            input_key = next(
                (c["environment"][0]["value"] for c in container_envs if c["name"]=="ffmpeg"),
                None
            )
            if input_key:
                output_key = input_key.replace("uploads/", "outputs/").replace(".mp4", ".3gp")
                download_url = s3.generate_presigned_url(
                    ClientMethod="get_object",
                    Params={"Bucket": OUTPUT_BUCKET, "Key": output_key},
                    ExpiresIn=3600
                )
                body["downloadUrl"] = download_url
                log_with_id("info", f"Generated download URL for {output_key}", job_id)

        return {"statusCode": 200, "body": json.dumps(body), "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Allow-Methods": "OPTIONS,POST,GET,PUT,DELETE"
        }}

    except Exception as e:
        log_with_id("error", f"Error fetching job status: {str(e)}", job_id)
        log_with_id("debug", traceback.format_exc(), job_id)
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e), "jobId": job_id}),
            "headers": {"Access-Control-Allow-Origin": "*", "Content-Type": "application/json"},
        }
