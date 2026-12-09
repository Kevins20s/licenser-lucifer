import os

import discord
import httpx
from discord import app_commands

TOKEN = os.environ["DISCORD_BOT_TOKEN"]
API_URL = os.environ["LICENSE_API_URL"].rstrip("/")
OWNER_IDS = {int(value.strip()) for value in os.environ["DISCORD_OWNER_IDS"].split(",") if value.strip()}
OWNER_API_KEY = os.environ["OWNER_API_KEY"]
intents = discord.Intents.default()
bot = discord.Client(intents=intents)
tree = app_commands.CommandTree(bot)


def is_owner(interaction: discord.Interaction) -> bool:
    return interaction.user.id in OWNER_IDS


@tree.command(name="activate", description="Create a buyer license")
@app_commands.describe(buyer="Buyer name or identifier")
async def activate(interaction: discord.Interaction, buyer: str):
    if not is_owner(interaction):
        await interaction.response.send_message("Owner only.", ephemeral=True)
        return
    async with httpx.AsyncClient(timeout=15) as session:
        response = await session.post(f"{API_URL}/owner/activate", headers={"X-Owner-Key": OWNER_API_KEY}, json={"buyer": buyer})
    if response.is_success:
        await interaction.response.send_message(f"License for **{buyer}**: `{response.json()['license_key']}`", ephemeral=True)
    else:
        await interaction.response.send_message(f"API error ({response.status_code}).", ephemeral=True)


@tree.command(name="revoke", description="Revoke a buyer license")
@app_commands.describe(license_key="The complete license key")
async def revoke(interaction: discord.Interaction, license_key: str):
    if not is_owner(interaction):
        await interaction.response.send_message("Owner only.", ephemeral=True)
        return
    async with httpx.AsyncClient(timeout=15) as session:
        response = await session.post(f"{API_URL}/owner/revoke/{license_key}", headers={"X-Owner-Key": OWNER_API_KEY})
    message = "License revoked." if response.is_success else f"Could not revoke license ({response.status_code})."
    await interaction.response.send_message(message, ephemeral=True)


@bot.event
async def on_ready():
    await tree.sync()
    print(f"Bot ready as {bot.user}")


bot.run(TOKEN)
