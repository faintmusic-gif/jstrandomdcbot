import discord
from discord.ext import commands
from discord import app_commands
import json
import os
import datetime

# ─── Config ───────────────────────────────────────────────────────────────────
TOKEN = os.environ.get("DISCORD_TOKEN", "MTQ4MjQyNTM5NjQwMTE0ODA5OA.G-gCCe.jbx26UIQy-GqsKufjlg6soogOW5TGBdhU0WaBc")
PREFIX = "!"

# ─── XP / Leveling data (stored in xp_data.json) ──────────────────────────────
XP_FILE = "xp_data.json"
WARNINGS_FILE = "warnings.json"

def load_json(file):
    if os.path.exists(file):
        with open(file, "r") as f:
            return json.load(f)
    return {}

def save_json(file, data):
    with open(file, "w") as f:
        json.dump(data, f, indent=2)

# ─── Bot setup ─────────────────────────────────────────────────────────────────
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix=PREFIX, intents=intents, help_command=None)

# ─── On Ready ──────────────────────────────────────────────────────────────────
@bot.event
async def on_ready():
    print(f"✅ Logged in as {bot.user} (ID: {bot.user.id})")
    await bot.change_presence(activity=discord.Activity(
        type=discord.ActivityType.watching,
        name=f"{len(bot.guilds)} servers | {PREFIX}help"
    ))
    try:
        synced = await bot.tree.sync()
        print(f"✅ Synced {len(synced)} slash commands")
    except Exception as e:
        print(f"❌ Sync error: {e}")

# ══════════════════════════════════════════════════════════════════════════════
# WELCOME SYSTEM
# ══════════════════════════════════════════════════════════════════════════════
WELCOME_CHANNEL_NAME = "welcome"  # Change to your channel name

@bot.event
async def on_member_join(member):
    channel = discord.utils.get(member.guild.text_channels, name=WELCOME_CHANNEL_NAME)
    if channel:
        embed = discord.Embed(
            title=f"👋 Welcome to {member.guild.name}!",
            description=f"Hey {member.mention}, glad you're here!\nYou are member **#{member.guild.member_count}**.",
            color=discord.Color.blurple(),
            timestamp=datetime.datetime.utcnow()
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"ID: {member.id}")
        await channel.send(embed=embed)

@bot.event
async def on_member_remove(member):
    channel = discord.utils.get(member.guild.text_channels, name=WELCOME_CHANNEL_NAME)
    if channel:
        embed = discord.Embed(
            title=f"👋 {member.name} has left the server.",
            color=discord.Color.red(),
            timestamp=datetime.datetime.utcnow()
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        await channel.send(embed=embed)

# ══════════════════════════════════════════════════════════════════════════════
# LEVELING / XP SYSTEM
# ══════════════════════════════════════════════════════════════════════════════
XP_PER_MESSAGE = 10
XP_COOLDOWN = {}  # user_id: last_message_time

def xp_for_level(level):
    return 100 * (level ** 2)

def get_level(xp):
    level = 0
    while xp >= xp_for_level(level + 1):
        level += 1
    return level

@bot.event
async def on_message(message):
    if message.author.bot or not message.guild:
        await bot.process_commands(message)
        return

    uid = str(message.author.id)
    now = datetime.datetime.utcnow().timestamp()

    # Cooldown: 1 XP grant per 60 seconds per user
    if uid in XP_COOLDOWN and now - XP_COOLDOWN[uid] < 60:
        await bot.process_commands(message)
        return

    XP_COOLDOWN[uid] = now
    xp_data = load_json(XP_FILE)

    if uid not in xp_data:
        xp_data[uid] = {"xp": 0, "level": 0}

    old_level = xp_data[uid]["level"]
    xp_data[uid]["xp"] += XP_PER_MESSAGE
    new_level = get_level(xp_data[uid]["xp"])
    xp_data[uid]["level"] = new_level
    save_json(XP_FILE, xp_data)

    if new_level > old_level:
        embed = discord.Embed(
            title="⬆️ Level Up!",
            description=f"Congrats {message.author.mention}! You reached **Level {new_level}**!",
            color=discord.Color.gold()
        )
        await message.channel.send(embed=embed)

    await bot.process_commands(message)

@bot.command(name="rank")
async def rank(ctx, member: discord.Member = None):
    """Show your XP rank."""
    member = member or ctx.author
    xp_data = load_json(XP_FILE)
    uid = str(member.id)
    if uid not in xp_data:
        await ctx.send(f"{member.mention} hasn't earned any XP yet!")
        return
    xp = xp_data[uid]["xp"]
    level = xp_data[uid]["level"]
    next_xp = xp_for_level(level + 1)
    embed = discord.Embed(title=f"📊 {member.display_name}'s Rank", color=discord.Color.blurple())
    embed.add_field(name="Level", value=str(level))
    embed.add_field(name="XP", value=f"{xp} / {next_xp}")
    embed.set_thumbnail(url=member.display_avatar.url)
    await ctx.send(embed=embed)

@bot.command(name="leaderboard", aliases=["lb"])
async def leaderboard(ctx):
    """Show the top 10 XP leaderboard."""
    xp_data = load_json(XP_FILE)
    sorted_users = sorted(xp_data.items(), key=lambda x: x[1]["xp"], reverse=True)[:10]
    embed = discord.Embed(title="🏆 XP Leaderboard", color=discord.Color.gold())
    desc = ""
    medals = ["🥇", "🥈", "🥉"]
    for i, (uid, data) in enumerate(sorted_users):
        medal = medals[i] if i < 3 else f"`{i+1}.`"
        try:
            user = await bot.fetch_user(int(uid))
            name = user.name
        except:
            name = f"Unknown ({uid})"
        desc += f"{medal} **{name}** — Level {data['level']} ({data['xp']} XP)\n"
    embed.description = desc or "No data yet."
    await ctx.send(embed=embed)

# ══════════════════════════════════════════════════════════════════════════════
# MODERATION
# ══════════════════════════════════════════════════════════════════════════════

def mod_embed(title, description, color=discord.Color.red()):
    return discord.Embed(title=title, description=description, color=color, timestamp=datetime.datetime.utcnow())

@bot.command(name="ban")
@commands.has_permissions(ban_members=True)
async def ban(ctx, member: discord.Member, *, reason="No reason provided"):
    """Ban a member."""
    await member.ban(reason=reason)
    await ctx.send(embed=mod_embed("🔨 Banned", f"{member.mention} was banned.\n**Reason:** {reason}"))

@bot.command(name="unban")
@commands.has_permissions(ban_members=True)
async def unban(ctx, *, user: str):
    """Unban a user by name#discriminator."""
    banned = [entry async for entry in ctx.guild.bans()]
    for entry in banned:
        if str(entry.user) == user:
            await ctx.guild.unban(entry.user)
            await ctx.send(embed=mod_embed("✅ Unbanned", f"{entry.user.mention} was unbanned.", discord.Color.green()))
            return
    await ctx.send("❌ User not found in ban list.")

@bot.command(name="kick")
@commands.has_permissions(kick_members=True)
async def kick(ctx, member: discord.Member, *, reason="No reason provided"):
    """Kick a member."""
    await member.kick(reason=reason)
    await ctx.send(embed=mod_embed("👢 Kicked", f"{member.mention} was kicked.\n**Reason:** {reason}"))

@bot.command(name="mute")
@commands.has_permissions(moderate_members=True)
async def mute(ctx, member: discord.Member, minutes: int = 10, *, reason="No reason provided"):
    """Timeout (mute) a member for X minutes."""
    until = datetime.datetime.utcnow() + datetime.timedelta(minutes=minutes)
    await member.timeout(until, reason=reason)
    await ctx.send(embed=mod_embed("🔇 Muted", f"{member.mention} muted for **{minutes} min**.\n**Reason:** {reason}"))

@bot.command(name="unmute")
@commands.has_permissions(moderate_members=True)
async def unmute(ctx, member: discord.Member):
    """Remove timeout from a member."""
    await member.timeout(None)
    await ctx.send(embed=mod_embed("🔊 Unmuted", f"{member.mention} has been unmuted.", discord.Color.green()))

@bot.command(name="warn")
@commands.has_permissions(manage_messages=True)
async def warn(ctx, member: discord.Member, *, reason="No reason provided"):
    """Warn a member."""
    warnings = load_json(WARNINGS_FILE)
    uid = str(member.id)
    if uid not in warnings:
        warnings[uid] = []
    warnings[uid].append({"reason": reason, "by": str(ctx.author), "time": str(datetime.datetime.utcnow())})
    save_json(WARNINGS_FILE, warnings)
    count = len(warnings[uid])
    await ctx.send(embed=mod_embed("⚠️ Warning Issued", f"{member.mention} warned. (**{count}** total)\n**Reason:** {reason}", discord.Color.orange()))

@bot.command(name="warnings")
async def warnings_cmd(ctx, member: discord.Member = None):
    """Show warnings for a member."""
    member = member or ctx.author
    warnings = load_json(WARNINGS_FILE)
    uid = str(member.id)
    data = warnings.get(uid, [])
    if not data:
        await ctx.send(f"✅ {member.mention} has no warnings.")
        return
    embed = discord.Embed(title=f"⚠️ Warnings for {member.display_name}", color=discord.Color.orange())
    for i, w in enumerate(data, 1):
        embed.add_field(name=f"#{i} — {w['time'][:10]}", value=f"**Reason:** {w['reason']}\n**By:** {w['by']}", inline=False)
    await ctx.send(embed=embed)

@bot.command(name="clearwarnings")
@commands.has_permissions(manage_messages=True)
async def clearwarnings(ctx, member: discord.Member):
    """Clear all warnings for a member."""
    warnings = load_json(WARNINGS_FILE)
    warnings[str(member.id)] = []
    save_json(WARNINGS_FILE, warnings)
    await ctx.send(embed=mod_embed("✅ Warnings Cleared", f"All warnings for {member.mention} cleared.", discord.Color.green()))

@bot.command(name="purge")
@commands.has_permissions(manage_messages=True)
async def purge(ctx, amount: int = 10):
    """Delete X messages (default 10)."""
    deleted = await ctx.channel.purge(limit=amount + 1)
    msg = await ctx.send(embed=mod_embed("🗑️ Purged", f"Deleted **{len(deleted)-1}** messages.", discord.Color.orange()))
    await msg.delete(delay=3)

# ══════════════════════════════════════════════════════════════════════════════
# UTILITY
# ══════════════════════════════════════════════════════════════════════════════

@bot.command(name="ping")
async def ping(ctx):
    """Check bot latency."""
    latency = round(bot.latency * 1000)
    color = discord.Color.green() if latency < 100 else discord.Color.orange() if latency < 200 else discord.Color.red()
    await ctx.send(embed=discord.Embed(title="🏓 Pong!", description=f"Latency: **{latency}ms**", color=color))

@bot.command(name="userinfo", aliases=["ui"])
async def userinfo(ctx, member: discord.Member = None):
    """Show info about a user."""
    member = member or ctx.author
    roles = [r.mention for r in member.roles if r.name != "@everyone"]
    embed = discord.Embed(title=f"👤 {member}", color=member.color, timestamp=datetime.datetime.utcnow())
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(name="ID", value=str(member.id))
    embed.add_field(name="Nickname", value=member.nick or "None")
    embed.add_field(name="Account Created", value=member.created_at.strftime("%d %b %Y"), inline=False)
    embed.add_field(name="Joined Server", value=member.joined_at.strftime("%d %b %Y"), inline=False)
    embed.add_field(name=f"Roles ({len(roles)})", value=" ".join(roles) if roles else "None", inline=False)
    embed.add_field(name="Bot?", value="Yes" if member.bot else "No")
    await ctx.send(embed=embed)

@bot.command(name="serverinfo", aliases=["si"])
async def serverinfo(ctx):
    """Show info about the server."""
    g = ctx.guild
    embed = discord.Embed(title=f"🏠 {g.name}", color=discord.Color.blurple(), timestamp=datetime.datetime.utcnow())
    if g.icon:
        embed.set_thumbnail(url=g.icon.url)
    embed.add_field(name="Owner", value=g.owner.mention)
    embed.add_field(name="Members", value=str(g.member_count))
    embed.add_field(name="Channels", value=str(len(g.channels)))
    embed.add_field(name="Roles", value=str(len(g.roles)))
    embed.add_field(name="Created", value=g.created_at.strftime("%d %b %Y"))
    embed.add_field(name="Boost Level", value=str(g.premium_tier))
    embed.set_footer(text=f"ID: {g.id}")
    await ctx.send(embed=embed)

@bot.command(name="avatar", aliases=["av"])
async def avatar(ctx, member: discord.Member = None):
    """Show a user's avatar."""
    member = member or ctx.author
    embed = discord.Embed(title=f"🖼️ {member.display_name}'s Avatar", color=discord.Color.blurple())
    embed.set_image(url=member.display_avatar.url)
    await ctx.send(embed=embed)

# ══════════════════════════════════════════════════════════════════════════════
# HELP COMMAND
# ══════════════════════════════════════════════════════════════════════════════

@bot.command(name="help")
async def help_cmd(ctx):
    embed = discord.Embed(title="📖 Bot Commands", color=discord.Color.blurple())
    embed.add_field(name="🛡️ Moderation", value=(
        "`!ban` `!unban` `!kick` `!mute [minutes]` `!unmute`\n"
        "`!warn` `!warnings` `!clearwarnings` `!purge [amount]`"
    ), inline=False)
    embed.add_field(name="⭐ Leveling", value=(
        "`!rank [@user]` `!leaderboard`"
    ), inline=False)
    embed.add_field(name="🔧 Utility", value=(
        "`!ping` `!userinfo [@user]` `!serverinfo` `!avatar [@user]`"
    ), inline=False)
    embed.set_footer(text=f"Prefix: {PREFIX} | Made with discord.py")
    await ctx.send(embed=embed)

# ─── Error handler ─────────────────────────────────────────────────────────────
@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ You don't have permission to use this command.")
    elif isinstance(error, commands.MemberNotFound):
        await ctx.send("❌ Member not found.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"❌ Missing argument: `{error.param.name}`")
    else:
        raise error

# ─── Run ───────────────────────────────────────────────────────────────────────
bot.run(TOKEN)
