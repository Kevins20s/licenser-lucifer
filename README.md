# Lucifer License System

The license API and Discord owner bot run together in one Python process and use MongoDB Atlas. License keys are stored as SHA-256 hashes. Each key binds once to the first username that validates it; other usernames are rejected. Owners can activate and revoke keys with Discord commands.

## Run locally

1. Create a MongoDB Atlas database and a Discord application/bot. Invite the bot with the applications.commands scope.
2. Copy .env.example to .env, fill in its values, and load them into your shell. Never commit .env. Set DISCORD_OWNER_IDS to your numeric Discord user ID or comma-separated IDs.
3. Install dependencies with python -m pip install -r requirements.txt.
4. Run the combined API and bot: uvicorn main:app --host 0.0.0.0 --port 8000.
5. In Discord, run /activate buyer:<name> as an owner. The license key is returned ephemerally. Use /revoke license_key:<key> to revoke it.

Client validation uses POST /validate with JSON {"key":"LUC-...","username":"your-username"}. API docs are at /docs; health is /health.

## Deploy on Railway

1. Create one Railway service from this GitHub repository and branch main.
2. Set the service start command to uvicorn main:app --host 0.0.0.0 --port $PORT.
3. Add MONGODB_URI, DATABASE_NAME, OWNER_API_KEY, DISCORD_BOT_TOKEN, and DISCORD_OWNER_IDS as Railway Variables. Keep real secrets in Railway Variables, not GitHub.
4. Generate a public domain for the service so clients can call the API.
5. Configure Atlas Network Access for the service's outbound IPs or a suitable private networking path. Avoid 0.0.0.0/0 for production; Atlas warns that it permits connections from anywhere.

The API and Discord bot share one Railway service and restart together. The service must keep running for both to remain online.
