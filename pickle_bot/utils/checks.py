import discord
from functools import wraps
from discord.ext import commands
from config import ADMIN_ROLE_NAMES


def is_admin():
    def predicate(ctx):
        user_roles = [role.name for role in ctx.author.roles]
        return any(role in user_roles for role in ADMIN_ROLE_NAMES)
    return commands.check(predicate)
