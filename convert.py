import os
import boto3
import subprocess
import sys
import tempfile
import logging
import traceback

# LOGGING SETUP
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(filename)s:%(lineno)d - %(message)s"
)
logger = logging.getLogger(__name__)

# ENVIRONMENT VARIABLES
INPUT_BUCKET = os.environ.get("INPUT_BUCKET")
OUTPUT_BUCKET = os.environ.get("OUTPUT_BUCKET")
INPUT_KEY = os.environ.get("INPUT_KEY")
QUALITY = os.environ.get("QUALITY", "cif").lower()

s3 = boto3.client("s3")

if not INPUT_KEY:
    logger.error("INPUT_KEY environment variable not set")
    sys.exit(1)

# DETERMINE OUTPUT KEY
filename = os.path.basename(INPUT_KEY)
file_id = os.path.splitext(filename)[0]
output_key = f"outputs/{file_id}.3gp"

# FFmpeg settings based on quality
ffmpeg_settings = {
    "cif": {
        "scale": "352:288",
        "v_bitrate": "256k",
        "framerate": "15",
        "a_bitrate": "12.2k"
    },
    "qcif": {
        "scale": "176:144",
        "v_bitrate": "64k",
        "framerate": "10",
        "a_bitrate": "6.6k"
    }
}

try:
    settings = ffmpeg_settings.get(QUALITY)
    if not settings:
        logger.warning(f"Unknown quality '{QUALITY}', defaulting to CIF")
        settings = ffmpeg_settings["cif"]
except Exception as e:
    logger.error(f"Error determining FFmpeg settings: {str(e)}")
    logger.debug(traceback.format_exc())
    sys.exit(1)

# WORK IN TEMP DIRECTORY
try:
    with tempfile.TemporaryDirectory() as tmpdir:
        local_input = os.path.join(tmpdir, filename)
        local_output = os.path.join(tmpdir, f"{file_id}.3gp")

        # Download input from S3
        logger.info(f"Downloading s3://{INPUT_BUCKET}/{INPUT_KEY} -> {local_input}")
        s3.download_file(INPUT_BUCKET, INPUT_KEY, local_input)

        # Build FFmpeg command
        ffmpeg_cmd = [
            "ffmpeg",
            "-threads", "0",
            "-i", local_input,
            "-vf", f"scale={settings['scale']}:flags=bilinear",
            "-c:v", "h263",
            "-b:v", settings["v_bitrate"],
            "-r", settings["framerate"],
            "-c:a", "amr_nb",
            "-b:a", settings["a_bitrate"],
            "-ar", "8000",
            "-ac", "1",
            local_output
        ]

        logger.info("Running FFmpeg:")
        logger.info(" ".join(ffmpeg_cmd))

        # Run FFmpeg and capture errors
        result = subprocess.run(ffmpeg_cmd, capture_output=True, text=True)
        if result.returncode != 0:
            logger.error(f"FFmpeg failed with return code {result.returncode}")
            logger.error("FFmpeg stdout:\n" + result.stdout)
            logger.error("FFmpeg stderr:\n" + result.stderr)
            raise subprocess.CalledProcessError(result.returncode, ffmpeg_cmd)

        # Upload output to S3
        logger.info(f"Uploading {local_output} -> s3://{OUTPUT_BUCKET}/{output_key}")
        s3.upload_file(local_output, OUTPUT_BUCKET, output_key)

        logger.info("Conversion complete!")

except Exception as e:
    logger.error(f"Unhandled error: {str(e)}")
    logger.debug(traceback.format_exc())
    sys.exit(1)
