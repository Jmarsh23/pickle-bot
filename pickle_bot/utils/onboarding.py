import json


class OnboardingState:
    def __init__(self):
        self.sessions = {}

    def start(self, discord_id):
        self.sessions[discord_id] = {"step": 1, "data": {}}

    def advance(self, discord_id):
        if discord_id in self.sessions:
            self.sessions[discord_id]["step"] += 1

    def get_step(self, discord_id):
        return self.sessions.get(discord_id, {}).get("step", 0)

    def set_data(self, discord_id, key, value):
        if discord_id in self.sessions:
            self.sessions[discord_id]["data"][key] = value

    def get_data(self, discord_id):
        return self.sessions.get(discord_id, {}).get("data", {})

    def clear(self, discord_id):
        if discord_id in self.sessions:
            del self.sessions[discord_id]

    def is_complete(self, discord_id):
        return self.get_step(discord_id) >= 7


onboarding_state = OnboardingState()
