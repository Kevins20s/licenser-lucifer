# Lucifer License System

The FastAPI license API and Discord owner bot run together and use MongoDB Atlas. The Lucifer Lua client uses the Lucifer account username, so buyers do not enter a license key.

## Owner workflow

1. In Discord, an owner runs /activate username:<Lucifer account username> to allow one account.
2. The buyer runs the script normally; its license check sends getUsername() to POST /validate-user.
3. To remove access, an owner runs /revoke username:<Lucifer account username>.

Username matching ignores letter case. Each Lucifer username has one active license record. If a buyer changes their Lucifer account, revoke the old username and activate the new one.

The earlier key-based endpoint remains available for compatibility. New scripts should use /validate-user and should not ask buyers to enter a key.

## Lucifer Lua client check

Add the check in the original source after the buyer-editable config and before the soilfarm logic. Include the check inside the encrypted payload with the protected logic, so it is not left as editable plaintext. Leave only the config outside encryption.

~~~lua
local licenseHttp = HttpClient.new()
licenseHttp:setMethod(Method.post)
licenseHttp.url = "https://discord-ai-support-production-7e43b17a.up.railway.app/validate-user"
licenseHttp.headers["Content-Type"] = "application/json"
licenseHttp.content = string.format('{"username":"%s"}', getUsername())

local licenseResponse = licenseHttp:request()
if licenseResponse.error ~= 0 or licenseResponse.status ~= 200 then
    print("This Lucifer account is not activated.")
    return
end
~~~

This is a client-side check. Encrypting Lua can discourage casual copying, but a determined user can inspect or alter client code and imitate a username request. Do not treat it as tamper-proof protection.

## Run locally

1. Create a MongoDB Atlas database and a Discord application/bot. Invite the bot with the applications.commands scope.
2. Copy .env.example to .env, fill in its values, and load them into your shell. Never commit .env. Set DISCORD_OWNER_IDS to your numeric Discord user ID or comma-separated IDs.
3. Install dependencies with python -m pip install -r requirements.txt.
4. Run the combined API and bot: uvicorn main:app --host 0.0.0.0 --port 8000.
5. Use /activate and /revoke in Discord as an owner. Use /revoke-key only to revoke an old key-based license.

The username API is POST /validate-user with JSON {"username":"your-lucifer-account"}. API docs are at /docs; health is /health.

## Deploy on Railway

1. Create one Railway service from this GitHub repository and branch main.
2. Set the service start command to uvicorn main:app --host 0.0.0.0 --port $PORT.
3. Add MONGODB_URI, DATABASE_NAME, OWNER_API_KEY, DISCORD_BOT_TOKEN, and DISCORD_OWNER_IDS as Railway Variables. Keep real secrets in Railway Variables, not GitHub.
4. Generate a public domain for the service so clients can call the API.
5. Configure Atlas Network Access for the service's outbound IPs or a suitable private networking path.

The API and Discord bot share one Railway service and restart together. The service must keep running for both to remain online.
