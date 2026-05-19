import discord
from discord.ext import commands
from sqlalchemy import select
from database.engine import async_session
from database.models import User
from utils.onboarding import onboarding_state
from utils.validators import UserRegistration
from datetime import datetime


class Registration(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    async def connect(self, ctx):
        await ctx.send("I've sent you a DM to complete your registration!")
        onboarding_state.start(ctx.author.id)
        await self.send_next_step(ctx.author)

    async def send_next_step(self, user):
        step = onboarding_state.get_step(user.id)
        messages = {
            1: "Enter your First Name:",
            2: "Enter your Last Name:",
            3: "Enter your DUPR ID (or 'skip'):",
            4: "Select Gender: react with 🅼 Male / 🆆 Female / 🅽 Non-binary",
            5: "Enter Birthday (MM/DD/YY format):",
            6: "Please upload your signed waiver file (PDF/image):",
            7: "Registration complete! Pending admin approval.",
        }
        if step <= 7:
            await user.send(messages[step])

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot:
            return
        if not isinstance(message.channel, discord.DMChannel):
            return

        discord_id = message.author.id
        if discord_id not in onboarding_state.sessions:
            return

        step = onboarding_state.get_step(discord_id)

        if step == 1:
            onboarding_state.set_data(discord_id, "first_name", message.content)
        elif step == 2:
            onboarding_state.set_data(discord_id, "last_name", message.content)
        elif step == 3:
            dupr = None if message.content.lower() == "skip" else message.content
            onboarding_state.set_data(discord_id, "dupr_id", dupr)
        elif step == 4:
            reactions = {"🅼": "male", "🆆": "female", "🅽": "non-binary"}
            gender = None
            for reaction in message.reactions:
                if str(reaction.emoji) in reactions:
                    async for user in reaction.users():
                        if user.id == discord_id:
                            gender = reactions[str(reaction.emoji)]
                            break
            if gender:
                onboarding_state.set_data(discord_id, "gender", gender)
            else:
                await message.channel.send("Please react with the correct emoji.")
                return
        elif step == 5:
            onboarding_state.set_data(discord_id, "birthday", message.content)
        elif step == 6:
            if message.attachments:
                attachment = message.attachments[0]
                ext = attachment.filename.split(".")[-1].lower()
                if ext in ("pdf", "png", "jpg"):
                    filename = f"{discord_id}_{int(datetime.now().timestamp())}.{ext}"
                    await attachment.save(f"data/waivers/{filename}")
                    onboarding_state.set_data(discord_id, "waiver_path", f"data/waivers/{filename}")
                else:
                    await message.channel.send("Please upload a PDF, PNG, or JPG file.")
                    return
            else:
                await message.channel.send("Please upload your waiver file.")
                return

        onboarding_state.advance(discord_id)

        if onboarding_state.is_complete(discord_id):
            await self.save_user(discord_id)
            await message.channel.send("Registration complete! Pending admin approval.")
            onboarding_state.clear(discord_id)
        else:
            await self.send_next_step(message.author)

    async def save_user(self, discord_id):
        data = onboarding_state.get_data(discord_id)
        try:
            validated = UserRegistration(**data)
            async with async_session() as session:
                user = User(
                    discord_id=discord_id,
                    first_name=validated.first_name,
                    last_name=validated.last_name,
                    dupr_id=validated.dupr_id,
                    gender=validated.gender,
                    birthday=datetime.strptime(validated.birthday, "%m/%d/%y").date(),
                    waiver_path=data.get("waiver_path"),
                    is_eligible=False,
                )
                session.add(user)
                await session.commit()
        except Exception as e:
            print(f"Error saving user: {e}")


async def setup(bot):
    await bot.add_cog(Registration(bot))
