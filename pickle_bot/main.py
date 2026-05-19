import os
import logging
import discord
from discord.ext import commands
from config import DISCORD_TOKEN, GUILD_ID
from utils.formatting import setup_logging

setup_logging()
logger = logging.getLogger("pickle_bot")

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.guilds = True

bot = commands.Bot(command_prefix="!", intents=intents)


@bot.event
async def on_ready():
    logger.info(f"{bot.user} has connected to Discord!")
    await load_cogs()


async def load_cogs():
    cog_dir = os.path.join(os.path.dirname(__file__), "cogs")
    for filename in os.listdir(cog_dir):
        if filename.endswith(".py") and not filename.startswith("_"):
            try:
                await bot.load_extension(f"cogs.{filename[:-3]}")
                logger.info(f"Loaded cog: {filename}")
            except Exception as e:
                logger.error(f"Failed to load cog {filename}: {e}")


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CheckFailure):
        await ctx.send("You don't have permission to use this command.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send(f"Missing required argument: {error.param}")
    else:
        logger.error(f"Command error: {error}")
        await ctx.send("An unexpected error occurred.")


@bot.command()
async def ping(ctx):
    latency = round(bot.latency * 1000)
    await ctx.send(f"Pong! {latency}ms")


def main():
    if not DISCORD_TOKEN:
        logger.error("DISCORD_TOKEN not set in .env")
        return
    bot.run(DISCORD_TOKEN)


if __name__ == "__main__":
    main()
