import discord
from discord.ext import commands, tasks
import asyncio
import json
import os

intents = discord.Intents.default()
intents.members = True
# Enable message content intent (requires enabling in the Developer Portal)
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents)
# Remove default help command so we can provide a custom help message
bot.remove_command('help')

# Data structures to hold user data
user_points = {}
bids = {}
current_item = None
bidding_active = False
bidding_duration = None
end_time = None

# Load points from a JSON file
if os.path.exists('user_points.json'):
    with open('user_points.json', 'r') as f:
        # JSON stores dict keys as strings; convert back to int keys
        raw = json.load(f)
        try:
            user_points = {int(k): v for k, v in raw.items()}
        except Exception:
            # If the file doesn't have the expected structure, fall back
            user_points = raw

def save_user_points():
    # Convert keys to strings for JSON compatibility
    serializable = {str(k): v for k, v in user_points.items()}
    with open('user_points.json', 'w') as f:
        json.dump(serializable, f)

@bot.event
async def on_ready():
    print(f'Logged in as {bot.user}!')

@bot.command()
@commands.has_permissions(administrator=True)
async def set_points(ctx, member: discord.Member, points: int):
    """Set points for a user."""
    user_points[member.id] = points
    save_user_points()
    await ctx.send(f'Set {member.mention} points to {points}.')

@bot.command()
@commands.has_permissions(administrator=True)
async def add_item(ctx, item_name: str, starting_bid: int, duration: int):
    """Admins can set an item and starting bid."""
    global current_item, bidding_active, bidding_duration, end_time

    if bidding_active:
        await ctx.send("Bidding is already active!")
        return

    current_item = {
        'name': item_name,
        'starting_bid': starting_bid,
    }
    
    bidding_active = True
    bidding_duration = duration
    end_time = ctx.message.created_at.timestamp() + duration * 60

    await ctx.send(f'Bidding started for **{item_name}** with a starting bid of **{starting_bid}**! Duration: {duration} minutes.')

    await asyncio.sleep(duration * 60)  # Wait for the duration
    await end_bidding(ctx)

@bot.command()
async def bid(ctx, amount: int):
    """Users can place a bid."""
    global bids

    if not bidding_active:
        await ctx.send("No active bidding.")
        return

    user_id = ctx.author.id
    user_current_bid = bids.get(user_id, 0)

    if user_id not in user_points:
        await ctx.send("You don't have points set by an admin.")
        return
    # Ensure integer keys exist in user_points
    user_points.setdefault(user_id, 0)

    # Determine current highest bid and bidder
    if bids:
        current_highest_bid = max(bids.values())
        current_highest_user = max(bids, key=bids.get)
    else:
        current_highest_bid = current_item['starting_bid'] - 1
        current_highest_user = None

    if amount <= current_highest_bid:
        await ctx.send(f"Bid must be higher than the current highest bid of **{current_highest_bid}**.")
        return

    if user_points[user_id] < amount:
        await ctx.send("You don't have enough points for this bid.")
        return

    # Refund the user's previous bid (if they had one)
    if user_current_bid > 0:
        user_points[user_id] += user_current_bid

    # If outbidding someone else (and it's not the same user), refund previous highest bidder
    if current_highest_user is not None and current_highest_user != user_id:
        prev_bid = bids.get(current_highest_user, 0)
        # Ensure the previous bidder has an entry
        user_points.setdefault(current_highest_user, 0)
        user_points[current_highest_user] += prev_bid
        # Try to notify the previous highest bidder via DM; ignore failures
        prev_user = bot.get_user(current_highest_user)
        if prev_user:
            try:
                await prev_user.send(f"You have been outbid on **{current_item['name']}** by {ctx.author.mention}. Your {prev_bid} points have been refunded.")
            except Exception:
                pass

    # Place the new bid and deduct points
    bids[user_id] = amount
    user_points[user_id] -= amount
    save_user_points()
    await ctx.send(f"{ctx.author.mention} bid **{amount}** for **{current_item['name']}**!")
    await ctx.send(f"{ctx.author.mention} is now the highest bidder with **{amount}**!")

@bot.command()
async def current_bids(ctx):
    """Displays the current bids."""
    if not bids:
        await ctx.send("No current bids.")
        return

    bid_info = "\n".join([f"<@{user_id}>: {bid}" for user_id, bid in bids.items()])
    await ctx.send(f"Current bids:\n{bid_info}")

async def end_bidding(ctx):
    """Ends the bidding and announces the winner."""
    global bidding_active, bids, current_item
    
    bidding_active = False
    if not bids:
        await ctx.send("No bids were placed.")
        current_item = None
        bids = {}
        return

    winner_id = max(bids, key=bids.get)
    winning_bid = bids[winner_id]
    winner = bot.get_user(winner_id)

    # Build winner mention safely (user object might be None if not cached)
    winner_mention = winner.mention if winner else f"<@{winner_id}>"
    await ctx.send(f"Bidding for **{current_item['name']}** has ended! Winner: {winner_mention} with a bid of **{winning_bid}**!")

    # Refund all non-winning bidders their bid amounts
    for user_id, bid in bids.items():
        if user_id != winner_id:
            user_points.setdefault(user_id, 0)
            user_points[user_id] += bid
    save_user_points()
    
    # Reset
    current_item = None
    bids = {}

@bot.command()
@commands.has_permissions(administrator=True)
async def stop_bidding(ctx):
    """Admins can stop the bidding manually."""
    global bidding_active
    bidding_active = False
    await ctx.send("Bidding has been stopped.")

@bot.command()
async def check_points(ctx):
    """Check how many points you have."""
    user_id = ctx.author.id
    points = user_points.get(user_id, 0)
    await ctx.send(f"You have **{points}** points.")

# Custom Command to notify when outbid
async def notify_outbid(ctx, new_high_bidder):
    await ctx.send(f"Attention! You have been outbid by {new_high_bidder.mention}.")

# Additional command to view help information
@bot.command()
async def help(ctx):
    """Displays help information."""
    help_message = (
        "**Bidding Bot Commands:**\n"
        "`!set_points @User points` - Set points for a user (Admin only).\n"
        "`!add_item ItemName starting_bid duration` - Start a bidding round (Admin only).\n"
        "`!bid amount` - Place a bid.\n"
        "`!current_bids` - Show current bids.\n"
        "`!check_points` - Check your available points.\n"
        "`!stop_bidding` - Stop bidding manually (Admin only).\n"
        "`!help` - Show this help message."
    )
    await ctx.send(help_message)

if __name__ == '__main__':
    # Read the token from the DISCORD_BOT_TOKEN environment variable
    token = os.getenv('DISCORD_BOT_TOKEN')
    if not token:
        print('ERROR: DISCORD_BOT_TOKEN environment variable not set. Set it and restart the bot.')
    else:
        # Start a lightweight keep-alive HTTP server so uptime monitors can ping this process.
        try:
            from keep_alive import start as _start_keep_alive
            _start_keep_alive()
        except Exception:
            # If keep-alive fails for any reason, continue starting the bot.
            pass

        bot.run(token)