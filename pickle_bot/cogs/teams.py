import discord
from discord.ext import commands
from sqlalchemy import select
from database.engine import async_session
from database.models import User, Team, TeamMember
from utils.checks import is_admin


class Teams(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    @commands.check(is_admin)
    async def team(self, ctx, action: str, *args):
        if action == "create":
            await self.create_team(ctx, args)
        elif action == "add":
            await self.add_to_team(ctx, args)
        elif action == "remove":
            await self.remove_from_team(ctx, args)
        elif action == "captain":
            await self.set_captain(ctx, args)
        elif action == "list":
            await self.list_teams(ctx)
        else:
            await ctx.send("Usage: !team create/add/remove/captain/list [args]")

    async def create_team(self, ctx, args):
        if not args:
            await ctx.send("Usage: !team create <name>")
            return
        name = " ".join(args)
        async with async_session() as session:
            existing = await session.execute(select(Team).where(Team.name == name))
            if existing.scalar_one_or_none():
                await ctx.send("Team already exists.")
                return
            team = Team(name=name, role_name=f"Team {name}")
            session.add(team)
            await session.commit()
            guild = ctx.guild
            role = await guild.create_role(name=f"Team {name}")
            team.discord_role_id = role.id
            await session.commit()
            await ctx.send(f"Team '{name}' created with role '{role.name}'.")

    async def add_to_team(self, ctx, args):
        if len(args) < 2:
            await ctx.send("Usage: !team add <@user> <team_name>")
            return
        member = ctx.message.mentions[0]
        team_name = " ".join(args[1:])
        async with async_session() as session:
            user_result = await session.execute(select(User).where(User.discord_id == member.id))
            user = user_result.scalar_one_or_none()
            if not user or not user.is_eligible:
                await ctx.send("User is not eligible.")
                return
            team_result = await session.execute(select(Team).where(Team.name == team_name))
            team = team_result.scalar_one_or_none()
            if not team:
                await ctx.send("Team not found.")
                return
            tm = TeamMember(team_id=team.id, user_id=user.id)
            session.add(tm)
            await session.commit()
            role = ctx.guild.get_role(team.discord_role_id)
            if role:
                await member.add_roles(role)
            await ctx.send(f"{member.mention} added to {team_name}.")

    async def remove_from_team(self, ctx, args):
        if len(args) < 2:
            await ctx.send("Usage: !team remove <@user> <team_name>")
            return
        member = ctx.message.mentions[0]
        team_name = " ".join(args[1:])
        async with async_session() as session:
            user_result = await session.execute(select(User).where(User.discord_id == member.id))
            user = user_result.scalar_one_or_none()
            team_result = await session.execute(select(Team).where(Team.name == team_name))
            team = team_result.scalar_one_or_none()
            if not user or not team:
                await ctx.send("User or team not found.")
                return
            tm_result = await session.execute(select(TeamMember).where(
                TeamMember.team_id == team.id, TeamMember.user_id == user.id))
            tm = tm_result.scalar_one_or_none()
            if tm:
                await session.delete(tm)
                await session.commit()
                role = ctx.guild.get_role(team.discord_role_id)
                if role:
                    await member.remove_roles(role)
                await ctx.send(f"{member.mention} removed from {team_name}.")

    async def set_captain(self, ctx, args):
        if len(args) < 2:
            await ctx.send("Usage: !team captain <@user> <team_name>")
            return
        member = ctx.message.mentions[0]
        team_name = " ".join(args[1:])
        async with async_session() as session:
            user_result = await session.execute(select(User).where(User.discord_id == member.id))
            user = user_result.scalar_one_or_none()
            team_result = await session.execute(select(Team).where(Team.name == team_name))
            team = team_result.scalar_one_or_none()
            if not user or not team:
                await ctx.send("User or team not found.")
                return
            await session.execute(
                TeamMember.__table__.update()
                .where(TeamMember.team_id == team.id)
                .values(is_captain=False))
            tm_result = await session.execute(select(TeamMember).where(
                TeamMember.team_id == team.id, TeamMember.user_id == user.id))
            tm = tm_result.scalar_one_or_none()
            if tm:
                tm.is_captain = True
                await session.commit()
                await ctx.send(f"{member.mention} is now captain of {team_name}.")

    async def list_teams(self, ctx):
        async with async_session() as session:
            result = await session.execute(select(Team))
            teams = result.scalars().all()
            if not teams:
                await ctx.send("No teams exist.")
                return
            embed = discord.Embed(title="Teams", color=discord.Color.blue())
            for team in teams:
                members_result = await session.execute(
                    select(User).join(TeamMember, User.id == TeamMember.user_id)
                    .where(TeamMember.team_id == team.id))
                members = members_result.scalars().all()
                member_list = "\n".join([f"- {m.first_name} {m.last_name}" for m in members])
                embed.add_field(name=team.name, value=member_list or "No members", inline=False)
            await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Teams(bot))
