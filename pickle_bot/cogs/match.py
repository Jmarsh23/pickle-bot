import discord
import discord.utils
from discord.ext import commands, tasks
from sqlalchemy import select, update, func
from database.engine import async_session
from database.models import Match, MatchResult, MatchPlayer, User, Team, TeamMember, TournamentSession
from utils.validators import ScoreInput
from utils.formatting import build_match_embed
from config import CHECKIN_WINDOW_MINUTES
import asyncio
import logging
from datetime import datetime, timedelta, timezone

logger = logging.getLogger("pickle_bot.match")

MATCH_TYPES = ["Mixed Doubles", "Men's Doubles", "Women's Doubles", "Mixed Doubles"]

match_state = {}


class MatchCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.checkin_checker.start()

    def cog_unload(self):
        self.checkin_checker.cancel()

    @commands.command()
    async def checkin(self, ctx):
        discord_id = ctx.author.id
        try:
            async with async_session() as session:
                user_result = await session.execute(select(User).where(User.discord_id == discord_id))
                user = user_result.scalar_one_or_none()
                if not user:
                    await ctx.send("You are not registered. Run `!connect` to register.")
                    return

                tm_result = await session.execute(select(TeamMember).where(TeamMember.user_id == user.id))
                tm = tm_result.scalar_one_or_none()
                if not tm:
                    await ctx.send("You are not on a team.")
                    return

                if not tm.is_captain:
                    await ctx.send("Only team captains can check in.")
                    return

                team_id = tm.team_id

                match_result = await session.execute(
                    select(Match).where(
                        ((Match.team1_id == team_id) | (Match.team2_id == team_id)),
                        Match.status == "pending",
                        Match.channel_id == ctx.channel.id
                    )
                )
                match = match_result.scalar_one_or_none()

                if not match:
                    await ctx.send("No pending match found in this channel.")
                    return

                if match.checked_in_team_id == team_id:
                    await ctx.send("Your team has already checked in.")
                    return

                if match.checked_in_team_id and match.checked_in_team_id != team_id:
                    opponent_id = match.checked_in_team_id
                    await self._start_match(ctx, match, team_id, session)
                    return

                match.checked_in_team_id = team_id
                await session.commit()

                await ctx.send(f"✅ {match.team1.name if match.team1_id == team_id else match.team2.name} checked in. Waiting for opponent.")

        except Exception as e:
            logger.error(f"Error in checkin: {e}")
            await ctx.send("An error occurred during check-in.")

    @commands.command()
    async def lineup(self, ctx, *, args: str):
        try:
            parts = args.split("|")
            if len(parts) != 2:
                await ctx.send("Format: `T1: Player A, Player B | T2: Player C, Player D`")
                return

            async with async_session() as session:
                match = await self._get_match_for_channel(ctx.channel.id, session)
                if not match:
                    await ctx.send("No active match found in this channel.")
                    return

                if match.status != "in_progress":
                    await ctx.send("Match is not in progress yet. Both captains must check in first.")
                    return

                t1_players = [p.strip() for p in parts[0].replace("T1:", "").strip().split(",")]
                t2_players = [p.strip() for p in parts[1].replace("T2:", "").strip().split(",")]

                if len(t1_players) != 2 or len(t2_players) != 2:
                    await ctx.send("Each team must have exactly 2 players.")
                    return

                t1_users = []
                t2_users = []
                for name in t1_players:
                    u = await self._find_user_by_name(name, session)
                    if u:
                        t1_users.append(u)
                for name in t2_players:
                    u = await self._find_user_by_name(name, session)
                    if u:
                        t2_users.append(u)

                if len(t1_users) != 2 or len(t2_users) != 2:
                    await ctx.send("Could not find all players by name. Make sure names match registration.")
                    return

                existing = await session.execute(select(MatchPlayer).where(MatchPlayer.match_id == match.id))
                existing_players = existing.scalars().all()
                if existing_players:
                    for p in existing_players:
                        await session.delete(p)

                for i, u in enumerate(t1_users):
                    mp = MatchPlayer(match_id=match.id, user_id=u.id, team_side=1, position_order=i)
                    session.add(mp)
                for i, u in enumerate(t2_users):
                    mp = MatchPlayer(match_id=match.id, user_id=u.id, team_side=2, position_order=i)
                    session.add(mp)

                current_sub = match_state.get(match.id, {}).get("sub_match", 0)
                match_type = match.match_type if current_sub == 0 else match_state.get(match.id, {}).get("current_type", match.match_type)

                embed = discord.Embed(title="Lineup Confirmed", color=discord.Color.green())
                embed.add_field(name=f"{match.team1.name}", value=f"{t1_users[0].first_name} {t1_users[0].last_name}, {t1_users[1].first_name} {t1_users[1].last_name}", inline=True)
                embed.add_field(name=f"{match.team2.name}", value=f"{t2_users[0].first_name} {t2_users[0].last_name}, {t2_users[1].first_name} {t2_users[1].last_name}", inline=True)
                embed.add_field(name="Match Type", value=match_type, inline=False)
                await ctx.send(embed=embed)
                await ctx.send("Both captains, use `!result Winner: T1 | Score: 11-8` to submit the result.")

        except Exception as e:
            logger.error(f"Error in lineup: {e}")
            await ctx.send("An error occurred while submitting lineup.")

    @commands.command()
    async def result(self, ctx, *, args: str):
        try:
            if "winner" not in args.lower() or "score" not in args.lower():
                await ctx.send("Format: `!result Winner: T1 | Score: 11-8`")
                return

            parts = args.split("|")
            if len(parts) != 2:
                await ctx.send("Format: `!result Winner: T1 | Score: 11-8`")
                return

            winner_part = parts[0].replace("Winner:", "").strip()
            score_part = parts[1].replace("Score:", "").strip()

            team_num = 1 if winner_part.upper() == "T1" else 2
            validated = ScoreInput(winner_team=team_num, score=score_part)

            async with async_session() as session:
                match = await self._get_match_for_channel(ctx.channel.id, session)
                if not match:
                    await ctx.send("No active match found in this channel.")
                    return

                user_result = await session.execute(select(User).where(User.discord_id == ctx.author.id))
                user = user_result.scalar_one_or_none()
                if not user:
                    await ctx.send("You are not registered.")
                    return

                players_result = await session.execute(select(MatchPlayer).where(MatchPlayer.match_id == match.id))
                players = players_result.scalars().all()

                t1p = [p for p in players if p.team_side == 1]
                t2p = [p for p in players if p.team_side == 2]

                if len(t1p) < 2 or len(t2p) < 2:
                    await ctx.send("No lineup has been submitted yet. Use `!lineup` first.")
                    return

                mr = MatchResult(
                    match_id=match.id,
                    team1_player1_id=t1p[0].user_id,
                    team1_player2_id=t1p[1].user_id if len(t1p) > 1 else t1p[0].user_id,
                    team2_player1_id=t2p[0].user_id,
                    team2_player2_id=t2p[1].user_id if len(t2p) > 1 else t2p[0].user_id,
                    winner_team_id=validated.winner_team,
                    score=validated.score,
                    match_type=match.match_type,
                    recorded_by=user.id,
                )
                session.add(mr)
                await session.commit()

                state = match_state.get(match.id, {})
                sub_match = state.get("sub_match", 0)
                team1_wins = state.get("team1_wins", 0)
                team2_wins = state.get("team2_wins", 0)

                if validated.winner_team == 1:
                    team1_wins += 1
                else:
                    team2_wins += 1

                await ctx.send(f"Result recorded: **Team {validated.winner_team}** wins {validated.score}")
                await ctx.send(f"Score: {match.team1.name} {team1_wins} - {team2_wins} {match.team2.name}")

                if team1_wins >= 3 or team2_wins >= 3:
                    await self._finish_match(ctx, match, team1_wins, team2_wins, session)
                elif team1_wins == 2 and team2_wins == 2:
                    await ctx.send("🏓 **2-2 tie! Singles tiebreaker incoming!** Each team selects 1 player for the final match.")
                    match_state[match.id] = {"sub_match": 4, "team1_wins": 2, "team2_wins": 2, "current_type": "Singles Tiebreaker"}
                    await ctx.send("Captains, submit tiebreaker lineup: `!lineup T1: Player A, Player B | T2: Player C, Player D` (only first player from each team counts)")
                else:
                    sub_match += 1
                    if sub_match < 4:
                        next_type = MATCH_TYPES[sub_match] if sub_match < len(MATCH_TYPES) else "Mixed Doubles"
                        match_state[match.id] = {"sub_match": sub_match, "team1_wins": team1_wins, "team2_wins": team2_wins, "current_type": next_type}
                        await ctx.send(f"Next: **{next_type}** (Match {sub_match + 1}/4). Submit lineup with `!lineup`.")
                    else:
                        await self._finish_match(ctx, match, team1_wins, team2_wins, session)

        except Exception as e:
            logger.error(f"Error in result: {e}")
            await ctx.send(f"Invalid result format: {e}")

    async def _start_match(self, ctx, match, second_team_id, session):
        match.status = "in_progress"
        match_state[match.id] = {"sub_match": 0, "team1_wins": 0, "team2_wins": 0, "current_type": match.match_type}
        await session.commit()

        match_channel = await self._create_match_channel(ctx.guild, match)
        match.channel_id = match_channel.id
        await session.commit()

        await match_channel.send(f"🏓 **Match started!**\n{match.team1.name} vs {match.team2.name}")
        await match_channel.send("Captains, submit your lineup:\n`!lineup T1: Player A, Player B | T2: Player C, Player D`")

    async def _create_match_channel(self, guild, match):
        team1 = match.team1
        team2 = match.team2
        channel_name = f"match-{team1.name.lower()}-vs-{team2.name.lower()}"
        channel_name = channel_name[:50]

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        }

        players_result = await self._get_players_for_match(match.id)
        for player in players_result:
            member = guild.get_member(player)
            if member:
                overwrites[member] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

        for role in ("Admin", "Manager"):
            r = discord.utils.get(guild.roles, name=role)
            if r:
                overwrites[r] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

        channel = await guild.create_text_channel(channel_name, overwrites=overwrites)

        pin_msg = f"📋 **Match Rules**\n1. Submit lineup with `!lineup T1: Player A, Player B | T2: Player C, Player D`\n2. Submit result with `!result Winner: T1 | Score: 11-8`\n3. First to 3 match wins takes it\n4. If 2-2, singles tiebreaker"
        await channel.send(pin_msg)

        return channel

    async def _get_players_for_match(self, match_id):
        async with async_session() as session:
            tm_result = await session.execute(
                select(User.discord_id).join(TeamMember, User.id == TeamMember.user_id)
                .join(Match, (TeamMember.team_id == Match.team1_id) | (TeamMember.team_id == Match.team2_id))
                .where(Match.id == match_id)
            )
            return [r[0] for r in tm_result.all()]

    async def _finish_match(self, ctx, match, team1_wins, team2_wins, session):
        match.status = "completed"
        winner_team_id = match.team1_id if team1_wins > team2_wins else match.team2_id
        winner_name = match.team1.name if team1_wins > team2_wins else match.team2.name

        await session.commit()
        match_state.pop(match.id, None)

        embed = discord.Embed(title="Match Complete", color=discord.Color.gold())
        embed.add_field(name="Winner", value=f"🏆 {winner_name}", inline=False)
        embed.add_field(name="Score", value=f"{match.team1.name} {team1_wins} - {team2_wins} {match.team2.name}", inline=False)
        await ctx.send(embed=embed)

        await self._check_session_complete(ctx, match.session_id, session)

    async def _check_session_complete(self, ctx, session_id, session):
        result = await session.execute(
            select(func.count()).where(Match.session_id == session_id, Match.status != "completed")
        )
        remaining = result.scalar()
        if remaining == 0:
            session_result = await session.execute(select(TournamentSession).where(TournamentSession.id == session_id))
            tournament_session = session_result.scalar_one_or_none()
            if tournament_session:
                tournament_session.status = "completed"
                await session.commit()
                await ctx.send("🎉 All matches complete! Session marked as completed. Use `!export` to get DUPR CSV.")

    async def _get_match_for_channel(self, channel_id, session):
        result = await session.execute(select(Match).where(Match.channel_id == channel_id))
        return result.scalar_one_or_none()

    async def _find_user_by_name(self, name, session):
        parts = name.strip().split()
        if len(parts) == 2:
            result = await session.execute(select(User).where(User.first_name == parts[0], User.last_name == parts[1]))
        else:
            result = await session.execute(select(User).where(User.first_name == name.strip()))
        return result.scalar_one_or_none()

    @tasks.loop(minutes=5)
    async def checkin_checker(self):
        try:
            async with async_session() as session:
                result = await session.execute(select(Match).where(Match.status == "pending"))
                matches = result.scalars().all()
                now = datetime.now(timezone.utc)
                for match in matches:
                    if match.slot_time:
                        slot_dt = datetime.combine(now.date(), match.slot_time, tzinfo=timezone.utc)
                        if now > slot_dt + timedelta(minutes=CHECKIN_WINDOW_MINUTES):
                            match.status = "cancelled"
                            await session.commit()
                            if match.channel_id:
                                channel = self.bot.get_channel(match.channel_id)
                                if channel:
                                    await channel.send(f"⏰ Match cancelled: check-in window expired.")
        except Exception as e:
            logger.error(f"Error in checkin_checker: {e}")


async def setup(bot):
    await bot.add_cog(MatchCog(bot))
