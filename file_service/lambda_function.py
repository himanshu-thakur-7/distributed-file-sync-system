import json
import boto3
import urllib.parse
import traceback

dynamodb = boto3.resource(
    "dynamodb",
    endpoint_url="http://localstack:4566",
    aws_access_key_id="test",
    aws_secret_access_key="test",
    region_name="us-east-1"
)

table = dynamodb.Table("files")

def handler(event, context):
    print("=== LAMBDA INVOKED ===")
    print("Full event:", json.dumps(event))

    for record in event.get("Records", []):
        try:
            print("Processing SQS record:", record)

            body = json.loads(record["body"])
            print("Parsed body:", body)

            if "Records" not in body:
                print("Skipping non-S3 event:", body)
                continue

            for s3_record in body["Records"]:
                key = urllib.parse.unquote(
                    s3_record["s3"]["object"]["key"]
                )

                print("S3 key:", key)

                file_id = key.split("/")[1].split("_")[0]
                print("Extracted file_id:", file_id)

                response = table.update_item(
                    Key={"file_id": file_id},
                    UpdateExpression="SET #s = :val",
                    ExpressionAttributeNames={"#s": "status"},
                    ExpressionAttributeValues={":val": "READY"}
                )

                print("DynamoDB response:", response)

        except Exception as e:
            print("ERROR OCCURRED")
            print("Error:", str(e))
            print("Traceback:", traceback.format_exc())

    print("=== LAMBDA FINISHED ===")
    return {"status": "done"}