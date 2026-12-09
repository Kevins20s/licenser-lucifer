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
licenses = client[DATABASE_NAME].licenses
licenses.create_index("key_hash", unique=True)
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


def is_discord_owner(interaction: discord.Interaction) -> bool:
    return interaction.user.id in DISCORD_OWNER_IDS


@tree.command(name="activate", description="Create a buyer license")
@app_commands.describe(buyer="Buyer name or identifier")
async def activate_command(interaction: discord.Interaction, buyer: str):
    if not is_discord_owner(interaction):
        await interaction.response.send_message("Owner only.", ephemeral=True)
        return
    key = create_license(buyer)
    await interaction.response.send_message(f"License for **{buyer}**: {key}", ephemeral=True)


@tree.command(name="revoke", description="Revoke a buyer license")
@app_commands.describe(license_key="The complete license key")
async def revoke_command(interaction: discord.Interaction, license_key: str):
    if not is_discord_owner(interaction):
        await interaction.response.send_message("Owner only.", ephemeral=True)
        return
    if not revoke_license(license_key):
        await interaction.response.send_message("License not found.", ephemeral=True)
        return
    await interaction.response.send_message("License revoked.", ephemeral=True)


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


app = FastAPI(title="Lucifer License API", version="1.0.0", lifespan=lifespan)


def owner_only(x_owner_key: str | None = Header(default=None)):
    if not x_owner_key or not secrets.compare_digest(x_owner_key, OWNER_API_KEY):
        raise HTTPException(status_code=403, detail="Owner authorization required")


class Activation(BaseModel):
    buyer: str = Field(min_length=1, max_length=100)


class Validation(BaseModel):
    key: str = Field(min_length=16, max_length=200)
    username: str = Field(min_length=1, max_length=100)


@app.get("/health")
def health():
    client.admin.command("ping")
    return {"status": "ok"}


@app.post("/owner/activate", dependencies=[Depends(owner_only)])
def activate(data: Activation):
    key = create_license(data.buyer)
    return {"buyer": data.buyer, "license_key": key}


@app.post("/owner/revoke/{key}", dependencies=[Depends(owner_only)])
def revoke(key: str):
    if not revoke_license(key):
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
