import asyncio
import hashlib
import os
import secrets
from contextlib import asynccontextmanager

import discord
from discord import app_commands
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from pymongo import MongoClient

MONGO_URI = os.environ["MONGODB_URI"]
DATABASE_NAME = os.getenv("DATABASE_NAME", "lucifer_license")
OWNER_API_KEY = os.environ["OWNER_API_KEY"]
DISCORD_BOT_TOKEN = os.environ["DISCORD_BOT_TOKEN"]
DISCORD_OWNER_IDS = {
    int(value.strip())
    for value in os.environ["DISCORD_OWNER_IDS"].split(",")
    if value.strip()
}
client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
database = client[DATABASE_NAME]
licenses = database.licenses
username_licenses = database.username_licenses
licenses.create_index("key_hash", unique=True)
username_licenses.create_index("username_norm", unique=True)
bot = discord.Client(intents=discord.Intents.default())
tree = app_commands.CommandTree(bot)


def digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create_license(buyer: str) -> str:
    key = "LUC-" + secrets.token_urlsafe(32)
    licenses.insert_one({"key_hash": digest(key), "buyer": buyer, "active": True, "username": None})
    return key


def revoke_license(key: str) -> bool:
    result = licenses.update_one({"key_hash": digest(key)}, {"$set": {"active": False}})
    return result.matched_count > 0


def normalize_username(username: str) -> str:
    normalized = username.strip().casefold()
    if not normalized:
        raise HTTPException(status_code=422, detail="Username cannot be empty")
    return normalized


def activate_username(username: str) -> bool:
    display_name = username.strip()
    normalized = normalize_username(display_name)
    existing = username_licenses.find_one({"username_norm": normalized})
    username_licenses.update_one(
        {"username_norm": normalized},
        {"$set": {"username": display_name, "active": True}},
        upsert=True,
    )
    return existing is None or not existing.get("active", False)


def revoke_username(username: str) -> bool:
    normalized = normalize_username(username)
    result = username_licenses.update_one(
        {"username_norm": normalized, "active": True},
        {"$set": {"active": False}},
    )
    return result.matched_count > 0


def is_discord_owner(interaction: discord.Interaction) -> bool:
    return interaction.user.id in DISCORD_OWNER_IDS


@tree.command(name="activate", description="Activate one Lucifer account username")
@app_commands.describe(username="Lucifer account username to allow")
async def activate_command(interaction: discord.Interaction, username: str):
    if not is_discord_owner(interaction):
        await interaction.response.send_message("Owner only.", ephemeral=True)
        return
    try:
        was_new = activate_username(username)
    except HTTPException as error:
        await interaction.response.send_message(error.detail, ephemeral=True)
        return
    state = "activated" if was_new else "already active"
    await interaction.response.send_message(
        f"Username **{username.strip()}** is {state}.", ephemeral=True
    )


@tree.command(name="revoke", description="Revoke one Lucifer account username")
@app_commands.describe(username="Lucifer account username to block")
async def revoke_command(interaction: discord.Interaction, username: str):
    if not is_discord_owner(interaction):
        await interaction.response.send_message("Owner only.", ephemeral=True)
        return
    try:
        revoked = revoke_username(username)
    except HTTPException as error:
        await interaction.response.send_message(error.detail, ephemeral=True)
        return
    if not revoked:
        await interaction.response.send_message("Active username not found.", ephemeral=True)
        return
    await interaction.response.send_message(
        f"License for **{username.strip()}** revoked.", ephemeral=True
    )


@tree.command(name="revoke-key", description="Revoke a legacy license key")
@app_commands.describe(license_key="The complete license key")
async def revoke_key_command(interaction: discord.Interaction, license_key: str):
    if not is_discord_owner(interaction):
        await interaction.response.send_message("Owner only.", ephemeral=True)
        return
    if not revoke_license(license_key):
        await interaction.response.send_message("License not found.", ephemeral=True)
        return
    await interaction.response.send_message("Legacy key revoked.", ephemeral=True)


@bot.event
async def on_ready():
    await tree.sync()
    print(f"Discord bot ready as {bot.user}")


@asynccontextmanager
async def lifespan(_: FastAPI):
    client.admin.command("ping")
    bot_task = asyncio.create_task(bot.start(DISCORD_BOT_TOKEN))
    try:
        yield
    finally:
        await bot.close()
        if not bot_task.done():
            bot_task.cancel()
        await asyncio.gather(bot_task, return_exceptions=True)
        client.close()


app = FastAPI(title="Lucifer License API", version="2.0.0", lifespan=lifespan)


def owner_only(x_owner_key: str | None = Header(default=None)):
    if not x_owner_key or not secrets.compare_digest(x_owner_key, OWNER_API_KEY):
        raise HTTPException(status_code=403, detail="Owner authorization required")


class Activation(BaseModel):
    buyer: str = Field(min_length=1, max_length=100)


class UsernameLicense(BaseModel):
    username: str = Field(min_length=1, max_length=100)


class Validation(BaseModel):
    key: str = Field(min_length=16, max_length=200)
    username: str = Field(min_length=1, max_length=100)


@app.get("/health")
def health():
    client.admin.command("ping")
    return {"status": "ok"}


@app.post("/owner/activate", dependencies=[Depends(owner_only)])
def owner_activate(data: UsernameLicense):
    was_new = activate_username(data.username)
    return {
        "status": "activated" if was_new else "already_active",
        "username": data.username.strip(),
    }


@app.post("/owner/revoke/{username}", dependencies=[Depends(owner_only)])
def owner_revoke(username: str):
    if not revoke_username(username):
        raise HTTPException(status_code=404, detail="Active username not found")
    return {"status": "revoked", "username": username}


@app.post("/validate-user")
def validate_user(data: UsernameLicense):
    normalized = normalize_username(data.username)
    record = username_licenses.find_one({"username_norm": normalized, "active": True})
    if not record:
        raise HTTPException(status_code=401, detail="Username is not licensed")
    return {"valid": True, "username": record["username"]}


# Keep the previous key endpoint available for existing integrations.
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


@app.post("/owner/activate-key", dependencies=[Depends(owner_only)])
def owner_activate_key(data: Activation):
    key = create_license(data.buyer)
    return {"buyer": data.buyer, "license_key": key}


@app.post("/owner/revoke-key/{key}", dependencies=[Depends(owner_only)])
def owner_revoke_key(key: str):
    if not revoke_license(key):
        raise HTTPException(status_code=404, detail="License not found")
    return {"status": "revoked"}
