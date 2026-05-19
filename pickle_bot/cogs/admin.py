import discord
from discord.ext import commands
from sqlalchemy import select
from database.engine import async_session
from database.models import User
from utils.checks import is_admin


class Admin(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    @commands.check(is_admin)
    async def approve(self, ctx, member: discord.Member):
        async with async_session() as session:
            result = await session.execute(select(User).where(User.discord_id == member.id))
            user = result.scalar_one_or_none()
            if user:
                user.is_eligible = True
                await session.commit()
                await ctx.send(f"{member.mention} has been approved.")
                try:
                    await member.send("You have been approved for the tournament!")
                except:
                    pass
            else:
                await ctx.send("User not found in database.")

    @commands.command()
    @commands.check(is_admin)
    async def reject(self, ctx, member: discord.Member):
        async with async_session() as session:
            result = await session.execute(select(User).where(User.discord_id == member.id))
            user = result.scalar_one_or_none()
            if user:
                await ctx.send(f"{member.mention} has been rejected.")
                try:
                    await member.send("Your registration has been rejected.")
                except:
                    pass
            else:
                await ctx.send("User not found in database.")


async def setup(bot):
    await bot.add_cog(Admin(bot))
