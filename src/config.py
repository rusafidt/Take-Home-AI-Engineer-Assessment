import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    PORT = int(os.getenv("PORT", 3000))
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASS = os.getenv("DB_PASS", "password")
    API_KEY = os.getenv("API_KEY", "")
    
    # Tool configurations
    WEATHER_API_KEY = os.getenv("WEATHER_API_KEY", "")
    SEARCH_API_KEY = os.getenv("SEARCH_API_KEY", "")

config = Config()
