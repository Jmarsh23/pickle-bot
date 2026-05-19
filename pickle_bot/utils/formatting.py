import logging
import json
from datetime import datetime, timezone


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler("data/bot.log"),
            logging.StreamHandler(),
        ]
    )


def build_match_embed(match, team1_name, team2_name):
    import discord
    embed = discord.Embed(title=f"Match: {team1_name} vs {team2_name}", color=discord.Color.blue())
    embed.add_field(name="Match Type", value=match.match_type, inline=True)
    embed.add_field(name="Slot Time", value=str(match.slot_time) if match.slot_time else "TBD", inline=True)
    embed.add_field(name="Status", value=match.status, inline=True)
    return embed


def build_tournament_summary_embed(session, matches):
    import discord
    embed = discord.Embed(title=f"Tournament Summary: {session.name}", color=discord.Color.gold())
    completed = [m for m in matches if m.status == "completed"]
    embed.add_field(name="Total Matches", value=len(matches), inline=True)
    embed.add_field(name="Completed", value=len(completed), inline=True)
    embed.add_field(name="Status", value=session.status, inline=True)
    return embed
