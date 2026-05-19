import discord
from discord.ext import commands
from sqlalchemy import select
from database.engine import async_session
from database.models import TournamentSession, Match, Team
from utils.checks import is_admin
from utils.formatting import build_match_embed
import json
import asyncio
import logging
from datetime import datetime

logger = logging.getLogger("pickle_bot.tournament")

MATCH_TYPES = ["Mixed Doubles", "Men's Doubles", "Women's Doubles", "Mixed Doubles"]


class Tournament(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    @commands.check(is_admin)
    async def start(self, ctx, session_name: str = "Day 1"):
        try:
            with open("data/matchups.json", "r") as f:
                matchups = json.load(f)

            if session_name not in matchups:
                await ctx.send(f"No matchups found for '{session_name}'. Available: {', '.join(matchups.keys())}")
                return

            session_data = matchups[session_name]
            async with async_session() as session:
                tournament_session = TournamentSession(
                    name=session_name,
                    session_date=session_data["date"],
                    status="active"
                )
                session.add(tournament_session)
                await session.commit()

                embed = discord.Embed(title=f"🏓 Tournament Started: {session_name}", color=discord.Color.green())
                match_count = 0

                for match_data in session_data["matches"]:
                    team1_result = await session.execute(select(Team).where(Team.name == match_data["team1"]))
                    team1 = team1_result.scalar_one_or_none()
                    team2_result = await session.execute(select(Team).where(Team.name == match_data["team2"]))
                    team2 = team2_result.scalar_one_or_none()

                    if not team1 or not team2:
                        logger.warning(f"Team not found: {match_data.get('team1')} or {match_data.get('team2')}")
                        continue

                    for match_type in match_data.get("match_types", MATCH_TYPES):
                        match = Match(
                            session_id=tournament_session.id,
                            team1_id=team1.id,
                            team2_id=team2.id,
                            match_type=match_type,
                            slot_time=match_data.get("slot"),
                            status="pending"
                        )
                        session.add(match)
                        match_count += 1
                        await asyncio.sleep(2)

                await session.commit()
                embed.add_field(name="Total Matches", value=str(match_count), inline=True)
                embed.add_field(name="Date", value=str(session_data["date"]), inline=True)

                for match_data in session_data["matches"]:
                    embed.add_field(
                        name=f"{match_data['team1']} vs {match_data['team2']}",
                        value=f"Types: {', '.join(match_data.get('match_types', MATCH_TYPES))}\nTime: {match_data.get('slot', 'TBD')}",
                        inline=False
                    )

                await ctx.send(embed=embed)
                logger.info(f"Session '{session_name}' started with {match_count} matches")

        except FileNotFoundError:
            await ctx.send("Error: matchups.json not found.")
            logger.error("matchups.json not found")
        except json.JSONDecodeError:
            await ctx.send("Error: matchups.json is invalid JSON.")
            logger.error("matchups.json is invalid JSON")
        except Exception as e:
            logger.error(f"Error in start: {e}")
            await ctx.send("An error occurred while starting the tournament.")

    @commands.command()
    @commands.check(is_admin)
    async def status(self, ctx):
        try:
            async with async_session() as session:
                result = await session.execute(select(TournamentSession).order_by(TournamentSession.created_at.desc()))
                sessions = result.scalars().all()
                if not sessions:
                    await ctx.send("No tournament sessions found.")
                    return

                latest = sessions[0]
                total = len(latest.matches)
                completed = sum(1 for m in latest.matches if m.status == "completed")
                in_progress = sum(1 for m in latest.matches if m.status == "in_progress")
                pending = sum(1 for m in latest.matches if m.status == "pending")

                embed = discord.Embed(title=f"Session: {latest.name}", color=discord.Color.blue())
                embed.add_field(name="Status", value=latest.status, inline=True)
                embed.add_field(name="Date", value=str(latest.session_date), inline=True)
                embed.add_field(name="Total Matches", value=str(total), inline=True)
                embed.add_field(name="Completed", value=str(completed), inline=True)
                embed.add_field(name="In Progress", value=str(in_progress), inline=True)
                embed.add_field(name="Pending", value=str(pending), inline=True)
                await ctx.send(embed=embed)

        except Exception as e:
            logger.error(f"Error in status: {e}")
            await ctx.send("An error occurred while fetching status.")

    @commands.command()
    @commands.check(is_admin)
    async def cancel_session(self, ctx, session_name: str):
        try:
            async with async_session() as session:
                result = await session.execute(select(TournamentSession).where(TournamentSession.name == session_name))
                tournament_session = result.scalar_one_or_none()
                if not tournament_session:
                    await ctx.send("Session not found.")
                    return

                tournament_session.status = "completed"
                for match in tournament_session.matches:
                    if match.status == "pending":
                        match.status = "cancelled"
                await session.commit()
                await ctx.send(f"Session '{session_name}' has been cancelled. All pending matches marked as cancelled.")

        except Exception as e:
            logger.error(f"Error in cancel_session: {e}")
            await ctx.send("An error occurred while cancelling the session.")


async def setup(bot):
    await bot.add_cog(Tournament(bot))
