import hashlib
import os
import secrets
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from pymongo import MongoClient

MONGO_URI = os.environ["MONGODB_URI"]
DATABASE_NAME = os.getenv("DATABASE_NAME", "lucifer_license")
OWNER_API_KEY = os.environ["OWNER_API_KEY"]
client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
licenses = client[DATABASE_NAME].licenses
licenses.create_index("key_hash", unique=True)


@asynccontextmanager
async def lifespan(_: FastAPI):
    client.admin.command("ping")
    yield
    client.close()


app = FastAPI(title="Lucifer License API", version="1.0.0", lifespan=lifespan)


def owner_only(x_owner_key: str | None = Header(default=None)):
    if not x_owner_key or not secrets.compare_digest(x_owner_key, OWNER_API_KEY):
        raise HTTPException(status_code=403, detail="Owner authorization required")


class Activation(BaseModel):
    buyer: str = Field(min_length=1, max_length=100)


class Validation(BaseModel):
    key: str = Field(min_length=16, max_length=200)
    username: str = Field(min_length=1, max_length=100)


def digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


@app.get("/health")
def health():
    client.admin.command("ping")
    return {"status": "ok"}


@app.post("/owner/activate", dependencies=[Depends(owner_only)])
def activate(data: Activation):
    key = "LUC-" + secrets.token_urlsafe(32)
    licenses.insert_one({"key_hash": digest(key), "buyer": data.buyer, "active": True, "username": None})
    return {"buyer": data.buyer, "license_key": key}


@app.post("/owner/revoke/{key}", dependencies=[Depends(owner_only)])
def revoke(key: str):
    result = licenses.update_one({"key_hash": digest(key)}, {"$set": {"active": False}})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="License not found")
    return {"status": "revoked"}


@app.post("/validate")
def validate(data: Validation):
    record = licenses.find_one({"key_hash": digest(data.key)})
    if not record or not record.get("active"):
        raise HTTPException(status_code=401, detail="Invalid or revoked license")
    if record.get("username") is None:
        licenses.update_one({"_id": record["_id"], "username": None}, {"$set": {"username": data.username}})
        record = licenses.find_one({"_id": record["_id"]})
    if record.get("username") != data.username:
        raise HTTPException(status_code=403, detail="License is bound to another username")
    return {"valid": True, "buyer": record["buyer"], "username": record["username"]}
