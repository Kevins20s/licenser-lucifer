# Lucifer License System

Separate Python license API and Discord owner bot backed by MongoDB Atlas. License keys are stored as SHA-256 hashes. Each key can bind once to the first username that validates it; later username changes are rejected. Owners can activate and revoke keys through Discord commands.

## Run locally

1. Create a MongoDB Atlas database and allow connections from your development machine. Create a Discord application/bot and invite it with the `applications.commands` scope.
2. Copy `.env.example` to `.env`, set real values, and load them into your shell (do not commit `.env`). Set `DISCORD_OWNER_IDS` to your numeric Discord user ID or comma-separated IDs.
3. Install dependencies with `python -m pip install -r requirements.txt`.
4. Start API: `uvicorn main:app --host 0.0.0.0 --port 8000`. Start the bot in a second terminal: `python bot.py`.
5. In Discord, run `/activate buyer:<name>` as an owner. The license is returned ephemerally. Run `/revoke license_key:<key>` to revoke it.

Client validation: `POST /validate` with JSON `{"key":"LUC-...","username":"your-username"}`. API docs are at `/docs`; health is `/health`.

## Deploy on Railway

1. Push this project to a new private GitHub repository. Do not add `.env` or real credentials.
2. In Railway, create a project from that GitHub repository and add two services from the same repo.
3. API service start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`. Add `MONGODB_URI`, `DATABASE_NAME`, and `OWNER_API_KEY`; generate a public domain and set `LICENSE_API_URL` in the bot service to that domain.
4. Bot service start command: `python bot.py`. Add `DISCORD_BOT_TOKEN`, `DISCORD_OWNER_IDS`, `OWNER_API_KEY`, `LICENSE_API_URL`, `MONGODB_URI`, and `DATABASE_NAME`.
5. Configure Atlas Network Access for Railway's outbound connections. For an initial deployment, Atlas may require `0.0.0.0/0`; use strong database credentials and restrict access where your Atlas plan/network setup allows.

The API and bot are independent Railway services. Redeploy each when code changes. Keep secrets in Railway Variables and rotate them if exposed.
