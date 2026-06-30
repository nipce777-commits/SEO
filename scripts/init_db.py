from seo_bot.db import get_engine
from seo_bot.models import Base

if __name__ == "__main__":
    Base.metadata.create_all(bind=get_engine())
    print("Database tables created successfully.")
