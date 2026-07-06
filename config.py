import os
from dotenv import load_dotenv

load_dotenv()

# Secrets
TOKEN = os.getenv("DISCORD_TOKEN")

# Server Configurations (Replace with your actual Discord IDs)
GUILD_ID = 1369055307665375374        # Your ER:LC Server Guild ID
SESSION_LOG_CHANNEL_ID = 1387429494255648899  # Channel where session pings go
MOD_LOG_CHANNEL_ID = 1522870372427628656     # Channel for bans/warns/promotions

# Staff Role IDs for Permission Checks
STAFF_ROLE_ID = 1387429340924612789   # Minimum role to use staff commands
ADMIN_ROLE_ID = 1522995571416236193   # Minimum role for high-tier moderation