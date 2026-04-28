import time
import requests
import os
from watchdog.observers.polling import PollingObserver as Observer
from watchdog.events import FileSystemEventHandler
from datetime import datetime

USER_ID = os.getenv("USER_ID")
SYNC_FOLDER = "/app/sync_folder"

BASE_URL = "http://host.docker.internal:5000"

# file_name -> { file_id, last_modified }
LOCAL_DB = {}

# prevent infinite loop
SYNCING_FILES = set()


class SyncHandler(FileSystemEventHandler):

    def on_modified(self, event):
        if event.is_directory:
            return

        file_path = event.src_path
        file_name = os.path.basename(file_path)

        # 🚫 Prevent loop (download-triggered writes)
        if file_name in SYNCING_FILES:
            print(f"[{USER_ID}] Skipping self-trigger for {file_name}")
            SYNCING_FILES.remove(file_name)
            return

        # 🔴 Only userA uploads
        if USER_ID != "userA":
            return

        print(f"[{USER_ID}] Modified {file_name}")

        local_entry = LOCAL_DB.get(file_name)

        # Step 1: Upload
        response = requests.post(
            f"{BASE_URL}/upload",
            json={"file_name": file_name, "user_id": USER_ID}
        )

        if response.status_code != 200:
            print(f"[{USER_ID}] Upload API error:", response.text)
            return

        data = response.json()

        upload_url = data["upload_url"].replace("localhost", "host.docker.internal")
        file_id = data["file_id"]

        with open(file_path, "rb") as f:
            requests.put(upload_url, data=f)

        print(f"[{USER_ID}] Uploaded {file_name}")

        # Step 2: Share with userB
        share_response = requests.post(
            f"{BASE_URL}/share",
            json={
                "file_id": file_id,
                "target_user": "userB"
            }
        )

        print(f"[{USER_ID}] Shared {file_name} with userB")

        # Update local state
        LOCAL_DB[file_name] = {
            "file_id": file_id,
            "last_modified": time.time()  # local timestamp
        }


def poll_cloud():
    time.sleep(3)  # allow backend to be ready

    while True:
        try:
            response = requests.get(
                f"{BASE_URL}/files",
                params={"user_id": USER_ID}
            )

            if response.status_code != 200 or not response.text.strip():
                print(f"[{USER_ID}] Files API issue:", response.text)
                time.sleep(2)
                continue

            try:
                files = response.json()
            except Exception:
                print(f"[{USER_ID}] Invalid JSON:", response.text)
                continue

            if not isinstance(files, list):
                print(f"[{USER_ID}] Unexpected response:", files)
                continue

            for file in files:
                if file.get("status") != "READY":
                    continue

                file_name = file["file_name"]
                file_id = file["file_id"]
                remote_last_modified = file.get("last_modified")

                if not remote_last_modified:
                    print(f"[{USER_ID}] Missing last_modified, skipping")
                    continue


                remote_last_modified = datetime.fromisoformat(remote_last_modified).timestamp()
                local_entry = LOCAL_DB.get(file_name)

                # Skip if already up-to-date
                if local_entry:
                    if local_entry["last_modified"] >= remote_last_modified:
                        continue

                print(f"[{USER_ID}] Syncing {file_name}")

                # Step 1: Download pre-signed URL
                download = requests.get(
                    f"{BASE_URL}/download",
                    params={"file_id": file_id}
                )

                if download.status_code != 200:
                    print(f"[{USER_ID}] Download API error:", download.text)
                    continue

                url = download.json()["download_url"]
                url = url.replace("localhost", "host.docker.internal")

                # Step 2: Download file
                data = requests.get(url).content

                # Mark syncing to avoid loop
                SYNCING_FILES.add(file_name)

                with open(f"{SYNC_FOLDER}/{file_name}", "wb") as f:
                    f.write(data)

                # Update local state
                LOCAL_DB[file_name] = {
                    "file_id": file_id,
                    "last_modified": remote_last_modified
                }

                print(f"[{USER_ID}] Downloaded {file_name}")

        except Exception as e:
            print(f"[{USER_ID}] Polling error:", e)

        time.sleep(5)


print(f"[{USER_ID}] Watching folder: {SYNC_FOLDER}")

observer = Observer()
observer.schedule(SyncHandler(), SYNC_FOLDER, recursive=True)
observer.start()

import threading
threading.Thread(target=poll_cloud, daemon=True).start()

try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    observer.stop()

observer.join()