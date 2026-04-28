#!/bin/bash

set -e

echo "🚀 Setting up LocalStack Dropbox Infra..."

# Config
BUCKET_NAME="my-bucket"
TABLE_NAME="files"
QUEUE_NAME="file-upload-queue"
FUNCTION_NAME="process-upload"
REGION="us-east-1"
ACCOUNT_ID="000000000000"

QUEUE_URL="http://localhost:4566/${ACCOUNT_ID}/${QUEUE_NAME}"
QUEUE_ARN="arn:aws:sqs:${REGION}:${ACCOUNT_ID}:${QUEUE_NAME}"

echo "📦 Creating S3 bucket..."
awslocal s3 mb s3://$BUCKET_NAME || true

echo "📊 Creating DynamoDB table..."
awslocal dynamodb create-table \
  --table-name $TABLE_NAME \
  --attribute-definitions AttributeName=file_id,AttributeType=S \
  --key-schema AttributeName=file_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST || true

echo "📬 Creating SQS queue..."
awslocal sqs create-queue --queue-name $QUEUE_NAME || true

echo "🔔 Configuring S3 → SQS notification..."
awslocal s3api put-bucket-notification-configuration \
  --bucket $BUCKET_NAME \
  --notification-configuration "{
    \"QueueConfigurations\": [
      {
        \"QueueArn\": \"$QUEUE_ARN\",
        \"Events\": [\"s3:ObjectCreated:*\"] 
      }
    ]
  }"

echo "⚙️ Packaging Lambda..."
zip function.zip lambda_function.py > /dev/null

echo "🚀 Creating Lambda function..."
awslocal lambda create-function \
  --function-name $FUNCTION_NAME \
  --runtime python3.10 \
  --handler lambda_function.handler \
  --zip-file fileb://function.zip \
  --role arn:aws:iam::000000000000:role/lambda-role \
  --timeout 10 || true

echo "🔗 Connecting SQS → Lambda..."
awslocal lambda create-event-source-mapping \
  --function-name $FUNCTION_NAME \
  --batch-size 1 \
  --event-source-arn $QUEUE_ARN || true

echo "✅ Setup complete!"