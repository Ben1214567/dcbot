import os
import discord
from discord import app_commands
from discord.ext import commands, tasks
from dotenv import load_dotenv
import sqlite3
import datetime
import aiohttp

# Safely load environment profiles
load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
ERLC_KEY_ENV = os.getenv("ERLC_API_KEY")

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# ⚙️ CONFIGURATION SYSTEM
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
class BotConfig:
    GUILD_ID = 1369055307665375374                 
    SESSION_LOG_CHANNEL_ID = 1387429494255648899   
    MOD_LOG_CHANNEL_ID = 1522870372427628656       
    
    STAFF_ROLE_ID = 1387429340924612789            
    ADMIN_ROLE_ID = 1522995571416236193            
    
    # Securely loaded from .env
    ERLC_API_KEY = ERLC_KEY_ENV if ERLC_KEY_ENV else ""

    # Branding Elements
    EMOJI = "<:BLCRP:1408947285559345162>"
    BANNER_URL = "https://media.discordapp.net/attachments/1522882210817114215/1522985089888424016/SESSIONS.png?ex=6a4c7025&is=6a4b1ea5&hm=47dceffd569804d0e30027eb758ff6cd448c3bee7d83b94cd534a6a54ac587cf&=&format=webp&quality=lossless&width=1730&height=655"

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

class ERLCBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)
        self.status_message_id = None  
        self.status_channel_id = None
        
    async def setup_hook(self):
        conn = sqlite3.connect("database.db")
        cursor = conn.cursor()
        cursor.execute('''CREATE TABLE IF NOT EXISTS promotions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, member_id TEXT, old_rank TEXT, new_rank TEXT, promoter_id TEXT, date TEXT, reason TEXT
        )''')
        cursor.execute('''CREATE TABLE IF NOT EXISTS infractions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, member_id TEXT, type TEXT, moderator_id TEXT, reason TEXT, date TEXT
        )''')
        conn.commit()
        conn.close()
        print("🗄️ SQLite Database setup verified.")

bot = ERLCBot()

@bot.event
async def on_ready():
    print(f"✅ Active: {bot.user} is operational.")
    if not auto_update_status.is_running():
        auto_update_status.start()
    try:
        guild = discord.Object(id=BotConfig.GUILD_ID)
        bot.tree.copy_global_to(guild=guild)
        await bot.tree.sync(guild=guild)
    except Exception as e:
        print(f"❌ Sync error: {e}")

def is_staff():
    def predicate(interaction: discord.Interaction) -> bool:
        return any(role.id in [BotConfig.STAFF_ROLE_ID, BotConfig.ADMIN_ROLE_ID] for role in interaction.user.roles)
    return app_commands.check(predicate)

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 📡 OFFICIAL ER:LC V2 API SYSTEM ACTIONS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
async def fetch_erlc_v2_stats():
    url = "https://api.erlc.gg/v2/server"
    headers = {"server-key": BotConfig.ERLC_API_KEY}
    
    if not BotConfig.ERLC_API_KEY:
        return {"players": "0/0", "status": "Offline (Key Missing)", "queue": "0"}
        
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, params={"Queue": "true"}, timeout=6) as response:
                if response.status == 200:
                    data = await response.json()
                    current = data.get("CurrentPlayers", 0)
                    max_p = data.get("MaxPlayers", 0)
                    is_online = data.get("Online", True)
                    
                    return {
                        "players": f"{current}/{max_p}",
                        "status": "Online" if is_online and current > 0 else "Offline",
                        "queue": str(len(data.get("Queue", []))) if data.get("Queue") else "0"
                    }
    except Exception:
        pass
    return {"players": "0", "status": "Offline", "queue": "0"}

async def send_erlc_command(command_text: str):
    url = "https://api.erlc.gg/v2/server/command"
    headers = {
        "server-key": BotConfig.ERLC_API_KEY,
        "Content-Type": "application/json"
    }
    payload = {"command": command_text}
    
    if not BotConfig.ERLC_API_KEY:
        return False
        
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, headers=headers, json=payload, timeout=6) as response:
                return response.status == 200
    except Exception:
        return False

# Master internal function to handle standard shutdown flow sequences
async def execute_session_shutdown_sequence(staff_member_mention):
    # Execute commands remotely inside Roblox
    await send_erlc_command(":message The server is now shutting down. Thanks for joining us!")
    await send_erlc_command(":kick all")
    
    # Post notice embed to logs/announcements
    announcement_channel = bot.get_channel(BotConfig.SESSION_LOG_CHANNEL_ID)
    if announcement_channel:
        end_embed = discord.Embed(title=f"{BotConfig.EMOJI} Session Concluded", color=discord.Color.red())
        end_embed.description = f"The active roleplay session has been officially brought to a close by {staff_member_mention}.\n\nThank you to everyone who joined! Keep an eye out for our next startup poll."
        end_embed.set_footer(text="Blue Line County Roleplay Systems")
        await announcement_channel.send(embed=end_embed)

    # Forcefully reset status panels to Offline immediately
    if bot.status_message_id and bot.status_channel_id:
        try:
            status_chan = bot.get_channel(bot.status_channel_id)
            status_msg = await status_chan.fetch_message(bot.status_message_id)
            
            off_embed = discord.Embed(title=f"{BotConfig.EMOJI} Server Status", color=discord.Color.red())
            off_embed.description = f"**Last Updated:** <t:{int(datetime.datetime.now().timestamp())}:R>"
            off_embed.add_field(name="Player Count", value="`0/0`", inline=True)
            off_embed.add_field(name="Server Status", value="`Offline`", inline=True)
            off_embed.add_field(name="In Queue", value="`0`", inline=True)
            off_embed.set_footer(text="Blue Line County Roleplay Systems")
            
            off_view = discord.ui.View()
            off_view.add_item(discord.ui.Button(label="Server Offline", style=discord.ButtonStyle.danger, disabled=True))
            await status_msg.edit(embed=off_embed, view=off_view)
        except Exception:
            pass

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# ⏱️ LIVE BACKGROUND LOOP SYSTEM
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
@tasks.loop(seconds=60)
async def auto_update_status():
    if not bot.status_message_id or not bot.status_channel_id:
        return

    try:
        channel = bot.get_channel(bot.status_channel_id)
        if not channel:
            return
            
        message = await channel.fetch_message(bot.status_message_id)
        stats = await fetch_erlc_v2_stats()
        
        embed_color = discord.Color.from_rgb(46, 204, 113) if stats['status'] == "Online" else discord.Color.red()
        
        embed = discord.Embed(title=f"{BotConfig.EMOJI} Server Status", color=embed_color)
        embed.description = f"**Last Updated:** <t:{int(datetime.datetime.now().timestamp())}:R>"
        
        embed.add_field(name="Player Count", value=f"`{stats['players']}`", inline=True)
        embed.add_field(name="Server Status", value=f"`{stats['status']}`", inline=True)
        embed.add_field(name="In Queue", value=f"`{stats['queue']}`", inline=True)
        embed.set_footer(text="Blue Line County Roleplay Systems")
        
        view = discord.ui.View()
        if stats['status'] == "Online":
            view.add_item(discord.ui.Button(label="Server Online", style=discord.ButtonStyle.success, url="https://www.roblox.com/games/2534724415"))
        else:
            view.add_item(discord.ui.Button(label="Server Offline", style=discord.ButtonStyle.danger, disabled=True))
            
        await message.edit(embed=embed, view=view)
    except Exception:
        pass 

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 🗪 SESSIONS MANAGEMENT VIEWS & MODALS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

class SessionStartupView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(discord.ui.Button(label="Join Server", url="https://www.roblox.com/games/2534724415", style=discord.ButtonStyle.link))

class PollRequirementMetView(discord.ui.View):
    def __init__(self, creator_id: int, area: str, voter_mentions: str):
        super().__init__(timeout=None)
        self.creator_id = creator_id
        self.area = area
        self.voter_mentions = voter_mentions

    @discord.ui.button(label="Start Session", style=discord.ButtonStyle.blurple, custom_id="met_start")
    async def start_session(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.creator_id:
            await interaction.response.send_message("❌ Only the staff member who initiated the poll can deploy this session.", ephemeral=True)
            return
            
        announcement_channel = interaction.guild.get_channel(BotConfig.SESSION_LOG_CHANNEL_ID)
        if announcement_channel:
            startup_embed = discord.Embed(title=f"{BotConfig.EMOJI} Session Startup", color=discord.Color.from_rgb(46, 204, 113))
            startup_embed.description = f"An official session has been declared by <@{self.creator_id}>. Join up using the action button below!"
            startup_embed.add_field(name="Area of Play", value=f"`{self.area}`", inline=False)
            startup_embed.add_field(name="Voted to Join", value=self.voter_mentions if self.voter_mentions else "None", inline=False)
            startup_embed.set_image(url=BotConfig.BANNER_URL)
            startup_embed.set_footer(text="Blue Line County Roleplay Systems")
            
            await announcement_channel.send(content="@everyone @Moderation Team", embed=startup_embed, view=SessionStartupView())
            
        await interaction.response.edit_message(content="✅ Session launched successfully.", embed=None, view=None)

    @discord.ui.button(label="Cancel Poll", style=discord.ButtonStyle.secondary, custom_id="met_cancel")
    async def cancel_poll(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not any(r.id in [BotConfig.STAFF_ROLE_ID, BotConfig.ADMIN_ROLE_ID] for r in interaction.user.roles):
            await interaction.response.send_message("❌ Unauthorized.", ephemeral=True)
            return
        await interaction.response.edit_message(content="🛑 Poll has been cancelled.", embed=None, view=None)

class SessionPollView(discord.ui.View):
    def __init__(self, required_votes: int, creator_id: int, area_of_play: str):
        super().__init__(timeout=None)
        self.required_votes = required_votes
        self.creator_id = creator_id
        self.area_of_play = area_of_play
        self.voters = set()

    @discord.ui.button(label="Vote", style=discord.ButtonStyle.success, custom_id="poll_vote_btn")
    async def vote_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id in self.voters:
            await interaction.response.send_message("You have already voted in this active poll!", ephemeral=True)
            return

        self.voters.add(interaction.user.id)
        current_votes = len(self.voters)
        voter_mentions_str = ", ".join([f"<@{uid}>" for uid in self.voters])

        if current_votes >= self.required_votes:
            met_embed = discord.Embed(title=f"{BotConfig.EMOJI} Sessions Management", color=discord.Color.from_rgb(46, 204, 113))
            met_embed.description = f"A session poll was started by <@{self.creator_id}>."
            
            met_embed.add_field(name="Votes Collected", value=f"`{current_votes}`", inline=True)
            met_embed.add_field(name="Votes Required", value=f"`{self.required_votes}`", inline=True)
            met_embed.add_field(name="Area of Play", value=f"`{self.area_of_play}`", inline=True)
            met_embed.add_field(name="Voted to Join", value=voter_mentions_str, inline=False)
            met_embed.set_image(url=BotConfig.BANNER_URL)
            met_embed.set_footer(text="Blue Line County Roleplay Systems")
            
            await interaction.channel.send(content=f"⚠️ <@{self.creator_id}>, vote requirements have been met! You can now start the session.")
            await interaction.response.edit_message(content="@everyone @Moderation Team", embed=met_embed, view=PollRequirementMetView(self.creator_id, self.area_of_play, voter_mentions_str))
        else:
            updated_embed = interaction.message.embeds[0]
            updated_embed.description = f"The Senior High Rank team has decided to cast an SSU vote! Vote if you want an SSU to start.\n*(If you vote, you are required to join.)*\n\n**Initiated by:** <@{self.creator_id}>"
            
            updated_embed.clear_fields()
            updated_embed.add_field(name="Current Progress", value=f"`{current_votes}/{self.required_votes}` Votes", inline=True)
            updated_embed.add_field(name="Area of Play", value=f"`{self.area_of_play}`", inline=True)
            updated_embed.add_field(name="Voted to Join", value=voter_mentions_str, inline=False)
            
            await interaction.response.edit_message(embed=updated_embed, view=self)

class CreatePollModal(discord.ui.Modal, title="Create a session poll"):
    votes_required = discord.ui.TextInput(label="Votes Required *", default="8", placeholder="e.g., 8")
    area_of_play = discord.ui.TextInput(label="Area of Play", default="Entire Map", placeholder="Select an area of play", required=False)

    async def on_submit(self, interaction: discord.Interaction):
        announcement_channel = interaction.guild.get_channel(BotConfig.SESSION_LOG_CHANNEL_ID)
        if not announcement_channel:
            await interaction.response.send_message("❌ Error: Target session route channel missing.", ephemeral=True)
            return

        try:
            req_votes = int(self.votes_required.value)
        except ValueError:
            await interaction.response.send_message("❌ Error: Valid baseline integer required.", ephemeral=True)
            return

        aop_val = self.area_of_play.value if self.area_of_play.value else "Entire Map"

        poll_embed = discord.Embed(title=f"{BotConfig.EMOJI} Session Vote", color=discord.Color.from_rgb(46, 204, 113))
        poll_embed.description = f"The Senior High Rank team has decided to cast an SSU vote! Vote if you want an SSU to start.\n*(If you vote, you are required to join.)*\n\n**Initiated by:** {interaction.user.mention}"
        
        poll_embed.add_field(name="Current Progress", value=f"`0/{req_votes}` Votes", inline=True)
        poll_embed.add_field(name="Area of Play", value=f"`{aop_val}`", inline=True)
        poll_embed.add_field(name="Voted to Join", value="*No votes logged yet*", inline=False)
        poll_embed.set_image(url=BotConfig.BANNER_URL)
        poll_embed.set_footer(text="Blue Line County Roleplay Systems")

        await announcement_channel.send(content="@everyone @Moderation Team", embed=poll_embed, view=SessionPollView(req_votes, interaction.user.id, aop_val))
        await interaction.response.send_message(f"✅ Dispatched session poll straight into {announcement_channel.mention}!", ephemeral=True)

class SessionManagementControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Start Session", style=discord.ButtonStyle.blurple, custom_id="dash_start")
    async def start_session(self, interaction: discord.Interaction, button: discord.ui.Button):
        announcement_channel = interaction.guild.get_channel(BotConfig.SESSION_LOG_CHANNEL_ID)
        if not announcement_channel:
            await interaction.response.send_message("❌ Configuration missing.", ephemeral=True)
            return

        startup_embed = discord.Embed(title=f"{BotConfig.EMOJI} Session Startup", color=discord.Color.from_rgb(46, 204, 113))
        startup_embed.description = f"An official session has been started by {interaction.user.mention}. Join up!"
        startup_embed.set_image(url=BotConfig.BANNER_URL)
        startup_embed.set_footer(text="Blue Line County Roleplay Systems")

        await announcement_channel.send(content="@everyone @Moderation Team", embed=startup_embed, view=SessionStartupView())
        await interaction.response.send_message(f"✅ Launched Active Session notice inside {announcement_channel.mention}!", ephemeral=True)

    @discord.ui.button(label="Create Poll", style=discord.ButtonStyle.secondary, custom_id="dash_poll")
    async def create_poll(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(CreatePollModal())

    # 🔴 SHUTDOWN BUTTON INTEGRATED DIRECTLY INSIDE PANEL VIEW
    @discord.ui.button(label="Shutdown Session", style=discord.ButtonStyle.danger, custom_id="dash_shutdown")
    async def shutdown_session_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        await execute_session_shutdown_sequence(interaction.user.mention)
        await interaction.followup.send("🛑 ER:LC game server command packets issued and Discord session closed.", ephemeral=True)

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# ⚙️ SYSTEM SLASH COMMANDS
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@bot.tree.command(name="sessionmanage", description="Spawn the live ER:LC operational Session Control Panel.")
@is_staff()
async def sessionmanage(interaction: discord.Interaction):
    embed = discord.Embed(
        title="⚙️ Session Operations Dashboard", 
        description="Select an automated session layout or perform server cleanups below.\n\nUse the **Shutdown Session** option below to automatically flash updates to in-game elements and kick players.", 
        color=discord.Color.blurple()
    )
    await interaction.response.send_message(embed=embed, view=SessionManagementControlView())

@bot.tree.command(name="statuspanel", description="Initialize the live auto-updating server status panel tracker.")
@is_staff()
async def statuspanel(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    
    stats = await fetch_erlc_v2_stats()
    embed_color = discord.Color.from_rgb(46, 204, 113) if stats['status'] == "Online" else discord.Color.red()
    
    embed = discord.Embed(title=f"{BotConfig.EMOJI} Server Status", color=embed_color)
    embed.description = f"**Last Updated:** <t:{int(datetime.datetime.now().timestamp())}:R>"
    
    embed.add_field(name="Player Count", value=f"`{stats['players']}`", inline=True)
    embed.add_field(name="Server Status", value=f"`{stats['status']}`", inline=True)
    embed.add_field(name="In Queue", value=f"`{stats['queue']}`", inline=True)
    embed.set_footer(text="Blue Line County Roleplay Systems")
    
    view = discord.ui.View()
    if stats['status'] == "Online":
        view.add_item(discord.ui.Button(label="Server Online", style=discord.ButtonStyle.success, url="https://www.roblox.com/games/2534724415"))
    else:
        view.add_item(discord.ui.Button(label="Server Offline", style=discord.ButtonStyle.danger, disabled=True))
        
    sent_msg = await interaction.channel.send(embed=embed, view=view)
    
    bot.status_message_id = sent_msg.id
    bot.status_channel_id = interaction.channel_id
    
    await interaction.followup.send("✅ Live status tracker successfully deployed.", ephemeral=True)

@bot.tree.command(name="sessionshutdown", description="Officially shut down the active server session profile layout.")
@is_staff()
async def sessionshutdown(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    await execute_session_shutdown_sequence(interaction.user.mention)
    await interaction.followup.send("🛑 Active session brought offline; in-game broadcast issued and server cleared.", ephemeral=True)

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 👮 STAFF OPERATIONS Commands (Promotions & Infractions)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

@bot.tree.command(name="promote", description="Log an official staff promotion tracking dataset.")
@is_staff()
async def promote(interaction: discord.Interaction, member: discord.Member, old_rank: str, new_rank: str, reason: str):
    date_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()
    cursor.execute("INSERT INTO promotions (member_id, old_rank, new_rank, promoter_id, date, reason) VALUES (?, ?, ?, ?, ?, ?)",
                   (str(member.id), old_rank, new_rank, str(interaction.user.id), date_str, reason))
    conn.commit()
    conn.close()

    embed = discord.Embed(title=f"{BotConfig.EMOJI} Staff Promotion Logged", color=discord.Color.blue())
    embed.add_field(name="Staff Member", value=member.mention, inline=False)
    embed.add_field(name="Old Rank", value=old_rank, inline=True)
    embed.add_field(name="New Rank", value=new_rank, inline=True)
    embed.add_field(name="Promoted By", value=interaction.user.mention, inline=False)
    embed.add_field(name="Reason", value=reason, inline=False)
    embed.set_footer(text=f"Logged: {date_str} | Blue Line County Roleplay Systems")

    log_channel = bot.get_channel(BotConfig.MOD_LOG_CHANNEL_ID)
    if log_channel:
        await log_channel.send(embed=embed)
    await interaction.response.send_message(f"Promotion details logged successfully for {member.mention}.", ephemeral=True)

@bot.tree.command(name="infraction", description="File a formal disciplinary infraction record.")
@app_commands.choices(type=[
    app_commands.Choice(name="Warning", value="Warning"),
    app_commands.Choice(name="Strike", value="Strike"),
    app_commands.Choice(name="Suspension", value="Suspension"),
    app_commands.Choice(name="Demotion", value="Demotion")
])
@is_staff()
async def infraction(interaction: discord.Interaction, member: discord.Member, type: str, reason: str):
    date_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()
    cursor.execute("INSERT INTO infractions (member_id, type, moderator_id, reason, date) VALUES (?, ?, ?, ?, ?)",
                   (str(member.id), type, str(interaction.user.id), reason, date_str))
    conn.commit()
    conn.close()

    embed = discord.Embed(title=f"{BotConfig.EMOJI} Administrative Infraction Logged", color=discord.Color.orange())
    embed.add_field(name="User Profile", value=member.mention, inline=True)
    embed.add_field(name="Action Classification", value=type, inline=True)
    embed.add_field(name="Issuer Profile", value=interaction.user.mention, inline=False)
    embed.add_field(name="Context Reason", value=reason, inline=False)
    embed.set_footer(text=f"Case Timestamp: {date_str} | Blue Line County Roleplay Systems")

    log_channel = bot.get_channel(BotConfig.MOD_LOG_CHANNEL_ID)
    if log_channel:
        await log_channel.send(embed=embed)
    await interaction.response.send_message(f"Disciplinary case profile indexed for {member.mention}.", ephemeral=True)

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 📦 UTILITY LAYOUT PACKAGES
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

class EmbedBuilderModal(discord.ui.Modal, title="Create Custom Embed"):
    embed_title = discord.ui.TextInput(label="Embed Title", placeholder="Input layout title structure...")
    description = discord.ui.TextInput(label="Description Content Text", style=discord.TextStyle.paragraph, placeholder="Input updates information body...")
    color = discord.ui.TextInput(label="Hex Color String Identification", default="#3498db", required=False)
    footer = discord.ui.TextInput(label="Footer Content Text", required=False)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            cleaned_hex = self.color.value.lstrip('#')
            embed_color = int(cleaned_hex, 16)
        except ValueError:
            embed_color = discord.Color.blue().value

        embed = discord.Embed(title=self.embed_title.value, description=self.description.value, color=embed_color)
        embed.set_footer(text=self.footer.value if self.footer.value else "Blue Line County Roleplay Systems")
            
        await interaction.channel.send(embed=embed)
        await interaction.response.send_message("Custom Embed content distributed successfully.", ephemeral=True)

@bot.tree.command(name="embed", description="Launch the Live Embed Generation Workspace setup window panel.")
@is_staff()
async def embed_builder(interaction: discord.Interaction):
    await interaction.response.send_modal(EmbedBuilderModal())

@bot.tree.command(name="clear", description="Bulk clear text messages from this channel profile.")
@is_staff()
async def clear(interaction: discord.Interaction, amount: int):
    await interaction.response.defer(ephemeral=True)
    deleted = await interaction.channel.purge(limit=amount)
    await interaction.followup.send(f"Successfully removed `{len(deleted)}` messages.", ephemeral=True)

@bot.tree.command(name="slowmode", description="Alter baseline latency constraints values set within the channel context.")
@is_staff()
async def slowmode(interaction: discord.Interaction, seconds: int):
    await interaction.channel.edit(slowmode_delay=seconds)
    await interaction.response.send_message(f"Operational latency intervals bounds modified to `{seconds}` seconds.", ephemeral=False)

@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CheckFailure):
        await interaction.response.send_message("❌ Command execution rejected. You lack staff permissions.", ephemeral=True)

if __name__ == "__main__":
    if not TOKEN:
        print("❌ Fatal Boot Fault: DISCORD_TOKEN configuration missing inside .env file.")
    else:
        bot.run(TOKEN)