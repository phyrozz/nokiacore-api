FROM jrottenberg/ffmpeg:6.0-alpine

RUN apk add --no-cache python3 py3-pip && pip3 install boto3

WORKDIR /app
COPY convert.py .

ENTRYPOINT ["python3", "convert.py"]
