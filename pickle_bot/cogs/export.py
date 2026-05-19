import discord
from discord.ext import commands
from sqlalchemy import select
from database.engine import async_session
from database.models import MatchResult, Match, User, Team, TournamentSession
from utils.checks import is_admin
from utils.formatting import build_tournament_summary_embed
import csv
import io
import logging

logger = logging.getLogger("pickle_bot.export")


class Export(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    @commands.check(is_admin)
    async def export(self, ctx, session_name: str):
        try:
            async with async_session() as session:
                result = await session.execute(
                    select(TournamentSession).where(TournamentSession.name == session_name))
                tournament_session = result.scalar_one_or_none()
                if not tournament_session:
                    await ctx.send("Session not found.")
                    return

                results_result = await session.execute(
                    select(MatchResult)
                    .join(Match)
                    .where(Match.session_id == tournament_session.id))
                results = results_result.scalars().all()

                if not results:
                    await ctx.send("No results found for this session.")
                    return

                output = io.StringIO()
                writer = csv.writer(output)
                writer.writerow([
                    "Player1_ID", "Player2_ID", "Opponent1_ID", "Opponent2_ID",
                    "Player1_Score", "Player2_Score", "Opponent1_Score", "Opponent2_Score",
                    "Match_Date", "Match_Type", "Winner"
                ])

                team1_wins = {}
                team2_wins = {}

                for r in results:
                    score_parts = r.score.split("-") if r.score else ["0", "0"]
                    t1_score = int(score_parts[0]) if len(score_parts) > 0 else 0
                    t2_score = int(score_parts[1]) if len(score_parts) > 1 else 0

                    writer.writerow([
                        r.team1_player1_id, r.team1_player2_id, r.team2_player1_id, r.team2_player2_id,
                        t1_score, t1_score, t2_score, t2_score,
                        tournament_session.session_date.isoformat(),
                        r.match_type,
                        f"Team {r.winner_team_id}"
                    ])

                    if r.winner_team_id == 1:
                        match_result = await session.execute(select(Match).where(Match.id == r.match_id))
                        match = match_result.scalar_one_or_none()
                        if match:
                            team1_wins[match.team1_id] = team1_wins.get(match.team1_id, 0) + 1
                    else:
                        match_result = await session.execute(select(Match).where(Match.id == r.match_id))
                        match = match_result.scalar_one_or_none()
                        if match:
                            team2_wins[match.team2_id] = team2_wins.get(match.team2_id, 0) + 1

                output.seek(0)
                file = discord.File(io.BytesIO(output.getvalue().encode()), filename=f"{session_name}_dupr_export.csv")

                embed = discord.Embed(title=f"DUPR Export: {session_name}", color=discord.Color.gold())
                embed.add_field(name="Matches Exported", value=str(len(results)), inline=True)
                embed.add_field(name="Date", value=str(tournament_session.session_date), inline=True)

                team_results = await session.execute(select(Team))
                teams = team_results.scalars().all()
                for team in teams:
                    wins = team1_wins.get(team.id, 0) + team2_wins.get(team.id, 0)
                    if wins > 0:
                        embed.add_field(name=team.name, value=f"{wins} match wins", inline=True)

                await ctx.send(embed=embed, file=file)
                logger.info(f"Export generated for session '{session_name}' with {len(results)} results")

        except Exception as e:
            logger.error(f"Error in export: {e}")
            await ctx.send("An error occurred while generating the export.")

    @commands.command()
    @commands.check(is_admin)
    async def report(self, ctx, session_name: str):
        try:
            async with async_session() as session:
                result = await session.execute(
                    select(TournamentSession).where(TournamentSession.name == session_name))
                tournament_session = result.scalar_one_or_none()
                if not tournament_session:
                    await ctx.send("Session not found.")
                    return

                matches_result = await session.execute(
                    select(Match).where(Match.session_id == tournament_session.id))
                matches = matches_result.scalars().all()

                results_result = await session.execute(
                    select(MatchResult)
                    .join(Match)
                    .where(Match.session_id == tournament_session.id))
                results = results_result.scalars().all()

                embed = discord.Embed(
                    title=f"End-of-Day Report: {session_name}",
                    color=discord.Color.gold()
                )

                completed = [m for m in matches if m.status == "completed"]
                pending = [m for m in matches if m.status == "pending"]
                cancelled = [m for m in matches if m.status == "cancelled"]

                embed.add_field(name="Session Status", value=tournament_session.status, inline=True)
                embed.add_field(name="Completed", value=str(len(completed)), inline=True)
                embed.add_field(name="Pending", value=str(len(pending)), inline=True)

                team_wins = {}
                for r in results:
                    match_result = await session.execute(select(Match).where(Match.id == r.match_id))
                    match = match_result.scalar_one_or_none()
                    if match:
                        winner_team_id = match.team1_id if r.winner_team_id == 1 else match.team2_id
                        team_wins[winner_team_id] = team_wins.get(winner_team_id, 0) + 1

                standings = sorted(team_wins.items(), key=lambda x: x[1], reverse=True)
                standings_text = ""
                for i, (team_id, wins) in enumerate(standings):
                    team_result = await session.execute(select(Team).where(Team.id == team_id))
                    team = team_result.scalar_one_or_none()
                    if team:
                        medal = ["🥇", "🥈", "🥉"][i] if i < 3 else "  "
                        standings_text += f"{medal} {team.name}: {wins} wins\n"

                if standings_text:
                    embed.add_field(name="Standings", value=standings_text, inline=False)

                if results:
                    results_text = ""
                    for r in results[:10]:
                        match_result = await session.execute(select(Match).where(Match.id == r.match_id))
                        match = match_result.scalar_one_or_none()
                        if match:
                            winner = match.team1.name if r.winner_team_id == 1 else match.team2.name
                            results_text += f"{match.team1.name} vs {match.team2.name}: **{winner}** ({r.score})\n"
                    if len(results) > 10:
                        results_text += f"\n... and {len(results) - 10} more results"
                    embed.add_field(name="Recent Results", value=results_text, inline=False)

                await ctx.send(embed=embed)

        except Exception as e:
            logger.error(f"Error in report: {e}")
            await ctx.send("An error occurred while generating the report.")

    @commands.command()
    @commands.check(is_admin)
    async def correct(self, ctx, match_result_id: int, *, args: str):
        try:
            parts = args.split("|")
            async with async_session() as session:
                result = await session.execute(select(MatchResult).where(MatchResult.id == match_result_id))
                match_result = result.scalar_one_or_none()
                if not match_result:
                    await ctx.send("Match result not found.")
                    return

                for part in parts:
                    part = part.strip()
                    if part.lower().startswith("winner:"):
                        winner_part = part.replace("Winner:", "").strip()
                        match_result.winner_team_id = 1 if winner_part.upper() == "T1" else 2
                    elif part.lower().startswith("score:"):
                        score_part = part.replace("Score:", "").strip()
                        score_parts = score_part.split("-")
                        if len(score_parts) == 2:
                            int(score_parts[0])
                            int(score_parts[1])
                            match_result.score = score_part
                        else:
                            await ctx.send("Invalid score format. Use: Score: 11-8")
                            return

                match_result.recorded_by = (await session.execute(
                    select(User.id).where(User.discord_id == ctx.author.id))).scalar_one_or_none()
                await session.commit()
                await ctx.send(f"Match result #{match_result_id} corrected.")
                logger.info(f"Match result #{match_result_id} corrected by {ctx.author.name}")

        except ValueError:
            await ctx.send("Invalid score format. Score values must be numbers.")
        except Exception as e:
            logger.error(f"Error in correct: {e}")
            await ctx.send("An error occurred while correcting the result.")


async def setup(bot):
    await bot.add_cog(Export(bot))
