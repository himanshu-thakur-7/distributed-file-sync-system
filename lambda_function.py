import json
import boto3

dynamodb = boto3.resource(
    "dynamodb",
    endpoint_url="http://localhost:4566",
    aws_access_key_id="test",
    aws_secret_access_key="test",
    region_name="us-east-1"
)

table = dynamodb.Table("files")

def handler(event,context):
    for record in event["Records"]:
        body = json.loads(record["body"])
         # Skip non-S3 events
        if "Records" not in body:
            print("Skipping non-S3 event:", body)
            continue

        for s3_record in body["Records"]:
            key = s3_record["s3"]["object"]["key"]

            # extract file id from key
            file_id = key.split("/")[1].split("_")[0]

            print(f"processing file_id: {file_id}")

            table.update_item(
                Key= {"file_id":file_id},
                UpdateExpression = "SET #s = :val",
                ExpressionAttributeNames={"#s":"status"},
                ExpressionAttributeValues={":val":"READY"}
            )
    return {"status":"done"}
