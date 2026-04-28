from flask import Flask, request, jsonify
import boto3
import uuid
from datetime import datetime 
from boto3.dynamodb.conditions import Key

AWS_URL = "http://localhost:4566"
BUCKET_NAME = "my-bucket"
AWS_ACCESS_KEY_ID="test"
AWS_SECRET_ACCESS_KEY="test"
REGION_NAME="us-east-1"
s3_client = boto3.client(
    "s3",
    endpoint_url=AWS_URL, # localstack url
    aws_access_key_id=AWS_ACCESS_KEY_ID,
    aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
    region_name=REGION_NAME
)

dynamodb = boto3.resource(
    "dynamodb",
    endpoint_url=AWS_URL,
    aws_access_key_id=AWS_ACCESS_KEY_ID,
    aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
    region_name=REGION_NAME
)

table = dynamodb.Table("files")
user_files_table = dynamodb.Table("user_files")
app = Flask(__name__)

@app.route("/upload",methods=["POST"])
def upload():
    file_name = request.json.get("file_name")
    user_id = request.json.get("user_id")
    file_id = str(uuid.uuid4())
    if not file_name:
        return jsonify({"error": "file_name is required"}) , 400
    
    # Generate unique file key
    file_key = f"uploads/{file_id}_{file_name}"

    # save metadata (initial state)
    table.put_item(
        Item={
            "file_id":file_id,
            "file_name":file_name,
            "s3_key":file_key,
            "status":"UPLOADING",
            "user_id":user_id,
            "created_at":datetime.utcnow().isoformat(),
            "last_modified": datetime.utcnow().isoformat()
        }
    )
    user_files_table.put_item(
        Item={
            "user_id": user_id,
            "file_id": file_id
        }
    )

    presigned_url = s3_client.generate_presigned_url(
        "put_object",
        Params = {
            "Bucket": BUCKET_NAME,
            "Key": file_key
        },
        ExpiresIn = 3600
    )

    return jsonify({
        "upload_url":presigned_url,
        "file_key":file_key,
        "file_id":file_id
    })

@app.route("/download",methods=["GET"])
def download():
    file_id = request.args.get("file_id")
    print(file_id)
    if not file_id:
        return jsonify({"error":"file_id is required"}) , 400
    
    try:
        #1. fetch from dynamodb
        response = table.get_item(Key={"file_id":file_id})
        if "Item" not in response:
            return jsonify({"error":"file not found"}), 404
        item = response["Item"]

        #2. check status
        if item["status"] != "READY":
            return jsonify({
                "error":"file not ready yet",
                "status": item["status"]
            }), 400
        
        # generate pre-signed GET url
        presigned_url = s3_client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": BUCKET_NAME,
                "Key": item["s3_key"]
            },
            ExpiresIn = 3600
        )
        return jsonify({
            "download_url": presigned_url
        })
    except Exception as e:
        return jsonify({"error":str(e)}), 500

@app.route("/files",methods=["GET"])
def list_files():
    user_id = request.args.get("user_id")

    # response = table.scan()

    # get file_ids user has access to
    response = user_files_table.query(
        KeyConditionExpression=Key("user_id").eq(user_id)
    )

    file_ids = [item["file_id"] for item in response["Items"]]

    # files = [
    #     item for item in response.get("Items",[])       # to be made more efficient later
    #     if item.get("user_id") == user_id
    # ]
     # fetch file metadata
    files = []
    for fid in file_ids:
        res = table.get_item(Key={"file_id": fid})
        if "Item" in res:
            files.append(res["Item"])

    return jsonify(files)

@app.route("/share", methods=["POST"])
def share():
    file_id = request.json.get("file_id")
    target_user = request.json.get("target_user")

    if not file_id or not target_user:
        return jsonify({"error": "missing fields"}), 400

    user_files_table.put_item(
        Item={
            "user_id": target_user,
            "file_id": file_id
        }
    )

    return jsonify({"message": "file shared"})

@app.route("/upload/complete",methods=["POST"])
def markcomplete():
    file_id = request.json.get("file_id")

    if not file_id:
        return jsonify({"error":"file_id required"}), 400

    # update status
    table.update_item(
        Key={"file_id": file_id},
        UpdateExpression="SET #s = :val",
        ExpressionAttributeNames={"#s":"status"},
        ExpressionAttributeValues={":val":"READY"}
    )

    return jsonify({"message":"file marked as READY"})

if __name__ == "__main__":
    app.run(debug=True,port=5000)