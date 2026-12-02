import os
import time
from collections import Counter
from datetime import datetime


import boto3
import streamlit as st
from botocore.exceptions import BotoCoreError, ClientError


# Estimated price per request in USD (S3 Standard, eu-west-1: $0.005 per 1,000 PUT and LIST requests)
PRICES = {
   "list_buckets": 0.005 / 1000,
   "put_object": 0.005 / 1000,
   "list_objects_v2": 0.005 / 1000,
   "delete_object": 0,
}


# What the app did behind the scenes while drawing the page
under_the_hood = []




def add_under_the_hood(timestamp, service, event, comment):
   under_the_hood.append({"Time": timestamp, "Service": service, "Event": event, "Comment": comment})




def display_under_the_hood():
   with st.expander("Under the hood"):
       st.dataframe(under_the_hood, hide_index=True)




st.set_page_config(page_title="My S3 buckets", page_icon="🪣")
st.title("🪣 My S3 buckets")


# Stop with an error if an environment variable is missing
required = ["APP_USERNAME", "APP_PASSWORD", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_DEFAULT_REGION"]
missing = [name for name in required if not os.environ.get(name)]
if missing:
   st.error(f"Missing environment variables: {', '.join(missing)}")
   st.stop()


# Log in with the username and password from the environment variables
username = st.text_input("Username")
password = st.text_input("Password", type="password")
if username != os.environ["APP_USERNAME"] or password != os.environ["APP_PASSWORD"]:
   st.stop()


# boto3 reads AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY and AWS_DEFAULT_REGION from the environment
try:
   s3 = boto3.client("s3")
   start = time.perf_counter()
   response = s3.list_buckets()
   latency_ms = (time.perf_counter() - start) * 1000
   est_cost = PRICES["list_buckets"]
   add_under_the_hood(
       datetime.now(), "s3", "list_buckets",
       f"request ID {response['ResponseMetadata']['RequestId']}, {latency_ms:.0f} ms, ~${est_cost:.6f}",
   )
except (ClientError, BotoCoreError) as e:
   st.error(f"Could not list the buckets: {e}")
   st.stop()


buckets = response["Buckets"]
st.metric("Buckets", len(buckets))


st.subheader("Buckets created per day")
st.bar_chart(Counter(bucket["CreationDate"].date() for bucket in buckets))


# 1. Pick a bucket
if not buckets:
   st.info("No buckets found.")
   display_under_the_hood()
   st.stop()


bucket_name = st.selectbox("Bucket", [bucket["Name"] for bucket in buckets])


# 2. Upload a file
uploaded_file = st.file_uploader("Choose a file")
if uploaded_file is not None and st.button("Upload"):
   try:
       start = time.perf_counter()
       put_response = s3.put_object(
           Bucket=bucket_name,
           Key=uploaded_file.name,
           Body=uploaded_file.getvalue(),
       )
       latency_ms = (time.perf_counter() - start) * 1000
       est_cost = PRICES["put_object"]
       add_under_the_hood(
           datetime.now(), "s3", "put_object",
           f"request ID {put_response['ResponseMetadata']['RequestId']}, {latency_ms:.0f} ms, ~${est_cost:.6f}",
       )
       st.success(f"Uploaded {uploaded_file.name} to {bucket_name}")
   except (ClientError, BotoCoreError) as e:
       st.error(f"Could not upload the file: {e}")


# 3. List the files in the selected bucket
st.subheader(f"Files in {bucket_name}")
table_area = st.container()  # the table is filled in below, after the delete step
files = []
listed = False
try:
   start = time.perf_counter()
   objects_response = s3.list_objects_v2(Bucket=bucket_name)
   latency_ms = (time.perf_counter() - start) * 1000
   est_cost = PRICES["list_objects_v2"]
   add_under_the_hood(
       datetime.now(), "s3", "list_objects_v2",
       f"request ID {objects_response['ResponseMetadata']['RequestId']}, {latency_ms:.0f} ms, ~${est_cost:.6f}",
   )
   files = objects_response.get("Contents", [])  # an empty bucket has no "Contents" key
   listed = True
except (ClientError, BotoCoreError) as e:
   st.error(f"Could not list the files: {e}")


# Bonus: delete a file
if files:
   st.subheader("Delete a file")
   file_to_delete = st.selectbox("File", [f["Key"] for f in files])
   if st.button("Delete"):
       try:
           start = time.perf_counter()
           delete_response = s3.delete_object(Bucket=bucket_name, Key=file_to_delete)
           latency_ms = (time.perf_counter() - start) * 1000
           est_cost = PRICES["delete_object"]
           add_under_the_hood(
               datetime.now(), "s3", "delete_object",
               f"request ID {delete_response['ResponseMetadata']['RequestId']}, {latency_ms:.0f} ms, ~${est_cost:.6f}",
           )
           files = [f for f in files if f["Key"] != file_to_delete]  # so the table is already up to date
           st.success(f"Deleted {file_to_delete} from {bucket_name}")
       except (ClientError, BotoCoreError) as e:
           st.error(f"Could not delete the file: {e}")


# Fill the table placeholder, now that the file list is final
if listed:
   with table_area:
       if files:
           st.dataframe(
               [
                   {"Name": f["Key"], "Size (bytes)": f["Size"], "Last modified": f["LastModified"]}
                   for f in files
               ],
               hide_index=True,
           )
       else:
           st.info("This bucket is empty.")
display_under_the_hood()
