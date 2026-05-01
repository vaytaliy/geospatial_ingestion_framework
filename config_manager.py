import os
import json
from pathlib import Path
from dotenv import load_dotenv
import utils

class Config:
    def __init__(self):
        self.config_data = {}

    def from_local_file(self, json_path="config.json"):
        path_clean = Path(utils.get_base_dir() / json_path)
        if path_clean.exists():
            with open(path_clean, 'r') as f:
                cm_temp = Config()
                cm_temp.config_data = json.load(f)
                return cm_temp

    def get_value(self):
        return self.config_data

    def get_part(self, *keys) -> 'Config':
        val = self.config_data
        for key in keys:
            val = val[key]
        cm_temp = Config()
        cm_temp.config_data = val
        return cm_temp

class Secrets:
    def __init__(self, env_path = ".env"):
        self.env_path = env_path
        self.loaded = False

    def from_local_file(self, env_path=".env"):
        path_clean = Path(utils.get_base_dir() / env_path)
        if Path(path_clean).exists():
            self.loaded = load_dotenv(dotenv_path=path_clean)
            return self
    
    def get_value(self, key):
        if not self.loaded: 
            raise Exception("Env wasn't loaded")
        return os.getenv(key)

    env_path = ".env"
    if Path(env_path).exists():
        load_dotenv(dotenv_path=env_path)    
    cm = Config().from_local_file('config.json')
    
# --- Example Usage ---
if __name__ == "__main__":
    # Initialize the manager
    cm = Config().from_local_file('config.json')
    sec = Secrets().from_local_file('.env')

    mapillary_config = cm.get_part("mapillary")
    at = mapillary_config.get_part("auth", "access_token").get_value()
    print(sec.get_value('MAPILLARY_TOKEN')[1:3])
    # # 1. Retrieve Secret from .env
    # db_pass = cm.get_secret("DATABASE_PASSWORD")
    # print(f"Secret Retrieved: {db_pass}")

    # # 2. Retrieve Basic Config from .json
    # app_name = cm.get_config("app_name")
    # print(f"App Name: {app_name}")

    # # 3. Retrieve Nested Config from .json
    # is_debug = cm.get_nested_config("settings", "debug")
    # print(f"Debug Mode: {is_debug}")
    
    # # Example of a missing key with a default
    # timeout = cm.get_config("timeout", default=30)
    # print(f"Timeout (defaulted): {timeout}")